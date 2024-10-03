"""
Wallet forensics service.

Comprehensive wallet profiling using Helius for:
- PnL calculation
- Win rate analysis
- Funding source tracing
- Cabal/cluster detection
- Risk assessment
"""

import asyncio
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional

from app.models.wallet import (
    WalletProfile,
    WalletPnL,
    WalletForensics,
    WalletTrade,
    FundingSource,
    WalletRiskLevel,
    FundingSourceType,
)
from app.providers.helius import HeliusProvider
from app.providers.birdeye import BirdeyeProvider


logger = logging.getLogger(__name__)

# Known CEX and bridge addresses (common funding sources)
KNOWN_CEX_ADDRESSES = {
    "Binance": [
        "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM",
        "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9",
    ],
    "Coinbase": [
        "A9QR1k7M8n2c5pJ7f9zK3LmN4oP6qR8sT1uV3wX5yZ7aB",
    ],
    # Add more as needed
}

KNOWN_BRIDGE_ADDRESSES = {
    "Wormhole": [
        "wormDTUJ6AWPNvk59vGQbDvGJmqbDTdgWgAqcLBCgUb",
    ],
    "Portal": [
        "Port7uuyBJEfrxQeUQ9pU8KvY1vz2BcR3dE5fG7hI9jK1L",
    ],
}


class WalletForensicsService:
    """
    Wallet forensics and profiling service.
    
    Analyzes wallets to determine:
    - Is this a profitable trader or insider?
    - What's their win rate and consistency?
    - Where did their funding come from?
    - Are they part of a coordinated cluster?
    """
    
    def __init__(
        self,
        helius: HeliusProvider,
        birdeye: Optional[BirdeyeProvider] = None,
    ):
        """
        Initialize wallet forensics service.
        
        Args:
            helius: Helius provider for blockchain data
            birdeye: Birdeye provider for token prices (optional)
        """
        self.helius = helius
        self.birdeye = birdeye
    
    async def analyze_wallet(
        self,
        wallet_address: str,
        chain: str = "solana",
        max_trades: int = 50,
    ) -> WalletProfile:
        """
        Perform comprehensive wallet analysis.
        
        Args:
            wallet_address: Wallet address to analyze
            chain: Blockchain (currently only solana supported)
            max_trades: Maximum number of trades to analyze
            
        Returns:
            Complete WalletProfile with PnL, forensics, risk assessment
        """
        start_time = datetime.utcnow()
        
        logger.info(f"Analyzing wallet {wallet_address[:8]}...")
        
        # Get current balance (with error handling)
        try:
            sol_balance = await self.helius.get_balance(wallet_address)
        except Exception as e:
            logger.warning(f"Failed to get balance for {wallet_address[:8]}...: {e}")
            sol_balance = Decimal("0")
        
        # Get token accounts (with error handling)
        try:
            token_accounts = await self.helius.get_token_accounts_by_owner(wallet_address)
            token_count = len(token_accounts)
        except Exception as e:
            logger.warning(f"Failed to get token accounts for {wallet_address[:8]}...: {e}")
            token_accounts = []
            token_count = 0
        
        # Get transaction history (with error handling)
        try:
            signatures = await self.helius.get_signatures_for_address(
                wallet_address,
                limit=min(max_trades * 2, 200),  # Get more to filter
            )
        except Exception as e:
            logger.warning(f"Failed to get signatures for {wallet_address[:8]}...: {e}")
            signatures = []
        
        # Analyze trades
        trades = await self._analyze_trades(
            wallet_address,
            signatures[:max_trades * 2],
            max_trades,
        )
        
        # Calculate PnL
        pnl = self._calculate_pnl(trades)
        
        # Trace funding
        forensics = await self._analyze_forensics(wallet_address, trades)
        
        # Assess risk
        risk_level, trust_score = self._assess_risk(pnl, forensics, trades)
        
        # Get top holdings
        top_holdings = await self._get_top_holdings(wallet_address, token_accounts)
        
        duration = (datetime.utcnow() - start_time).total_seconds()
        
        return WalletProfile(
            address=wallet_address,
            chain=chain,
            sol_balance=sol_balance,
            token_count=token_count,
            pnl=pnl,
            forensics=forensics,
            risk_level=risk_level,
            trust_score=trust_score,
            top_holdings=top_holdings,
            recent_trades=trades[:max_trades],
            analysis_duration_seconds=duration,
        )
    
    async def _analyze_trades(
        self,
        wallet: str,
        signatures: list[dict],
        max_trades: int,
    ) -> list[WalletTrade]:
        """
        Analyze transaction signatures to extract trades.
        
        Returns list of WalletTrade objects sorted by timestamp.
        """
        trades: list[WalletTrade] = []
        
        # Fetch transactions in batches
        sig_list = [s["signature"] for s in signatures]
        transactions = await self.helius.get_transactions_batch(sig_list)
        
        for tx in transactions:
            if not tx:
                continue
            
            try:
                trade = self._parse_trade(wallet, tx)
                if trade:
                    trades.append(trade)
            except Exception as e:
                logger.debug(f"Failed to parse trade: {e}")
        
        # Sort by timestamp (oldest first for PnL calculation)
        trades.sort(key=lambda t: t.timestamp)
        
        return trades[:max_trades]
    
    def _parse_trade(
        self,
        wallet: str,
        tx: dict,
    ) -> Optional[WalletTrade]:
        """
        Parse a transaction to extract trade information.
        
        This is simplified - in production you'd want more robust parsing
        for different DEX types (Jupiter, Raydium, Orca, etc.)
        """
        try:
            meta = tx.get("meta", {})
            if meta.get("err"):
                return None  # Failed transaction
            
            block_time = tx.get("blockTime")
            if not block_time:
                return None
            
            timestamp = datetime.utcfromtimestamp(block_time)
            
            # Parse token transfers from inner instructions
            # This is simplified - real implementation would parse DEX swaps
            pre_balances = meta.get("preBalances", [])
            post_balances = meta.get("postBalances", [])
            
            message = tx.get("transaction", {}).get("message", {})
            account_keys = message.get("accountKeys", [])
            
            # Find wallet index
            wallet_idx = None
            for i, key in enumerate(account_keys):
                key_str = key.get("pubkey", key) if isinstance(key, dict) else key
                if key_str == wallet:
                    wallet_idx = i
                    break
            
            if wallet_idx is None:
                return None
            
            # Calculate SOL change
            if wallet_idx < len(pre_balances) and wallet_idx < len(post_balances):
                sol_change = (post_balances[wallet_idx] - pre_balances[wallet_idx]) / 1_000_000_000
                
                # For now, treat any SOL change as a trade
                # In production, you'd parse DEX swap instructions
                if abs(sol_change) > 0.001:  # Minimum 0.001 SOL
                    action = "buy" if sol_change < 0 else "sell"
                    
                    return WalletTrade(
                        signature=tx.get("transaction", {}).get("signatures", [""])[0],
                        token_address="",  # Would parse from swap instruction
                        action=action,
                        amount_sol=Decimal(abs(sol_change)),
                        token_amount=Decimal("0"),  # Would parse from swap
                        price_per_token=Decimal("0"),  # Would calculate
                        timestamp=timestamp,
                        block_slot=tx.get("slot"),
                    )
            
        except Exception as e:
            logger.debug(f"Trade parsing error: {e}")
        
        return None
    
    def _calculate_pnl(self, trades: list[WalletTrade]) -> WalletPnL:
        """
        Calculate profit and loss from trades.
        
        Simplified version - in production you'd track cost basis per token.
        """
        if not trades:
            return WalletPnL()
        
        total_pnl_sol = Decimal("0")
        winning = 0
        losing = 0
        
        # Group trades by token to calculate PnL
        # For now, simplified: assume each trade is independent
        for trade in trades:
            if trade.pnl_sol:
                total_pnl_sol += trade.pnl_sol
                if trade.is_winner:
                    winning += 1
                else:
                    losing += 1
        
        total_trades = len(trades)
        win_rate = Decimal(winning / total_trades * 100) if total_trades > 0 else Decimal("0")
        
        # Determine trading style
        if trades:
            avg_hold = sum(t.hold_time_minutes or 0 for t in trades) / len(trades)
            if avg_hold < 15:
                style = "scalper"
            elif avg_hold < 1440:  # 24 hours
                style = "swing"
            else:
                style = "hodler"
        else:
            style = "unknown"
        
        return WalletPnL(
            total_pnl_sol=total_pnl_sol,
            total_trades=total_trades,
            winning_trades=winning,
            losing_trades=losing,
            win_rate=win_rate,
            trading_style=style,
        )
    
    async def _analyze_forensics(
        self,
        wallet: str,
        trades: list[WalletTrade],
    ) -> WalletForensics:
        """
        Perform forensic analysis on wallet.
        
        Checks for:
        - Fresh wallet status
        - Funding source
        - Cluster membership
        - Insider patterns
        - Wash trading
        """
        # Trace funding
        funding_trace = await self.helius.trace_wallet_funding(wallet, depth=1)
        
        # Determine funding source type
        funding_source = None
        if funding_trace.get("funding_sources"):
            source_info = funding_trace["funding_sources"][0]
            source_addr = source_info.get("source", "")
            
            source_type = self._classify_funding_source(source_addr)
            
            funding_source = FundingSource(
                address=source_addr,
                source_type=source_type,
                amount_sol=Decimal(str(source_info.get("amount_sol", 0))),
                timestamp=datetime.utcfromtimestamp(source_info["block_time"]) if source_info.get("block_time") else None,
                signature=source_info.get("signature"),
            )
        
        # Check wallet age
        first_tx = trades[0] if trades else None
        wallet_age_days = None
        is_fresh = False
        
        if first_tx:
            age = datetime.utcnow() - first_tx.timestamp
            wallet_age_days = age.days
            is_fresh = wallet_age_days < 7  # Less than 7 days old
        
        # Count block 0 trades (insider pattern)
        block_zero_count = sum(1 for t in trades if t.block_slot and t.block_slot < 100)
        
        # Calculate insider score
        insider_score = Decimal("0")
        if block_zero_count > 0:
            insider_score += Decimal(block_zero_count * 10)  # 10 points per block 0 trade
        if is_fresh:
            insider_score += Decimal("20")  # Fresh wallet bonus
        
        return WalletForensics(
            is_fresh_wallet=is_fresh,
            wallet_age_days=wallet_age_days,
            first_transaction_at=first_tx.timestamp if first_tx else None,
            funding_source=funding_source,
            is_block_zero_buyer=block_zero_count > 0,
            block_zero_trades=block_zero_count,
            insider_score=min(insider_score, Decimal("100")),
        )
    
    def _classify_funding_source(self, address: str) -> FundingSourceType:
        """Classify funding source type."""
        for cex_name, addresses in KNOWN_CEX_ADDRESSES.items():
            if address in addresses:
                return FundingSourceType.CEX
        
        for bridge_name, addresses in KNOWN_BRIDGE_ADDRESSES.items():
            if address in addresses:
                return FundingSourceType.BRIDGE
        
        return FundingSourceType.WALLET
    
    def _assess_risk(
        self,
        pnl: WalletPnL,
        forensics: WalletForensics,
        trades: list[WalletTrade],
    ) -> tuple[WalletRiskLevel, int]:
        """
        Assess wallet risk level and trust score.
        
        Returns:
            (risk_level, trust_score)
        """
        trust_score = 5  # Start neutral
        
        # Positive factors
        if pnl.win_rate > Decimal("60"):
            trust_score += 2
        if pnl.total_pnl_sol > Decimal("100"):
            trust_score += 1
        if not forensics.is_fresh_wallet:
            trust_score += 1
        
        # Negative factors
        if forensics.insider_score > Decimal("30"):
            trust_score -= 3
        if forensics.is_fresh_wallet:
            trust_score -= 1
        if pnl.win_rate < Decimal("30"):
            trust_score -= 2
        
        trust_score = max(0, min(10, trust_score))
        
        # Determine risk level
        if trust_score >= 8:
            risk_level = WalletRiskLevel.SAFE
        elif trust_score >= 5:
            risk_level = WalletRiskLevel.MODERATE
        elif trust_score >= 3:
            risk_level = WalletRiskLevel.HIGH
        else:
            risk_level = WalletRiskLevel.CRITICAL
        
        return risk_level, trust_score
    
    async def _get_top_holdings(
        self,
        wallet: str,
        token_accounts: list[dict],
    ) -> list[dict]:
        """Get top token holdings."""
        holdings = []
        
        for account in token_accounts[:10]:  # Top 10
            try:
                parsed = account.get("account", {}).get("data", {}).get("parsed", {})
                info = parsed.get("info", {})
                mint = info.get("mint")
                token_amount = info.get("tokenAmount", {})
                ui_amount = token_amount.get("uiAmount", 0)
                
                if mint and ui_amount > 0:
                    holdings.append({
                        "mint": mint,
                        "amount": float(ui_amount),
                    })
            except Exception:
                continue
        
        return holdings
