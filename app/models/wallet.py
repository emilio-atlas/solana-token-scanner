"""
Wallet forensics models.

Comprehensive wallet profiling for copy trading and alpha tracking.
"""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class WalletRiskLevel(str, Enum):
    """Wallet risk assessment levels."""
    
    SAFE = "safe"           # High win rate, consistent profits
    MODERATE = "moderate"  # Mixed results, some red flags
    HIGH = "high"          # Low win rate, insider patterns
    CRITICAL = "critical"  # Clear insider/cabal member


class FundingSourceType(str, Enum):
    """Type of funding source."""
    
    CEX = "cex"              # Centralized exchange
    BRIDGE = "bridge"         # Cross-chain bridge
    WALLET = "wallet"         # Another wallet
    UNKNOWN = "unknown"       # Unknown source


class FundingSource(BaseModel):
    """Source that funded a wallet."""
    
    address: str = Field(..., description="Funding source address")
    source_type: FundingSourceType = Field(..., description="Type of source")
    amount_sol: Decimal = Field(..., description="Amount received in SOL")
    timestamp: Optional[datetime] = Field(None, description="When funding occurred")
    signature: Optional[str] = Field(None, description="Transaction signature")
    
    # Cluster detection
    wallets_funded: int = Field(default=1, description="How many wallets funded from this source")
    is_cluster: bool = Field(default=False, description="Part of a coordinated cluster")


class WalletTrade(BaseModel):
    """Individual trade record."""
    
    signature: str = Field(..., description="Transaction signature")
    token_address: str = Field(..., description="Token mint address")
    token_symbol: Optional[str] = Field(None, description="Token symbol")
    token_name: Optional[str] = Field(None, description="Token name")
    
    # Trade details
    action: str = Field(..., description="buy or sell")
    amount_sol: Decimal = Field(..., description="SOL amount")
    token_amount: Decimal = Field(..., description="Token amount")
    price_per_token: Decimal = Field(..., description="Price at trade time")
    
    # Timing
    timestamp: datetime = Field(..., description="Trade timestamp")
    block_slot: Optional[int] = Field(None, description="Block slot")
    
    # Outcome (calculated later)
    pnl_sol: Optional[Decimal] = Field(None, description="Profit/loss in SOL")
    pnl_usd: Optional[Decimal] = Field(None, description="Profit/loss in USD")
    is_winner: Optional[bool] = Field(None, description="Was this trade profitable?")
    hold_time_minutes: Optional[int] = Field(None, description="How long token was held")


class WalletPnL(BaseModel):
    """Profit and loss analysis."""
    
    total_pnl_sol: Decimal = Field(default=Decimal("0"), description="Total PnL in SOL")
    total_pnl_usd: Decimal = Field(default=Decimal("0"), description="Total PnL in USD")
    
    # Win rate
    total_trades: int = Field(default=0, description="Total trades analyzed")
    winning_trades: int = Field(default=0, description="Number of profitable trades")
    losing_trades: int = Field(default=0, description="Number of losing trades")
    win_rate: Decimal = Field(default=Decimal("0"), description="Win rate percentage")
    
    # Performance metrics
    avg_profit_per_trade: Decimal = Field(default=Decimal("0"), description="Average profit per trade")
    avg_hold_time_minutes: int = Field(default=0, description="Average hold time")
    largest_win_sol: Decimal = Field(default=Decimal("0"), description="Largest single win")
    largest_loss_sol: Decimal = Field(default=Decimal("0"), description="Largest single loss")
    
    # Trading style
    trading_style: str = Field(default="unknown", description="scalper, swing, hodler, insider")
    
    # Recent performance
    pnl_7d_sol: Decimal = Field(default=Decimal("0"), description="PnL last 7 days")
    pnl_30d_sol: Decimal = Field(default=Decimal("0"), description="PnL last 30 days")


class WalletForensics(BaseModel):
    """Forensic analysis flags."""
    
    # Freshness
    is_fresh_wallet: bool = Field(default=False, description="New wallet with no history")
    wallet_age_days: Optional[int] = Field(None, description="Wallet age in days")
    first_transaction_at: Optional[datetime] = Field(None, description="First transaction timestamp")
    
    # Funding analysis
    funding_source: Optional[FundingSource] = Field(None, description="Primary funding source")
    is_cluster_member: bool = Field(default=False, description="Part of coordinated cluster")
    cluster_size: int = Field(default=0, description="Number of wallets in cluster")
    
    # Insider patterns
    is_block_zero_buyer: bool = Field(default=False, description="Often buys in first block")
    block_zero_trades: int = Field(default=0, description="Number of block 0 trades")
    insider_score: Decimal = Field(default=Decimal("0"), description="Insider risk score 0-100")
    
    # Wash trading
    suspected_wash_trading: bool = Field(default=False, description="Possible wash trading")
    self_trade_count: int = Field(default=0, description="Trades with self/linked wallets")
    
    # Token overlap (cabal detection)
    common_tokens_with_cluster: list[str] = Field(
        default_factory=list,
        description="Tokens held by multiple cluster members"
    )


class WalletProfile(BaseModel):
    """
    Complete wallet profile for copy trading analysis.
    
    Provides comprehensive wallet intelligence including:
    - PnL analytics
    - Win rate & consistency
    - Funding source tracing
    - Cabal/cluster detection
    - Risk assessment
    """
    
    # Basic info
    address: str = Field(..., description="Wallet address")
    chain: str = Field(default="solana", description="Blockchain")
    
    # Current state
    sol_balance: Decimal = Field(default=Decimal("0"), description="Current SOL balance")
    token_count: int = Field(default=0, description="Number of token holdings")
    total_portfolio_value_usd: Optional[Decimal] = Field(None, description="Total portfolio value")
    
    # Performance
    pnl: WalletPnL = Field(..., description="Profit and loss analysis")
    
    # Forensics
    forensics: WalletForensics = Field(..., description="Forensic analysis")
    
    # Risk assessment
    risk_level: WalletRiskLevel = Field(default=WalletRiskLevel.MODERATE, description="Risk level")
    trust_score: int = Field(default=5, ge=0, le=10, description="Trust score 0-10")
    
    # Top holdings
    top_holdings: list[dict] = Field(
        default_factory=list,
        description="Top token holdings with balances"
    )
    
    # Recent trades
    recent_trades: list[WalletTrade] = Field(
        default_factory=list,
        description="Recent trades (last 50)"
    )
    
    # Metadata
    analyzed_at: datetime = Field(default_factory=datetime.utcnow)
    analysis_duration_seconds: Optional[float] = Field(None, description="How long analysis took")
