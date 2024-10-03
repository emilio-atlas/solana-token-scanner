"""
Token Launch Forensics Service.

Uses Helius RPC to analyze token launches and detect:
- Bundle attacks (multiple wallets buying from same source in same slot)
- Snipers (block-0/block-1 buyers)
- Fresh wallet buyers
- Dev holding status
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from app.providers.helius import HeliusProvider
from app.providers.birdeye import BirdeyeProvider

logger = logging.getLogger(__name__)


@dataclass
class LaunchBuyer:
    """A buyer in the token launch."""
    wallet: str
    slot: int
    block_time: int
    amount_tokens: Decimal = Decimal("0")
    is_sniper: bool = False  # Block 0 or 1
    is_bundled: bool = False  # From same funding source
    funding_source: Optional[str] = None
    tx_signature: str = ""


@dataclass
class ForensicsResult:
    """Complete forensics analysis result."""
    
    # Token info
    token_address: str
    launch_slot: Optional[int] = None
    launch_time: Optional[int] = None
    
    # Sniper stats
    sniper_count: int = 0
    sniper_percentage: float = 0.0
    sniper_wallets: list[str] = field(default_factory=list)
    
    # Bundle stats
    bundle_count: int = 0
    bundle_percentage: float = 0.0
    bundled_wallets: list[str] = field(default_factory=list)
    bundle_groups: dict[str, list[str]] = field(default_factory=dict)  # source -> wallets
    
    # Dev stats
    dev_address: Optional[str] = None
    dev_holding_percentage: float = 0.0
    dev_sold_all: bool = False
    
    # Top holders
    top_10_percentage: float = 0.0
    fresh_wallet_count: int = 0  # Wallets with < 10 total txs
    fresh_wallets: list[str] = field(default_factory=list)  # Addresses of fresh wallets
    
    # All first buyers
    first_buyers: list[LaunchBuyer] = field(default_factory=list)
    total_first_buyers: int = 0


class ForensicsService:
    """
    Analyzes token launches using Helius RPC.
    
    Detects:
    - Bundle attacks: Multiple wallets funded from same source buying in same slot
    - Snipers: Wallets that bought in block 0 or block 1
    - Fresh wallets: Newly created wallets (potential burners)
    """
    
    def __init__(self, helius: HeliusProvider, birdeye: BirdeyeProvider | None = None):
        """
        Initialize forensics service.
        
        Args:
            helius: Helius RPC provider instance
            birdeye: Optional Birdeye provider for faster bundle detection
        """
        self.helius = helius
        self.birdeye = birdeye
    
    async def analyze_launch(
        self,
        token_address: str,
        creator_address: Optional[str] = None,
        total_supply: Optional[Decimal] = None,
    ) -> ForensicsResult:
        """
        Perform complete forensics analysis on a token launch.
        
        Args:
            token_address: Token mint address
            creator_address: Dev/creator wallet (if known)
            total_supply: Total token supply (for percentage calculations)
            
        Returns:
            ForensicsResult with sniper/bundle/dev analysis
        """
        result = ForensicsResult(token_address=token_address)
        
        try:
            # 1. Get first transactions (oldest first) to find launch
            logger.info(f"[Forensics] Starting analysis for {token_address[:16]}...")
            first_txs = await self._get_launch_transactions(token_address)
            
            if not first_txs:
                logger.warning(f"[Forensics] No transactions found for {token_address}")
                return result
            
            logger.info(f"[Forensics] Found {len(first_txs)} launch transactions")
            
            # 2. Find launch slot (first transaction)
            launch_slot, launch_time = self._find_launch_info(first_txs)
            result.launch_slot = launch_slot
            result.launch_time = launch_time
            logger.info(f"[Forensics] Launch slot: {launch_slot}, time: {launch_time}")
            
            # 3. Extract first buyers
            buyers = await self._extract_first_buyers(first_txs, launch_slot, token_address)
            result.first_buyers = buyers
            result.total_first_buyers = len(buyers)
            logger.info(f"[Forensics] Extracted {len(buyers)} first buyers")
            
            # 4. Detect snipers (block 0 and block 1 buyers)
            await self._detect_snipers(result, launch_slot)
            logger.info(f"[Forensics] Snipers: {result.sniper_count} ({result.sniper_percentage:.1f}%)")
            
            # 5. Detect bundles (same funding source)
            await self._detect_bundles(result)
            logger.info(f"[Forensics] Bundled: {result.bundle_count} ({result.bundle_percentage:.1f}%)")
            
            # 6. Check dev holding
            if creator_address:
                await self._check_dev_holdings(result, creator_address, token_address, total_supply)
                logger.info(f"[Forensics] Dev holdings: {result.dev_holding_percentage:.1f}%, sold_all: {result.dev_sold_all}")
            
            # 7. Get top holder concentration
            await self._analyze_top_holders(result, token_address, total_supply)
            logger.info(f"[Forensics] Top 10: {result.top_10_percentage:.1f}%, fresh wallets: {result.fresh_wallet_count}")
            
            logger.info(
                f"Forensics complete: {result.sniper_count} snipers ({result.sniper_percentage:.1f}%), "
                f"{result.bundle_count} bundled ({result.bundle_percentage:.1f}%)"
            )
            
        except Exception as e:
            logger.error(f"Forensics analysis failed: {e}")
        
        return result
    
    async def _get_launch_transactions(
        self,
        token_address: str,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Get the first N transactions for a token (oldest first)."""
        try:
            # Get signatures (newest first)
            signatures = await self.helius.get_signatures_for_address(token_address, limit=500)
            
            if not signatures:
                return []
            
            # Reverse to get oldest first
            oldest_sigs = list(reversed(signatures))[:limit]
            
            # Fetch transaction details in batches
            sig_list = [s["signature"] for s in oldest_sigs]
            
            # Batch fetch (10 at a time to avoid rate limits)
            transactions = []
            batch_size = 10
            
            for i in range(0, len(sig_list), batch_size):
                batch = sig_list[i:i + batch_size]
                batch_txs = await self.helius.get_transactions_batch(batch)
                transactions.extend([tx for tx in batch_txs if tx])
                
                # Small delay between batches
                if i + batch_size < len(sig_list):
                    await asyncio.sleep(0.1)
            
            return transactions
            
        except Exception as e:
            logger.error(f"Failed to get launch transactions: {e}")
            return []
    
    def _find_launch_info(
        self,
        transactions: list[dict[str, Any]],
    ) -> tuple[Optional[int], Optional[int]]:
        """Find the launch slot and time from first transactions."""
        if not transactions:
            return None, None
        
        # First transaction is the launch
        first_tx = transactions[0]
        slot = first_tx.get("slot")
        block_time = first_tx.get("blockTime")
        
        return slot, block_time
    
    async def _extract_first_buyers(
        self,
        transactions: list[dict[str, Any]],
        launch_slot: Optional[int],
        token_address: str,
    ) -> list[LaunchBuyer]:
        """Extract buyer information from transactions."""
        buyers = []
        seen_wallets = set()
        
        for tx in transactions:
            try:
                slot = tx.get("slot", 0)
                block_time = tx.get("blockTime", 0)
                signature = tx.get("transaction", {}).get("signatures", [""])[0]
                
                # Get signer (buyer)
                message = tx.get("transaction", {}).get("message", {})
                account_keys = message.get("accountKeys", [])
                
                if not account_keys:
                    continue
                
                # First account is typically the signer/buyer
                buyer_key = account_keys[0]
                if isinstance(buyer_key, dict):
                    buyer_wallet = buyer_key.get("pubkey", "")
                else:
                    buyer_wallet = str(buyer_key)
                
                # Skip if we've seen this wallet
                if buyer_wallet in seen_wallets:
                    continue
                seen_wallets.add(buyer_wallet)
                
                # Skip known program addresses
                if self._is_program_address(buyer_wallet):
                    continue
                
                # Create buyer entry
                buyer = LaunchBuyer(
                    wallet=buyer_wallet,
                    slot=slot,
                    block_time=block_time,
                    tx_signature=signature,
                )
                
                # Check if sniper (within 10 slots of launch = ~5 seconds)
                if launch_slot and slot <= launch_slot + 10:
                    buyer.is_sniper = True
                
                buyers.append(buyer)
                
            except Exception as e:
                logger.debug(f"Failed to parse transaction: {e}")
                continue
        
        return buyers[:50]  # Limit to first 50 buyers
    
    def _is_program_address(self, address: str) -> bool:
        """Check if address is a known program/system address."""
        known_programs = {
            "11111111111111111111111111111111",  # System Program
            "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",  # Token Program
            "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",  # Token-2022
            "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL",  # ATA Program
            "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8",  # Raydium AMM
            "5Q544fKrFoe6tsEbD7S8EmxGTJYAKtTVhAW5Q5pge4j1",  # Raydium Pool
            "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P",   # PumpFun
            "Ce6TQqeHC9p8KetsN6JsjHK7UTZk7nasjjnr7XxXp9F1",  # PumpFun
        }
        return address in known_programs
    
    async def _detect_snipers(
        self,
        result: ForensicsResult,
        launch_slot: Optional[int],
    ) -> None:
        """Detect snipers (early buyers) from first buyers list."""
        if not result.first_buyers or not launch_slot:
            logger.warning(f"[Forensics] Cannot detect snipers: buyers={len(result.first_buyers) if result.first_buyers else 0}, launch_slot={launch_slot}")
            return
        
        snipers = []
        
        for buyer in result.first_buyers:
            # Sniper = bought within 10 slots of launch (~5 seconds on Solana)
            if buyer.slot <= launch_slot + 10:
                buyer.is_sniper = True
                snipers.append(buyer.wallet)
        
        result.sniper_wallets = snipers
        result.sniper_count = len(snipers)
        
        if result.total_first_buyers > 0:
            result.sniper_percentage = (result.sniper_count / result.total_first_buyers) * 100
        
        logger.debug(f"[Forensics] Sniper detection: launch_slot={launch_slot}, first buyer slots: {[b.slot for b in result.first_buyers[:5]]}")
    
    async def _detect_bundles(
        self,
        result: ForensicsResult,
    ) -> None:
        """
        Detect bundled wallets using FIRST BLOCK detection.
        
        A bundle is when multiple wallets bought in the EXACT SAME BLOCK/SLOT
        as the launch (Jito bundle attack).
        
        Uses Birdeye's /defi/txs/token endpoint (ascending) for faster detection
        if available, otherwise falls back to Helius slot-based detection.
        
        Logic:
        1. Get first trades chronologically (oldest first)
        2. Find launch block/slot (first trade)
        3. Count wallets that bought in that same block
        4. If 3+ wallets bought in launch block = BUNDLED
        """
        if not result.first_buyers or not result.launch_slot:
            logger.debug("[Bundle] No first buyers or launch slot, skipping")
            return
        
        try:
            launch_slot = result.launch_slot
            
            # Try Birdeye first (faster, more accurate for trades)
            if self.birdeye and result.token_address:
                try:
                    await self._detect_bundles_birdeye(result, launch_slot)
                    return
                except Exception as e:
                    logger.warning(f"[Bundle] Birdeye detection failed, falling back to Helius: {e}")
            
            # Fallback to Helius slot-based detection
            await self._detect_bundles_helius(result, launch_slot)
                
        except Exception as e:
            logger.error(f"Bundle detection failed: {e}")
    
    async def _detect_bundles_birdeye(
        self,
        result: ForensicsResult,
        launch_slot: int,
    ) -> None:
        """
        Detect bundles using Birdeye's chronological trades endpoint.
        
        Gets trades ordered ascending, finds launch block, then counts
        wallets that bought in that same block.
        """
        logger.info(f"[Bundle] Using Birdeye for bundle detection (launch_slot={launch_slot})")
        
        # Get first 50 trades chronologically (oldest first)
        trades = await self.birdeye.get_token_txs_chronological(
            chain="solana",
            address=result.token_address,
            limit=50,
            offset=0,
        )
        
        if not trades:
            logger.warning("[Bundle] No trades from Birdeye, falling back to Helius")
            await self._detect_bundles_helius(result, launch_slot)
            return
        
        # Find launch block time from first trade
        first_trade = trades[0]
        launch_block_time = first_trade.get("blockUnixTime") or first_trade.get("block_unix_time")
        
        if launch_block_time is None:
            logger.warning("[Bundle] No blockUnixTime in Birdeye trades, falling back to Helius")
            await self._detect_bundles_helius(result, launch_slot)
            return
        
        logger.info(f"[Bundle] Launch blockUnixTime from Birdeye: {launch_block_time}")
        
        # Group trades by blockUnixTime (same timestamp = same block)
        # Track both wallets and token amounts
        block_time_to_wallets: dict[int, list[str]] = {}
        block_time_to_amounts: dict[int, Decimal] = {}  # Total token amounts per block
        wallet_to_amount: dict[str, Decimal] = {}  # Token amount per wallet
        
        total_tokens_bought = Decimal("0")
        
        for trade in trades:
            block_time = trade.get("blockUnixTime") or trade.get("block_unix_time")
            if block_time is None:
                continue
            
            owner = trade.get("owner", "")
            if not owner:
                continue
            
            # Only count buys (side=buy)
            side = (trade.get("side") or "").lower()
            if side != "buy":
                continue
            
            # Verify they received the token (to.address = token_address)
            to_token = trade.get("to", {})
            to_address = (to_token.get("address") or "").strip().lower()
            if to_address != result.token_address.lower():
                continue
            
            # Extract token amount bought
            token_amount = Decimal("0")
            ui_amount = to_token.get("uiAmount")
            if ui_amount is not None:
                token_amount = Decimal(str(ui_amount))
            else:
                # Fallback to raw amount with decimals
                amount_str = to_token.get("amount", "0")
                decimals = to_token.get("decimals", 6)
                if amount_str:
                    token_amount = Decimal(amount_str) / Decimal(10 ** decimals)
            
            if block_time not in block_time_to_wallets:
                block_time_to_wallets[block_time] = []
                block_time_to_amounts[block_time] = Decimal("0")
            
            # Avoid duplicates for wallet counting, but sum amounts
            if owner not in block_time_to_wallets[block_time]:
                block_time_to_wallets[block_time].append(owner)
            
            block_time_to_amounts[block_time] += token_amount
            wallet_to_amount[owner] = wallet_to_amount.get(owner, Decimal("0")) + token_amount
            total_tokens_bought += token_amount
        
        logger.debug(f"[Bundle] Block time distribution: {[(bt, len(w)) for bt, w in sorted(block_time_to_wallets.items())[:5]]}")
        
        # Check launch block time (and nearby times within 1 second for same-block detection)
        bundled_wallets = set()
        bundle_times = []
        bundled_tokens = Decimal("0")
        
        # Check the launch block time specifically
        wallets_in_launch_block = block_time_to_wallets.get(launch_block_time, [])
        tokens_in_launch_block = block_time_to_amounts.get(launch_block_time, Decimal("0"))
        
        # If 3+ wallets bought in same blockUnixTime = definitely bundled (Jito bundle)
        if len(wallets_in_launch_block) >= 3:
            bundled_wallets.update(wallets_in_launch_block)
            bundle_times.append(launch_block_time)
            bundled_tokens += tokens_in_launch_block
            logger.info(f"[Bundle] Detected bundle in launch block (time={launch_block_time}): {len(wallets_in_launch_block)} wallets, {tokens_in_launch_block:.2f} tokens")
        
        # Also check trades within 1 second of launch (same block on Solana)
        for block_time, wallets in block_time_to_wallets.items():
            if block_time == launch_block_time:
                continue  # Already checked
            
            # Within 1 second = same block
            if abs(block_time - launch_block_time) <= 1 and len(wallets) >= 3:
                bundled_wallets.update(wallets)
                bundle_times.append(block_time)
                tokens_in_block = block_time_to_amounts.get(block_time, Decimal("0"))
                bundled_tokens += tokens_in_block
                logger.info(f"[Bundle] Detected bundle in nearby block (time={block_time}): {len(wallets)} wallets, {tokens_in_block:.2f} tokens")
        
        # Update result
        result.bundled_wallets = list(bundled_wallets)
        result.bundle_count = len(bundled_wallets)
        result.bundle_groups = {f"block_time_{bt}": block_time_to_wallets.get(bt, []) for bt in bundle_times}
        
        # Mark buyers as bundled
        for buyer in result.first_buyers:
            if buyer.wallet in bundled_wallets:
                buyer.is_bundled = True
                # Update buyer's token amount if we have it
                if buyer.wallet in wallet_to_amount:
                    buyer.amount_tokens = wallet_to_amount[buyer.wallet]
        
        # Calculate bundle percentage based on TOKEN AMOUNT, not wallet count
        if total_tokens_bought > 0:
            result.bundle_percentage = float((bundled_tokens / total_tokens_bought) * 100)
        elif result.total_first_buyers > 0:
            # Fallback to wallet percentage if we don't have token amounts
            result.bundle_percentage = (result.bundle_count / result.total_first_buyers) * 100
        
        logger.info(f"[Bundle] Birdeye result: {result.bundle_count} bundled wallets, {bundled_tokens:.2f} tokens ({result.bundle_percentage:.1f}% of tokens)")
    
    async def _detect_bundles_helius(
        self,
        result: ForensicsResult,
        launch_slot: int,
    ) -> None:
        """
        Fallback bundle detection using Helius slot-based method.
        """
        logger.info(f"[Bundle] Using Helius for bundle detection (launch_slot={launch_slot})")
        
        # Group buyers by slot, tracking token amounts
        slot_to_wallets: dict[int, list[str]] = {}
        slot_to_amounts: dict[int, Decimal] = {}  # Total token amounts per slot
        
        total_tokens_bought = Decimal("0")
        
        for buyer in result.first_buyers:
            slot = buyer.slot
            if slot not in slot_to_wallets:
                slot_to_wallets[slot] = []
                slot_to_amounts[slot] = Decimal("0")
            slot_to_wallets[slot].append(buyer.wallet)
            slot_to_amounts[slot] += buyer.amount_tokens
            total_tokens_bought += buyer.amount_tokens
        
        logger.debug(f"[Bundle] Slot distribution: {[(s, len(w)) for s, w in sorted(slot_to_wallets.items())[:5]]}")
        
        # Check launch slot and next 2 slots for bundles
        bundled_wallets = set()
        bundle_slots = []
        bundled_tokens = Decimal("0")
        
        for check_slot in range(launch_slot, launch_slot + 3):
            wallets_in_slot = slot_to_wallets.get(check_slot, [])
            tokens_in_slot = slot_to_amounts.get(check_slot, Decimal("0"))
            
            # If 3+ wallets bought in same slot = definitely bundled (Jito bundle)
            if len(wallets_in_slot) >= 3:
                bundled_wallets.update(wallets_in_slot)
                bundle_slots.append(check_slot)
                bundled_tokens += tokens_in_slot
                logger.info(f"[Bundle] Detected bundle in slot {check_slot}: {len(wallets_in_slot)} wallets, {tokens_in_slot:.2f} tokens")
        
        # Update result
        result.bundled_wallets = list(bundled_wallets)
        result.bundle_count = len(bundled_wallets)
        result.bundle_groups = {f"slot_{s}": slot_to_wallets.get(s, []) for s in bundle_slots}
        
        # Mark buyers as bundled
        for buyer in result.first_buyers:
            if buyer.wallet in bundled_wallets:
                buyer.is_bundled = True
        
        # Calculate bundle percentage based on TOKEN AMOUNT, not wallet count
        if total_tokens_bought > 0:
            result.bundle_percentage = float((bundled_tokens / total_tokens_bought) * 100)
        elif result.total_first_buyers > 0:
            # Fallback to wallet percentage if we don't have token amounts
            result.bundle_percentage = (result.bundle_count / result.total_first_buyers) * 100
        
        logger.info(f"[Bundle] Helius result: {result.bundle_count} bundled wallets, {bundled_tokens:.2f} tokens ({result.bundle_percentage:.1f}% of tokens)")
    
    async def _check_dev_holdings(
        self,
        result: ForensicsResult,
        dev_address: str,
        token_address: str,
        total_supply: Optional[Decimal],
    ) -> None:
        """Check if dev still holds tokens."""
        try:
            result.dev_address = dev_address
            
            # Get dev's token balance
            balance = await self.helius.get_token_balance(dev_address, token_address)
            
            if balance == 0:
                result.dev_sold_all = True
                result.dev_holding_percentage = 0.0
            elif total_supply and total_supply > 0:
                result.dev_holding_percentage = float((balance / total_supply) * 100)
                result.dev_sold_all = False
            else:
                result.dev_holding_percentage = -1  # Unknown
                result.dev_sold_all = False
                
        except Exception as e:
            logger.warning(f"Failed to check dev holdings: {e}")
    
    async def _analyze_top_holders(
        self,
        result: ForensicsResult,
        token_address: str,
        total_supply: Optional[Decimal],
    ) -> None:
        """Analyze top holder concentration and detect fresh wallets among first buyers."""
        try:
            # Get largest token accounts
            largest = await self.helius.get_token_largest_accounts(token_address, limit=20)
            
            if not largest:
                return
            
            # Calculate top 10 concentration
            top_10_balance = Decimal("0")
            
            for i, account in enumerate(largest[:10]):
                try:
                    amount = account.get("amount", "0")
                    ui_amount = account.get("uiAmount", 0)
                    
                    if ui_amount:
                        top_10_balance += Decimal(str(ui_amount))
                    elif amount:
                        # Raw amount - need decimals
                        decimals = account.get("decimals", 6)
                        top_10_balance += Decimal(amount) / Decimal(10 ** decimals)
                        
                except Exception as e:
                    logger.debug(f"Failed to parse holder: {e}")
            
            # Calculate percentage
            if total_supply and total_supply > 0:
                result.top_10_percentage = float((top_10_balance / total_supply) * 100)
            
            # ═══════════════════════════════════════════════════════════════════
            # FRESH WALLET DETECTION - Check FIRST BUYERS, not just top holders
            # A wallet is "fresh" if it has < 10 total transactions in history
            # This indicates it was created specifically for this token (burner)
            # ═══════════════════════════════════════════════════════════════════
            await self._detect_fresh_wallets(result)
            
        except Exception as e:
            logger.error(f"Top holder analysis failed: {e}")
    
    async def _detect_fresh_wallets(
        self,
        result: ForensicsResult,
        max_wallets_to_check: int = 20,
    ) -> None:
        """
        Detect fresh wallets among first buyers.
        
        A wallet is "FRESH" if:
        - It has < 10 total transactions in its entire history
        - This indicates it was created specifically for this token (potential insider/burner)
        """
        if not result.first_buyers:
            return
        
        try:
            # Check first N buyers for freshness
            wallets_to_check = [b.wallet for b in result.first_buyers[:max_wallets_to_check]]
            
            semaphore = asyncio.Semaphore(5)  # Max 5 concurrent checks
            
            async def check_wallet_freshness(wallet: str) -> tuple[str, bool, int]:
                """Check if wallet is fresh (< 10 total transactions)."""
                async with semaphore:
                    try:
                        # Get transaction history - if less than 10, it's fresh
                        sigs = await self.helius.get_signatures_for_address(wallet, limit=15)
                        tx_count = len(sigs) if sigs else 0
                        is_fresh = tx_count < 10
                        return (wallet, is_fresh, tx_count)
                    except Exception as e:
                        logger.debug(f"Failed to check wallet {wallet[:8]}: {e}")
                        return (wallet, False, -1)
            
            # Check all wallets in parallel
            results = await asyncio.gather(
                *[check_wallet_freshness(w) for w in wallets_to_check],
                return_exceptions=True,
            )
            
            fresh_wallet_addrs = []
            fresh_wallet_info = []
            for res in results:
                if isinstance(res, Exception):
                    continue
                wallet, is_fresh, tx_count = res
                if is_fresh:
                    fresh_wallet_addrs.append(wallet)
                    fresh_wallet_info.append(f"{wallet[:8]}...({tx_count}tx)")
            
            result.fresh_wallet_count = len(fresh_wallet_addrs)
            result.fresh_wallets = fresh_wallet_addrs
            
            if fresh_wallet_addrs:
                logger.info(f"[Fresh] Detected {len(fresh_wallet_addrs)} fresh wallets: {fresh_wallet_info[:5]}")
            else:
                logger.debug(f"[Fresh] No fresh wallets detected among first {len(wallets_to_check)} buyers")
                
        except Exception as e:
            logger.error(f"Fresh wallet detection failed: {e}")


async def create_forensics_service(helius_api_key: str) -> ForensicsService:
    """Create a forensics service with Helius provider."""
    helius = HeliusProvider(api_key=helius_api_key)
    return ForensicsService(helius)
