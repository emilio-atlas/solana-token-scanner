"""
Pump.fun Early Buyer Tracker.

Tracks the first N buyers for each new Pump.fun token within a watch window.
Automatically discovers scout wallets based on early buy frequency.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional, List, Dict, Set, Any
from dataclasses import dataclass, field
from collections import defaultdict

from app.database.connection import DatabasePool
from app.providers.helius import HeliusProvider
from app.pumpfun.decoder import PumpfunDecoder, BuyEventData
from app.pumpfun.config import get_pumpfun_settings
from app.pumpfun.models import (
    PumpfunToken,
    EarlyBuy,
    EarlyBuysSummary,
    WalletStats,
)


logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class WatchedToken:
    """A token being watched for early buyers."""
    
    mint: str
    curve_address: str
    creator: str
    created_at: datetime
    watch_until: datetime
    buys_found: int = 0
    last_check: Optional[datetime] = None
    last_signature: Optional[str] = None


@dataclass
class BuyerTrackerStats:
    """Statistics for the buyer tracker."""
    
    tokens_watched: int = 0
    tokens_completed: int = 0
    total_buys_tracked: int = 0
    scouts_discovered: int = 0
    active_watches: int = 0


# ═══════════════════════════════════════════════════════════════════════════════
# BUYER TRACKER SERVICE
# ═══════════════════════════════════════════════════════════════════════════════

class BuyerTracker:
    """
    Service for tracking early buyers on Pump.fun tokens.
    
    When a new token is detected:
    1. Starts a watch window (default 5 minutes)
    2. Polls for buy transactions on the bonding curve
    3. Records first N buyers (default 25)
    4. Updates wallet statistics
    5. Auto-discovers scout wallets
    
    Usage:
        tracker = BuyerTracker(db_pool, helius_provider)
        await tracker.start()
        
        # Add token to watch
        await tracker.watch_token(token)
    """
    
    def __init__(
        self,
        db_pool: DatabasePool,
        helius_provider: HeliusProvider,
    ):
        """
        Initialize the buyer tracker.
        
        Args:
            db_pool: Database connection pool
            helius_provider: Helius provider for transaction fetching
        """
        self.db_pool = db_pool
        self.helius = helius_provider
        self.settings = get_pumpfun_settings()
        
        # Watched tokens
        self._watched: Dict[str, WatchedToken] = {}
        self._watched_lock = asyncio.Lock()
        
        # Statistics
        self.stats = BuyerTrackerStats()
        
        # Running state
        self._running = False
        self._poll_task: Optional[asyncio.Task] = None
        
        # Callbacks
        self.on_early_buys_complete: Optional[callable] = None
    
    # ═══════════════════════════════════════════════════════════════════════════
    # LIFECYCLE
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def start(self) -> None:
        """Start the buyer tracker."""
        if self._running:
            logger.warning("Buyer tracker already running")
            return
        
        logger.info("Starting buyer tracker...")
        self._running = True
        
        # Start polling loop
        self._poll_task = asyncio.create_task(self._poll_loop())
        
        logger.info("Buyer tracker started")
    
    async def stop(self) -> None:
        """Stop the buyer tracker and complete all remaining watches so shortlist runs."""
        if not self._running:
            return
        
        logger.info("Stopping buyer tracker...")
        self._running = False
        
        if self._poll_task:
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass
        
        # Complete all remaining watches so we get shortlist/completions
        async with self._watched_lock:
            remaining = list(self._watched.keys())
        for mint in remaining:
            await self._complete_watch(mint)
        if remaining:
            logger.info("Completed %d watches on shutdown", len(remaining))
        
        logger.info("Buyer tracker stopped")
    
    # ═══════════════════════════════════════════════════════════════════════════
    # WATCH MANAGEMENT
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def watch_token(self, token: PumpfunToken) -> None:
        """
        Add a token to the watch list.
        
        Args:
            token: The token to watch for early buyers
        """
        if not token.curve_address:
            logger.warning(f"Token {token.mint[:16]}... has no curve address, skipping")
            return
        
        now = datetime.utcnow()
        watch_until = now + timedelta(seconds=self.settings.early_buyer_watch_window_seconds)
        
        watched = WatchedToken(
            mint=token.mint,
            curve_address=token.curve_address,
            creator=token.creator,
            created_at=token.created_at or now,
            watch_until=watch_until,
        )
        
        async with self._watched_lock:
            self._watched[token.mint] = watched
            self.stats.tokens_watched += 1
            self.stats.active_watches = len(self._watched)
        
        logger.info(f"Watching token {token.symbol} ({token.mint[:16]}...) for early buyers")
    
    async def unwatch_token(self, mint: str) -> None:
        """Remove a token from the watch list."""
        async with self._watched_lock:
            if mint in self._watched:
                del self._watched[mint]
                self.stats.active_watches = len(self._watched)
    
    # ═══════════════════════════════════════════════════════════════════════════
    # POLLING LOOP
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def _poll_loop(self) -> None:
        """Main polling loop for fetching early buyers."""
        while self._running:
            try:
                await self._poll_all_tokens()
                await asyncio.sleep(self.settings.buyer_poll_interval_seconds)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in poll loop: {e}", exc_info=True)
                await asyncio.sleep(5)
    
    async def _poll_all_tokens(self) -> None:
        """Poll all watched tokens for new buys."""
        now = datetime.utcnow()
        expired: List[str] = []
        to_poll: List[WatchedToken] = []
        
        # Get tokens to poll and expired tokens
        async with self._watched_lock:
            for mint, watched in self._watched.items():
                if now > watched.watch_until:
                    expired.append(mint)
                elif watched.buys_found < self.settings.max_early_buyers_per_token:
                    to_poll.append(watched)
        
        # Cap tokens per cycle so we finish in time and can process expired
        max_per_cycle = getattr(
            self.settings, "max_tokens_per_poll_cycle", 25
        )
        if len(to_poll) > max_per_cycle:
            # Prioritize soonest to expire (so we complete watches) and least recently checked
            to_poll.sort(key=lambda w: (w.watch_until, w.last_check or datetime.min))
            to_poll = to_poll[:max_per_cycle]
        
        # Poll active tokens and collect diagnostics
        cycle_sigs = 0
        cycle_buy_decoded = 0
        cycle_buy_recorded = 0
        for watched in to_poll:
            try:
                sigs, decoded, recorded = await self._poll_token_buys(watched)
                cycle_sigs += sigs
                cycle_buy_decoded += decoded
                cycle_buy_recorded += recorded
            except Exception as e:
                logger.error(f"Error polling {watched.mint[:16]}...: {e}")
        
        if to_poll and (cycle_sigs > 0 or cycle_buy_decoded > 0 or cycle_buy_recorded > 0):
            logger.info(
                "Poll: %d tokens | %d curve_sigs | %d decoded_as_buy | %d recorded (non-creator)",
                len(to_poll), cycle_sigs, cycle_buy_decoded, cycle_buy_recorded,
            )
        
        # Handle expired tokens
        for mint in expired:
            await self._complete_watch(mint)
    
    async def _poll_token_buys(self, watched: WatchedToken) -> tuple:
        """Poll a specific token for new buy transactions. Returns (sigs_seen, buy_decoded, buy_recorded)."""
        sigs_seen = 0
        buy_decoded = 0
        buy_recorded = 0
        try:
            # Get the 50 most recent transactions on the bonding curve.
            # Do not use 'until' — that returns only older sigs, so we'd never see new buys.
            # We re-fetch recent sigs each poll; ON CONFLICT DO NOTHING dedupes inserts.
            signatures = await self.helius.get_signatures_for_address(
                watched.curve_address,
                limit=50,
            )
            
            if not signatures:
                return (0, 0, 0)
            
            sigs_seen = len(signatures)
            # Oldest first (same order as we'll process)
            sig_list = [
                s.get("signature", "")
                for s in reversed(signatures)
                if s.get("signature")
            ]
            if not sig_list:
                return (sigs_seen, 0, 0)
            
            # Batch fetch all tx (one batch per token instead of 50 single calls)
            transactions = await self.helius.get_transactions_batch(sig_list)
            
            for signature, tx in zip(sig_list, transactions):
                if not tx:
                    continue
                event = PumpfunDecoder.decode_transaction(tx)
                if not event or not isinstance(event, BuyEventData):
                    continue
                buy_decoded += 1
                if event.mint != watched.mint:
                    continue
                if event.buyer == watched.creator:
                    continue
                await self._record_early_buy(watched, event, signature, tx)
                watched.buys_found += 1
                buy_recorded += 1
                if watched.buys_found >= self.settings.max_early_buyers_per_token:
                    break
            
            watched.last_check = datetime.utcnow()
            return (sigs_seen, buy_decoded, buy_recorded)
            
        except Exception as e:
            logger.error(f"Error polling token buys: {e}")
            return (sigs_seen, buy_decoded, buy_recorded)
    
    async def _record_early_buy(
        self,
        watched: WatchedToken,
        event: BuyEventData,
        signature: str,
        transaction: dict
    ) -> None:
        """Record an early buy transaction."""
        # Get block time
        block_time = transaction.get("blockTime")
        bought_at = datetime.fromtimestamp(block_time) if block_time else datetime.utcnow()
        
        # Calculate seconds after creation
        seconds_after = int((bought_at - watched.created_at).total_seconds())
        if seconds_after < 0:
            seconds_after = 0
        
        # Get block slot
        slot = transaction.get("slot", 0)
        
        # Insert early buy
        query = """
            INSERT INTO pf_early_buys (mint, buyer, sol_in, tokens_received, block_slot, tx_signature, bought_at, seconds_after_creation)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            ON CONFLICT (mint, buyer, tx_signature) DO NOTHING
        """
        
        try:
            await self.db_pool.execute(
                query,
                watched.mint,
                event.buyer,
                Decimal(str(event.sol_in)),
                event.token_amount,
                slot,
                signature,
                bought_at,
                seconds_after,
            )
            
            self.stats.total_buys_tracked += 1
            
            # Update wallet stats
            await self._update_wallet_stats(event.buyer, bought_at)
            
            logger.info(
                "Early buy: %s... bought %s SOL on %s... (%ss after creation)",
                event.buyer[:16],
                f"{event.sol_in:.4f}",
                watched.mint[:16],
                seconds_after,
            )
            
        except Exception as e:
            logger.error(f"Error recording early buy: {e}")
    
    async def _complete_watch(self, mint: str) -> None:
        """Complete watching a token and finalize its data."""
        async with self._watched_lock:
            watched = self._watched.pop(mint, None)
            self.stats.active_watches = len(self._watched)
        
        if not watched:
            return
        
        self.stats.tokens_completed += 1
        
        logger.info(
            f"Completed watching {mint[:16]}...: "
            f"{watched.buys_found} early buys recorded"
        )
        
        # Get early buys summary and notify callback
        if self.on_early_buys_complete:
            summary = await self.get_early_buys_summary(mint)
            if summary:
                await self.on_early_buys_complete(mint, summary)
    
    # ═══════════════════════════════════════════════════════════════════════════
    # WALLET STATS
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def _update_wallet_stats(
        self,
        wallet: str,
        buy_time: datetime
    ) -> None:
        """Update wallet statistics after an early buy."""
        query = """
            INSERT INTO pf_wallet_stats (wallet, early_buys_1h, early_buys_24h, early_buys_7d, early_buys_total, last_seen)
            VALUES ($1, 1, 1, 1, 1, $2)
            ON CONFLICT (wallet) DO UPDATE SET
                early_buys_1h = pf_wallet_stats.early_buys_1h + 1,
                early_buys_24h = pf_wallet_stats.early_buys_24h + 1,
                early_buys_7d = pf_wallet_stats.early_buys_7d + 1,
                early_buys_total = pf_wallet_stats.early_buys_total + 1,
                last_seen = $2,
                updated_at = NOW()
        """
        
        try:
            await self.db_pool.execute(query, wallet, buy_time)
            
            # Check if wallet should be marked as scout
            await self._check_scout_status(wallet)
            
        except Exception as e:
            logger.error(f"Error updating wallet stats: {e}")
    
    async def _check_scout_status(self, wallet: str) -> None:
        """Check if a wallet should be promoted to scout status."""
        query = """
            SELECT early_buys_24h, early_buys_7d, is_scout
            FROM pf_wallet_stats
            WHERE wallet = $1
        """
        
        try:
            row = await self.db_pool.fetchrow(query, wallet)
            if not row:
                return
            
            early_24h = row["early_buys_24h"]
            early_7d = row["early_buys_7d"]
            is_scout = row["is_scout"]
            
            # Check thresholds
            should_be_scout = (
                early_24h >= self.settings.scout_threshold_24h or
                early_7d >= self.settings.scout_threshold_7d
            )
            
            if should_be_scout and not is_scout:
                # Determine tier
                if early_24h >= 20 or early_7d >= 100:
                    tier = "alpha"
                elif early_24h >= 15 or early_7d >= 60:
                    tier = "whale"
                else:
                    tier = "degen"
                
                await self.db_pool.execute(
                    """
                    UPDATE pf_wallet_stats
                    SET is_scout = true, scout_tier = $2, updated_at = NOW()
                    WHERE wallet = $1
                    """,
                    wallet,
                    tier,
                )
                
                self.stats.scouts_discovered += 1
                logger.info(f"New scout discovered: {wallet[:16]}... (tier: {tier})")
            
        except Exception as e:
            logger.error(f"Error checking scout status: {e}")
    
    # ═══════════════════════════════════════════════════════════════════════════
    # QUERIES
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def get_early_buys(self, mint: str) -> List[EarlyBuy]:
        """Get all early buys for a token."""
        query = """
            SELECT * FROM pf_early_buys
            WHERE mint = $1
            ORDER BY bought_at ASC
        """
        
        try:
            rows = await self.db_pool.fetch(query, mint)
            return [EarlyBuy(**dict(row)) for row in rows]
        except Exception as e:
            logger.error(f"Error getting early buys: {e}")
            return []
    
    async def get_early_buys_summary(self, mint: str) -> Optional[EarlyBuysSummary]:
        """Get a summary of early buys for a token."""
        query = """
            SELECT 
                mint,
                COUNT(*) as total_buys,
                COUNT(DISTINCT buyer) as unique_buyers,
                COALESCE(SUM(sol_in), 0) as total_sol,
                COALESCE(AVG(sol_in), 0) as avg_sol_per_buy,
                MIN(bought_at) as first_buy_at,
                MAX(bought_at) as last_buy_at
            FROM pf_early_buys
            WHERE mint = $1
            GROUP BY mint
        """
        
        try:
            row = await self.db_pool.fetchrow(query, mint)
            if not row:
                return None
            
            # Calculate buys per minute
            first_buy = row["first_buy_at"]
            last_buy = row["last_buy_at"]
            
            if first_buy and last_buy and first_buy != last_buy:
                duration_minutes = (last_buy - first_buy).total_seconds() / 60
                buys_per_minute = row["total_buys"] / max(duration_minutes, 1)
            else:
                buys_per_minute = 0.0
            
            # Get scout info
            scout_query = """
                SELECT eb.buyer
                FROM pf_early_buys eb
                JOIN pf_wallet_stats ws ON eb.buyer = ws.wallet
                WHERE eb.mint = $1 AND ws.is_scout = true
            """
            scout_rows = await self.db_pool.fetch(scout_query, mint)
            scout_wallets = [r["buyer"] for r in scout_rows]
            
            return EarlyBuysSummary(
                mint=mint,
                total_buys=row["total_buys"],
                unique_buyers=row["unique_buyers"],
                total_sol=Decimal(str(row["total_sol"])),
                avg_sol_per_buy=Decimal(str(row["avg_sol_per_buy"])),
                first_buy_at=row["first_buy_at"],
                last_buy_at=row["last_buy_at"],
                buys_per_minute=buys_per_minute,
                scout_count=len(scout_wallets),
                scout_wallets=scout_wallets,
            )
            
        except Exception as e:
            logger.error(f"Error getting early buys summary: {e}")
            return None
    
    async def get_scout_wallets(
        self,
        limit: int = 50,
        tier: Optional[str] = None
    ) -> List[WalletStats]:
        """Get scout wallets sorted by activity."""
        query = """
            SELECT * FROM pf_wallet_stats
            WHERE is_scout = true AND is_blacklisted = false
        """
        params = []
        
        if tier:
            query += " AND scout_tier = $1"
            params.append(tier)
        
        query += " ORDER BY early_buys_24h DESC LIMIT $" + str(len(params) + 1)
        params.append(limit)
        
        try:
            rows = await self.db_pool.fetch(query, *params)
            return [WalletStats(**dict(row)) for row in rows]
        except Exception as e:
            logger.error(f"Error getting scout wallets: {e}")
            return []
    
    async def is_scout(self, wallet: str) -> bool:
        """Check if a wallet is a scout."""
        query = """
            SELECT is_scout FROM pf_wallet_stats
            WHERE wallet = $1 AND is_blacklisted = false
        """
        
        try:
            result = await self.db_pool.fetchval(query, wallet)
            return result is True
        except Exception as e:
            logger.error(f"Error checking scout status: {e}")
            return False
    
    async def count_scouts_in_buyers(self, mint: str) -> int:
        """Count how many scouts bought a token early."""
        query = """
            SELECT COUNT(DISTINCT eb.buyer)
            FROM pf_early_buys eb
            JOIN pf_wallet_stats ws ON eb.buyer = ws.wallet
            WHERE eb.mint = $1 AND ws.is_scout = true AND ws.is_blacklisted = false
        """
        
        try:
            result = await self.db_pool.fetchval(query, mint)
            return result or 0
        except Exception as e:
            logger.error(f"Error counting scouts: {e}")
            return 0
    
    # ═══════════════════════════════════════════════════════════════════════════
    # STATISTICS
    # ═══════════════════════════════════════════════════════════════════════════
    
    def get_stats(self) -> dict:
        """Get buyer tracker statistics."""
        return {
            "running": self._running,
            "tokens_watched": self.stats.tokens_watched,
            "tokens_completed": self.stats.tokens_completed,
            "active_watches": self.stats.active_watches,
            "total_buys_tracked": self.stats.total_buys_tracked,
            "scouts_discovered": self.stats.scouts_discovered,
        }
    
    # ═══════════════════════════════════════════════════════════════════════════
    # MAINTENANCE
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def reset_time_windows(self) -> None:
        """Reset time-windowed counters (call periodically)."""
        try:
            # Reset 1h counters
            await self.db_pool.execute("""
                UPDATE pf_wallet_stats SET
                    early_buys_1h = 0
                WHERE last_seen < NOW() - INTERVAL '1 hour'
            """)
            
            # Reset 24h counters
            await self.db_pool.execute("""
                UPDATE pf_wallet_stats SET
                    early_buys_24h = 0
                WHERE last_seen < NOW() - INTERVAL '24 hours'
            """)
            
            logger.info("Reset time-windowed wallet counters")
            
        except Exception as e:
            logger.error(f"Error resetting time windows: {e}")
