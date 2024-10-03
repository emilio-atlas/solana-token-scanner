"""
KOL (Key Opinion Leader) service.

Manages influencer tracking, token calls, and performance metrics.

Responsibilities:
- KOL registration and lookup
- Token call recording
- Performance calculation
- Smart money wallet tracking
"""

import json
import logging
from datetime import datetime
from decimal import Decimal
from typing import Optional

from app.database.connection import DatabasePool
from app.models.kol import (
    Kol,
    KolTier,
    TokenCall,
    CallSource,
    CallStatus,
    SmartMoneyWallet,
    TrendingToken,
    NotificationLog,
)


logger = logging.getLogger(__name__)


class KolService:
    """
    Service for KOL management and tracking.
    
    Handles KOL registration, call recording, and analytics.
    """
    
    def __init__(self, db_pool: DatabasePool):
        """
        Initialize KOL service.
        
        Args:
            db_pool: Database connection pool
        """
        self.db_pool = db_pool
    
    # ═══════════════════════════════════════════════════════════════════════════
    # KOL MANAGEMENT
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def create_kol(
        self,
        name: str,
        x_handle: Optional[str] = None,
        telegram_handle: Optional[str] = None,
        primary_wallet: Optional[str] = None,
        tier: KolTier = KolTier.UNVERIFIED,
    ) -> Kol:
        """
        Create a new KOL.
        
        Args:
            name: Display name
            x_handle: Twitter/X handle (without @)
            telegram_handle: Telegram @username
            primary_wallet: Main wallet address
            tier: Initial tier
            
        Returns:
            Created Kol object
        """
        wallets_json = json.dumps([primary_wallet] if primary_wallet else [])
        
        query = """
            INSERT INTO kols (name, x_handle, telegram_handle, primary_wallet, wallets, tier)
            VALUES ($1, $2, $3, $4, $5, $6)
            RETURNING *
        """
        row = await self.db_pool.fetchrow(
            query, name, x_handle, telegram_handle, primary_wallet, wallets_json, tier.value
        )
        
        logger.info(f"Created KOL: {name} (@{x_handle or telegram_handle})")
        return self._row_to_kol(row)
    
    async def get_by_id(self, kol_id: int) -> Optional[Kol]:
        """Get KOL by database ID."""
        query = "SELECT * FROM kols WHERE id = $1"
        row = await self.db_pool.fetchrow(query, kol_id)
        
        if row:
            return self._row_to_kol(row)
        return None
    
    async def get_by_x_handle(self, x_handle: str) -> Optional[Kol]:
        """Get KOL by Twitter/X handle."""
        query = "SELECT * FROM kols WHERE LOWER(x_handle) = LOWER($1)"
        row = await self.db_pool.fetchrow(query, x_handle)
        
        if row:
            return self._row_to_kol(row)
        return None
    
    async def get_by_wallet(self, wallet_address: str) -> Optional[Kol]:
        """Get KOL by wallet address."""
        query = """
            SELECT * FROM kols 
            WHERE primary_wallet = $1 
               OR wallets::text LIKE $2
        """
        row = await self.db_pool.fetchrow(query, wallet_address, f'%"{wallet_address}"%')
        
        if row:
            return self._row_to_kol(row)
        return None
    
    async def get_all_active(self) -> list[Kol]:
        """Get all active KOLs."""
        query = "SELECT * FROM kols WHERE is_active = true ORDER BY win_rate DESC"
        rows = await self.db_pool.fetch(query)
        return [self._row_to_kol(row) for row in rows]
    
    async def get_top_kols(self, limit: int = 10) -> list[Kol]:
        """Get top KOLs by win rate."""
        query = """
            SELECT * FROM kols 
            WHERE is_active = true AND total_calls >= 5
            ORDER BY win_rate DESC
            LIMIT $1
        """
        rows = await self.db_pool.fetch(query, limit)
        return [self._row_to_kol(row) for row in rows]
    
    async def add_wallet(self, kol_id: int, wallet_address: str) -> None:
        """Add a wallet to a KOL's tracked wallets."""
        # Get current wallets
        kol = await self.get_by_id(kol_id)
        if not kol:
            return
        
        if wallet_address not in kol.wallets:
            kol.wallets.append(wallet_address)
        
        query = """
            UPDATE kols 
            SET wallets = $2, updated_at = NOW()
            WHERE id = $1
        """
        await self.db_pool.execute(query, kol_id, json.dumps(kol.wallets))
    
    async def update_metrics(self, kol_id: int) -> None:
        """
        Recalculate KOL performance metrics from their calls.
        
        Updates: total_calls, successful_calls, avg_call_return, win_rate
        """
        query = """
            UPDATE kols SET
                total_calls = (
                    SELECT COUNT(*) FROM token_calls WHERE kol_id = $1
                ),
                successful_calls = (
                    SELECT COUNT(*) FROM token_calls 
                    WHERE kol_id = $1 AND peak_return >= 100
                ),
                avg_call_return = COALESCE((
                    SELECT AVG(peak_return) FROM token_calls 
                    WHERE kol_id = $1 AND peak_return IS NOT NULL
                ), 0),
                win_rate = COALESCE((
                    SELECT (COUNT(*) FILTER (WHERE peak_return >= 100)::decimal / 
                            NULLIF(COUNT(*), 0) * 100)
                    FROM token_calls WHERE kol_id = $1
                ), 0),
                updated_at = NOW()
            WHERE id = $1
        """
        await self.db_pool.execute(query, kol_id)
        logger.info(f"Updated metrics for KOL {kol_id}")
    
    # ═══════════════════════════════════════════════════════════════════════════
    # TOKEN CALLS
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def record_call(
        self,
        kol_id: int,
        chain: str,
        token_address: str,
        source: CallSource,
        called_at: datetime,
        token_name: Optional[str] = None,
        token_symbol: Optional[str] = None,
        source_url: Optional[str] = None,
        call_price: Optional[Decimal] = None,
        call_market_cap: Optional[Decimal] = None,
        detected_by: str = "manual",
    ) -> TokenCall:
        """
        Record a new token call by a KOL.
        
        Args:
            kol_id: KOL database ID
            chain: Blockchain
            token_address: Token address
            source: Where the call was made
            called_at: When the call was made
            token_name: Token name
            token_symbol: Token symbol
            source_url: Link to the call
            call_price: Price at time of call
            call_market_cap: Market cap at time of call
            detected_by: How the call was detected
            
        Returns:
            Created TokenCall object
        """
        query = """
            INSERT INTO token_calls (
                kol_id, chain, token_address, token_name, token_symbol,
                source, source_url, called_at, call_price, call_market_cap,
                detected_by
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
            RETURNING *
        """
        row = await self.db_pool.fetchrow(
            query,
            kol_id, chain, token_address, token_name, token_symbol,
            source.value, source_url, called_at, call_price, call_market_cap,
            detected_by,
        )
        
        # Update KOL's last call time
        await self.db_pool.execute(
            "UPDATE kols SET last_call_at = $2, updated_at = NOW() WHERE id = $1",
            kol_id, called_at
        )
        
        logger.info(f"Recorded call by KOL {kol_id}: {token_symbol} on {chain}")
        return self._row_to_call(row)
    
    async def get_call(self, call_id: int) -> Optional[TokenCall]:
        """Get a token call by ID."""
        query = "SELECT * FROM token_calls WHERE id = $1"
        row = await self.db_pool.fetchrow(query, call_id)
        
        if row:
            return self._row_to_call(row)
        return None
    
    async def get_kol_calls(
        self,
        kol_id: int,
        limit: int = 50,
        status: Optional[CallStatus] = None,
    ) -> list[TokenCall]:
        """Get calls made by a KOL."""
        if status:
            query = """
                SELECT * FROM token_calls 
                WHERE kol_id = $1 AND status = $3
                ORDER BY called_at DESC
                LIMIT $2
            """
            rows = await self.db_pool.fetch(query, kol_id, limit, status.value)
        else:
            query = """
                SELECT * FROM token_calls 
                WHERE kol_id = $1
                ORDER BY called_at DESC
                LIMIT $2
            """
            rows = await self.db_pool.fetch(query, kol_id, limit)
        
        return [self._row_to_call(row) for row in rows]
    
    async def get_recent_calls(self, hours: int = 24, limit: int = 100) -> list[TokenCall]:
        """Get recent calls across all KOLs."""
        query = """
            SELECT * FROM token_calls 
            WHERE called_at > NOW() - INTERVAL '%s hours'
            ORDER BY called_at DESC
            LIMIT $1
        """ % hours
        rows = await self.db_pool.fetch(query, limit)
        return [self._row_to_call(row) for row in rows]
    
    async def update_call_performance(
        self,
        call_id: int,
        current_price: Optional[Decimal] = None,
        ath_price: Optional[Decimal] = None,
        status: Optional[CallStatus] = None,
    ) -> None:
        """Update performance metrics for a call."""
        updates = ["updated_at = NOW()"]
        values = [call_id]
        param_idx = 2
        
        if current_price is not None:
            updates.append(f"current_price = ${param_idx}")
            values.append(current_price)
            param_idx += 1
        
        if ath_price is not None:
            updates.append(f"ath_price = ${param_idx}")
            values.append(ath_price)
            param_idx += 1
            updates.append(f"ath_timestamp = NOW()")
        
        if status is not None:
            updates.append(f"status = ${param_idx}")
            values.append(status.value)
            param_idx += 1
        
        # Calculate multipliers
        query = f"""
            UPDATE token_calls SET
                {', '.join(updates)},
                current_multiplier = CASE 
                    WHEN call_price > 0 THEN current_price / call_price 
                    ELSE NULL 
                END,
                ath_multiplier = CASE 
                    WHEN call_price > 0 THEN ath_price / call_price 
                    ELSE NULL 
                END,
                peak_return = CASE 
                    WHEN call_price > 0 THEN ((ath_price - call_price) / call_price) * 100
                    ELSE NULL 
                END
            WHERE id = $1
        """
        await self.db_pool.execute(query, *values)
    
    async def check_call_exists(
        self,
        kol_id: int,
        chain: str,
        token_address: str,
        hours: int = 24,
    ) -> bool:
        """Check if KOL already called this token recently."""
        query = """
            SELECT 1 FROM token_calls 
            WHERE kol_id = $1 
              AND chain = $2 
              AND token_address = $3
              AND called_at > NOW() - INTERVAL '%s hours'
        """ % hours
        row = await self.db_pool.fetchrow(query, kol_id, chain, token_address)
        return row is not None
    
    # ═══════════════════════════════════════════════════════════════════════════
    # SMART MONEY WALLETS
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def add_smart_wallet(
        self,
        address: str,
        chain: str = "solana",
        label: Optional[str] = None,
        tier: str = "tracked",
    ) -> SmartMoneyWallet:
        """Add a smart money wallet to track."""
        query = """
            INSERT INTO smart_money_wallets (address, chain, label, tier)
            VALUES ($1, $2, $3, $4)
            ON CONFLICT (address) DO UPDATE SET
                label = COALESCE($3, smart_money_wallets.label),
                tier = $4,
                updated_at = NOW()
            RETURNING *
        """
        row = await self.db_pool.fetchrow(query, address, chain, label, tier)
        logger.info(f"Added smart wallet: {address[:16]}...")
        
        return self._row_to_smart_wallet(row)
    
    async def get_smart_wallets(
        self,
        chain: str = "solana",
        tier: Optional[str] = None,
    ) -> list[SmartMoneyWallet]:
        """Get all smart money wallets."""
        if tier:
            query = """
                SELECT * FROM smart_money_wallets 
                WHERE chain = $1 AND tier = $2 AND is_active = true
            """
            rows = await self.db_pool.fetch(query, chain, tier)
        else:
            query = """
                SELECT * FROM smart_money_wallets 
                WHERE chain = $1 AND is_active = true
            """
            rows = await self.db_pool.fetch(query, chain)
        
        return [self._row_to_smart_wallet(row) for row in rows]
    
    # ═══════════════════════════════════════════════════════════════════════════
    # NOTIFICATIONS
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def log_notification(
        self,
        recipient_type: str,
        recipient_id: int,
        notification_type: str,
        chain: Optional[str] = None,
        token_address: Optional[str] = None,
        reference_type: Optional[str] = None,
        reference_id: Optional[int] = None,
        telegram_message_id: Optional[int] = None,
    ) -> NotificationLog:
        """Log a sent notification."""
        query = """
            INSERT INTO notifications_log (
                recipient_type, recipient_id, notification_type,
                chain, token_address, reference_type, reference_id,
                telegram_message_id
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            RETURNING *
        """
        row = await self.db_pool.fetchrow(
            query,
            recipient_type, recipient_id, notification_type,
            chain, token_address, reference_type, reference_id,
            telegram_message_id,
        )
        return self._row_to_notification(row)
    
    async def was_notified_recently(
        self,
        recipient_type: str,
        recipient_id: int,
        notification_type: str,
        chain: str,
        token_address: str,
        hours: int = 24,
    ) -> bool:
        """Check if recipient was already notified about this token."""
        query = """
            SELECT 1 FROM notifications_log 
            WHERE recipient_type = $1 
              AND recipient_id = $2
              AND notification_type = $3
              AND chain = $4
              AND token_address = $5
              AND created_at > NOW() - INTERVAL '%s hours'
        """ % hours
        row = await self.db_pool.fetchrow(
            query, recipient_type, recipient_id, notification_type, chain, token_address
        )
        return row is not None
    
    # ═══════════════════════════════════════════════════════════════════════════
    # HELPER METHODS
    # ═══════════════════════════════════════════════════════════════════════════
    
    @staticmethod
    def _row_to_kol(row) -> Kol:
        """Convert database row to Kol model."""
        wallets = row.get("wallets", "[]")
        if isinstance(wallets, str):
            wallets = json.loads(wallets)
        
        tags = row.get("tags", "[]")
        if isinstance(tags, str):
            tags = json.loads(tags)
        
        return Kol(
            id=row["id"],
            name=row["name"],
            x_handle=row.get("x_handle"),
            x_user_id=row.get("x_user_id"),
            telegram_handle=row.get("telegram_handle"),
            telegram_user_id=row.get("telegram_user_id"),
            wallets=wallets,
            primary_wallet=row.get("primary_wallet"),
            followers_count=row.get("followers_count", 0),
            subscribers_count=row.get("subscribers_count", 0),
            total_calls=row.get("total_calls", 0),
            successful_calls=row.get("successful_calls", 0),
            avg_call_return=Decimal(str(row.get("avg_call_return", 0))),
            win_rate=Decimal(str(row.get("win_rate", 0))),
            tier=KolTier(row.get("tier", "unverified")),
            is_verified=row.get("is_verified", False),
            is_active=row.get("is_active", True),
            notes=row.get("notes"),
            tags=tags,
            created_at=row.get("created_at"),
            updated_at=row.get("updated_at"),
            last_call_at=row.get("last_call_at"),
        )
    
    @staticmethod
    def _row_to_call(row) -> TokenCall:
        """Convert database row to TokenCall model."""
        return TokenCall(
            id=row["id"],
            kol_id=row["kol_id"],
            chain=row["chain"],
            token_address=row["token_address"],
            token_name=row.get("token_name"),
            token_symbol=row.get("token_symbol"),
            source=CallSource(row["source"]),
            source_url=row.get("source_url"),
            source_message_id=row.get("source_message_id"),
            call_price=Decimal(str(row["call_price"])) if row.get("call_price") else None,
            call_market_cap=Decimal(str(row["call_market_cap"])) if row.get("call_market_cap") else None,
            call_liquidity=Decimal(str(row["call_liquidity"])) if row.get("call_liquidity") else None,
            ath_price=Decimal(str(row["ath_price"])) if row.get("ath_price") else None,
            ath_multiplier=Decimal(str(row["ath_multiplier"])) if row.get("ath_multiplier") else None,
            ath_timestamp=row.get("ath_timestamp"),
            current_price=Decimal(str(row["current_price"])) if row.get("current_price") else None,
            current_multiplier=Decimal(str(row["current_multiplier"])) if row.get("current_multiplier") else None,
            status=CallStatus(row.get("status", "active")),
            peak_return=Decimal(str(row["peak_return"])) if row.get("peak_return") else None,
            detected_by=row.get("detected_by", "manual"),
            detected_at=row.get("detected_at"),
            called_at=row["called_at"],
            created_at=row.get("created_at"),
            updated_at=row.get("updated_at"),
        )
    
    @staticmethod
    def _row_to_smart_wallet(row) -> SmartMoneyWallet:
        """Convert database row to SmartMoneyWallet model."""
        return SmartMoneyWallet(
            id=row["id"],
            address=row["address"],
            chain=row.get("chain", "solana"),
            label=row.get("label"),
            win_rate=Decimal(str(row.get("win_rate", 0))),
            avg_roi=Decimal(str(row.get("avg_roi", 0))),
            total_trades=row.get("total_trades", 0),
            profitable_trades=row.get("profitable_trades", 0),
            tier=row.get("tier", "tracked"),
            source=row.get("source", "manual"),
            is_active=row.get("is_active", True),
            created_at=row.get("created_at"),
            updated_at=row.get("updated_at"),
            last_trade_at=row.get("last_trade_at"),
        )
    
    @staticmethod
    def _row_to_notification(row) -> NotificationLog:
        """Convert database row to NotificationLog model."""
        return NotificationLog(
            id=row["id"],
            recipient_type=row["recipient_type"],
            recipient_id=row["recipient_id"],
            notification_type=row["notification_type"],
            reference_type=row.get("reference_type"),
            reference_id=row.get("reference_id"),
            chain=row.get("chain"),
            token_address=row.get("token_address"),
            telegram_message_id=row.get("telegram_message_id"),
            message_text=row.get("message_text"),
            status=row.get("status", "sent"),
            error_message=row.get("error_message"),
            created_at=row.get("created_at"),
            clicked_at=row.get("clicked_at"),
        )
