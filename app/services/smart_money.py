"""
Smart money wallet tracking service.

Tracks known profitable wallets and checks if they hold specific tokens.
"""

import logging
from decimal import Decimal
from typing import Any

from app.models.token import SmartMoneyWallet, SmartMoneyAnalysis
from app.providers.birdeye import BirdeyeProvider


logger = logging.getLogger(__name__)


# Default list of known profitable wallets to track
# In production, this would come from database
DEFAULT_SMART_WALLETS = [
    # These are example addresses - replace with real tracked wallets
    {
        "address": "5Q544fKrFoe6tsEbD7S8EmxGTJYAKtTVhAW5Q5pge4j1",
        "label": "Top Trader #1",
        "win_rate": 75,
        "avg_roi": 340,
    },
    {
        "address": "GThUX1Atko4tqhN2NaiTazWSeFWMuiUvfFnyJyUghFMJ",
        "label": "Whale Wallet",
        "win_rate": 68,
        "avg_roi": 220,
    },
    # Add more tracked wallets here
]


class SmartMoneyService:
    """
    Service for tracking smart money wallets.
    
    Features:
    - Check if tracked wallets hold a token
    - Calculate aggregate smart money exposure
    - Detect accumulation/distribution signals
    """

    def __init__(
        self,
        provider: BirdeyeProvider,
        tracked_wallets: list[dict[str, Any]] | None = None,
    ):
        """
        Initialize smart money service.
        
        Args:
            provider: Birdeye provider for balance checks
            tracked_wallets: List of wallet configs to track
        """
        self.provider = provider
        self.tracked_wallets = tracked_wallets or DEFAULT_SMART_WALLETS

    async def analyze(
        self,
        chain: str,
        token_address: str,
        total_supply: Decimal | None = None,
    ) -> SmartMoneyAnalysis:
        """
        Analyze smart money holdings for a token.
        
        Args:
            chain: Blockchain
            token_address: Token to analyze
            total_supply: Total token supply (for % calculation)
            
        Returns:
            SmartMoneyAnalysis with holdings info
        """
        analysis = SmartMoneyAnalysis()
        
        if chain != "solana":
            return analysis
        
        wallets_holding: list[SmartMoneyWallet] = []
        
        for wallet_config in self.tracked_wallets:
            wallet_addr = wallet_config.get("address", "")
            if not wallet_addr:
                continue
            
            try:
                # Check if this wallet holds the token
                balance = await self.provider.get_wallet_token_balance(
                    chain=chain,
                    wallet=wallet_addr,
                    token_address=token_address,
                )
                
                if balance > 0:
                    # Calculate percentage
                    percentage = Decimal("0")
                    if total_supply and total_supply > 0:
                        percentage = (balance / total_supply) * 100
                    
                    wallet = SmartMoneyWallet(
                        address=wallet_addr,
                        label=wallet_config.get("label", "Smart Money"),
                        win_rate=Decimal(str(wallet_config.get("win_rate", 0))) if wallet_config.get("win_rate") else None,
                        avg_roi=Decimal(str(wallet_config.get("avg_roi", 0))) if wallet_config.get("avg_roi") else None,
                        balance=balance,
                        percentage=percentage,
                    )
                    wallets_holding.append(wallet)
                    analysis.total_percentage += percentage
                    
            except Exception as e:
                logger.debug(f"Failed to check wallet {wallet_addr[:8]}: {e}")
                continue
        
        analysis.wallets_holding = len(wallets_holding)
        analysis.wallets = wallets_holding[:5]  # Only include top 5
        
        # Determine signal
        if analysis.wallets_holding >= 3 or analysis.total_percentage >= 5:
            analysis.is_bullish_signal = True
        
        return analysis

    def add_wallet(self, address: str, label: str, **kwargs) -> None:
        """Add a wallet to track."""
        self.tracked_wallets.append({
            "address": address,
            "label": label,
            **kwargs,
        })

    def remove_wallet(self, address: str) -> bool:
        """Remove a wallet from tracking."""
        original_len = len(self.tracked_wallets)
        self.tracked_wallets = [
            w for w in self.tracked_wallets 
            if w.get("address") != address
        ]
        return len(self.tracked_wallets) < original_len
