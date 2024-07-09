"""
Token data models.

These models represent token data from external providers (Birdeye).
Extended for PumpFun scanner with dev analysis, first buyers, and sniper detection.
"""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field


# ═══════════════════════════════════════════════════════════════════════════════
# CREATION & DEV ANALYSIS
# ═══════════════════════════════════════════════════════════════════════════════


class TokenCreation(BaseModel):
    """Token creation information (Solana only)."""

    tx_hash: str = Field(..., description="Creation transaction hash")
    block_time: datetime = Field(..., description="Block timestamp")
    creator_address: str = Field(..., description="Token deployer/creator address")
    slot: Optional[int] = Field(None, description="Solana slot number")


class MemeTokenInfo(BaseModel):
    """
    Meme token metadata from Birdeye GET /defi/v3/token/meme/detail/single.
    Solana only (e.g. PumpFun). EVM uses different endpoints.

    source: Birdeye API designation per docs (Supported meme sources).
    Examples: pump_dot_fun, pump_amm, meteora_dynamic_bonding_curve, bonkswap.
    """

    source: str = Field(..., description="Platform id (Birdeye value: pump_dot_fun, bonkswap, etc.)")
    creation_time: int = Field(..., description="Unix timestamp of creation")
    creator: Optional[str] = Field(None, description="Creator wallet address")
    graduated: bool = Field(default=False, description="Whether bonding curve graduated")
    graduated_time: Optional[int] = Field(None, description="Unix timestamp when graduated")
    progress_percent: Optional[float] = Field(None, description="Bonding curve progress 0-100")
    creation_slot: Optional[int] = Field(None, description="Solana slot at creation (for block-zero)")
    creation_tx_hash: Optional[str] = Field(None, description="Creation tx hash")


class DevAnalysis(BaseModel):
    """Developer/creator wallet analysis."""

    address: str = Field(..., description="Dev wallet address")
    
    # Current holdings
    token_balance: Decimal = Field(default=Decimal("0"), description="Current token balance")
    token_percentage: Decimal = Field(default=Decimal("0"), description="% of supply held")
    sol_balance: Optional[Decimal] = Field(None, description="Current SOL balance")
    
    # Initial holdings (at launch)
    initial_percentage: Optional[Decimal] = Field(None, description="Initial % of supply held at launch")
    
    # Historical (if we can calculate)
    sold_percentage: Optional[Decimal] = Field(None, description="% of initial holdings sold")
    realized_pnl_usd: Optional[Decimal] = Field(None, description="Realized profit/loss in USD")
    
    # Risk flags
    is_active: bool = Field(default=True, description="Wallet has recent activity")
    sold_all: bool = Field(default=False, description="Dev sold 100%")


class PriceHistory(BaseModel):
    """Price history for launch MC / ATH tracking."""

    launch_price: Optional[Decimal] = Field(None, description="Price at launch")
    launch_mc: Optional[Decimal] = Field(None, description="Market cap at launch")
    
    ath_price: Optional[Decimal] = Field(None, description="All-time high price")
    ath_mc: Optional[Decimal] = Field(None, description="All-time high market cap")
    ath_timestamp: Optional[datetime] = Field(None, description="When ATH was hit")
    
    # Calculated fields
    current_multiplier: Optional[Decimal] = Field(None, description="Current MC / Launch MC (Xx)")
    ath_multiplier: Optional[Decimal] = Field(None, description="ATH MC / Launch MC (Xx)")
    from_ath_percentage: Optional[Decimal] = Field(None, description="% down from ATH")


class TokenHealth(BaseModel):
    """
    Token health/status indicators.
    
    Used to detect rugged, abandoned, or dead tokens.
    Based on trading activity from Birdeye's trade-data endpoint.
    """
    
    # Last trade info
    last_trade_unix_time: Optional[int] = Field(None, description="Unix timestamp of last trade")
    last_trade_hours_ago: Optional[float] = Field(None, description="Hours since last trade")
    
    # Activity metrics
    liquidity: Decimal = Field(default=Decimal("0"), description="Current liquidity USD")
    volume_24h: Decimal = Field(default=Decimal("0"), description="24h volume USD")
    trades_24h: int = Field(default=0, description="Number of trades in 24h")
    unique_wallets_24h: int = Field(default=0, description="Unique wallets in 24h")
    
    # Status flags (inferred from activity)
    is_active: bool = Field(default=True, description="Has recent trading activity")
    is_dead: bool = Field(default=False, description="No trades in 24h+ and low volume")
    is_rugged: bool = Field(default=False, description="Very low liquidity, likely rugged")
    is_abandoned: bool = Field(default=False, description="No activity, dev likely abandoned")
    
    # Warning message
    status_message: Optional[str] = Field(None, description="Human-readable status")


# ═══════════════════════════════════════════════════════════════════════════════
# FIRST BUYERS & SNIPER DETECTION
# ═══════════════════════════════════════════════════════════════════════════════


class FirstBuyer(BaseModel):
    """Individual first buyer information."""

    address: str = Field(..., description="Buyer wallet address")
    tx_hash: str = Field(..., description="Buy transaction hash")
    timestamp: datetime = Field(..., description="Buy timestamp")
    
    # Buy details
    amount_tokens: Decimal = Field(..., description="Tokens bought")
    amount_sol: Optional[Decimal] = Field(None, description="SOL spent")
    amount_usd: Optional[Decimal] = Field(None, description="USD value at time")
    
    # Block info for sniper detection
    block_number: Optional[int] = Field(None, description="Block/slot number")
    is_block_zero: bool = Field(default=False, description="Bought in same block as creation")
    
    # Current status
    current_balance: Optional[Decimal] = Field(None, description="Current token balance")
    current_percentage: Optional[Decimal] = Field(None, description="Current % of supply")
    initial_percentage: Optional[Decimal] = Field(None, description="Initial % of supply at buy")
    
    # Behavior classification
    status: str = Field(default="unknown", description="hold/add/partial/exit")
    is_fresh_wallet: bool = Field(default=False, description="New wallet with no history")
    
    # Wallet stats (for whale/smart money detection)
    sol_balance: Optional[float] = Field(None, description="Current SOL balance")
    is_whale: bool = Field(default=False, description="Has >10 SOL balance")
    
    # PnL tracking (Smart Money detection)
    pnl_win_rate: Optional[float] = Field(None, description="Historical win rate (0-1)")
    pnl_total_trades: Optional[int] = Field(None, description="Total trades made")
    pnl_realized_usd: Optional[float] = Field(None, description="Realized profit in USD (per-token when from list_wallet)")
    pnl_realized_pct: Optional[float] = Field(None, description="Realized profit %")
    pnl_sold_usd: Optional[float] = Field(None, description="Total USD cashed out from selling this token (Birdeye list_wallet)")
    is_smart_money: bool = Field(default=False, description="High PnL trader")


class FirstBuyersSummary(BaseModel):
    """Summary of first N buyers behavior."""

    total_analyzed: int = Field(default=0, description="How many first buyers analyzed")
    
    # Behavior counts
    still_holding: int = Field(default=0, description="Still holding original amount")
    added_more: int = Field(default=0, description="Bought more after initial")
    partially_sold: int = Field(default=0, description="Sold some but not all")
    fully_exited: int = Field(default=0, description="Sold everything")
    
    # Percentages of supply
    current_holding_pct: Decimal = Field(default=Decimal("0"), description="Current % held by first buyers")
    initial_holding_pct: Decimal = Field(default=Decimal("0"), description="Initial % bought")
    
    # Sniper detection
    block_zero_snipers: int = Field(default=0, description="Bought in block 0")
    block_zero_percentage: Decimal = Field(default=Decimal("0"), description="% held by block 0 snipers")
    fresh_wallets: int = Field(default=0, description="New wallets with no history")
    fresh_wallets_percentage: Decimal = Field(default=Decimal("0"), description="% held by fresh wallets")


class SniperAnalysis(BaseModel):
    """Detailed sniper/insider detection."""

    # Block 0 analysis
    block_zero_count: int = Field(default=0, description="Wallets that bought in first block")
    block_zero_percentage: Decimal = Field(default=Decimal("0"), description="% of supply at buy (initial)")
    left_percentage: Decimal = Field(default=Decimal("0"), description="% of supply still held by block-zero snipers")
    block_zero_sol: Decimal = Field(default=Decimal("0"), description="Total SOL spent by snipers")
    creator_is_block_zero: bool = Field(
        default=False, description="True if creator is among block 0 buyers (show 'incl. creator' in UI)"
    )
    
    # Bundle detection (wallets funded from same source)
    bundled_wallets: int = Field(default=0, description="Wallets from same funding source")
    bundled_initial_percentage: Decimal = Field(default=Decimal("0"), description="Initial % held by bundled wallets at buy")
    bundled_percentage: Decimal = Field(default=Decimal("0"), description="% held by bundled wallets (current)")
    
    # Fresh wallets (no prior history)
    fresh_wallet_count: int = Field(default=0, description="New wallets holding")
    fresh_wallet_percentage: Decimal = Field(default=Decimal("0"), description="% held by fresh wallets")
    
    # Insider score (0-100, higher = more suspicious)
    insider_score: int = Field(default=0, description="Aggregate insider risk score")
    insider_level: str = Field(default="UNKNOWN", description="LOW/MEDIUM/HIGH/CRITICAL")


# ═══════════════════════════════════════════════════════════════════════════════
# BONDING CURVE STATUS
# ═══════════════════════════════════════════════════════════════════════════════


class BondingCurveStatus(BaseModel):
    """PumpFun bonding curve status."""

    is_graduated: bool = Field(default=False, description="Has migrated to Raydium")
    platform: str = Field(default="unknown", description="pump/raydium/etc")
    
    # If still on bonding curve
    curve_percentage: Optional[Decimal] = Field(None, description="% of curve filled")
    sol_to_graduate: Optional[Decimal] = Field(None, description="SOL needed to graduate")
    
    # Migration info
    graduated_at: Optional[datetime] = Field(None, description="When it migrated")
    migration_pool: Optional[str] = Field(None, description="Raydium pool address")


# ═══════════════════════════════════════════════════════════════════════════════
# DEV HISTORY
# ═══════════════════════════════════════════════════════════════════════════════


class DevToken(BaseModel):
    """A token previously deployed by this dev."""

    address: str = Field(..., description="Token contract address")
    name: str = Field(default="Unknown", description="Token name")
    symbol: str = Field(default="???", description="Token symbol")
    created_at: Optional[datetime] = Field(None, description="When created")
    
    # Outcome
    status: str = Field(default="unknown", description="alive/dead/rugged")
    peak_mc: Optional[Decimal] = Field(None, description="Peak market cap achieved")
    current_mc: Optional[Decimal] = Field(None, description="Current market cap")


class DevHistory(BaseModel):
    """Developer's token creation history."""

    dev_address: str = Field(..., description="Developer wallet address")
    total_tokens: int = Field(default=0, description="Total tokens created")
    
    # Token breakdown
    tokens: list[DevToken] = Field(default_factory=list, description="Previous tokens")
    
    # Statistics
    rugged_count: int = Field(default=0, description="Tokens that rugged")
    alive_count: int = Field(default=0, description="Tokens still alive")
    dead_count: int = Field(default=0, description="Tokens that died naturally")
    
    # Risk assessment
    is_serial_rugger: bool = Field(default=False, description="Has rugged multiple times")
    trust_score: int = Field(default=50, description="Trust score 0-100")


# ═══════════════════════════════════════════════════════════════════════════════
# SMART MONEY TRACKING
# ═══════════════════════════════════════════════════════════════════════════════


class SmartMoneyWallet(BaseModel):
    """A known smart money / profitable wallet."""

    address: str = Field(..., description="Wallet address")
    label: str = Field(default="Smart Money", description="Label/name")
    
    # Performance
    win_rate: Optional[Decimal] = Field(None, description="Historical win rate %")
    avg_roi: Optional[Decimal] = Field(None, description="Average ROI %")
    total_trades: Optional[int] = Field(None, description="Total trades tracked")
    
    # Current position in this token
    balance: Decimal = Field(default=Decimal("0"), description="Token balance")
    percentage: Decimal = Field(default=Decimal("0"), description="% of supply")
    
    # Entry info
    entry_price: Optional[Decimal] = Field(None, description="Price when they entered")
    unrealized_pnl: Optional[Decimal] = Field(None, description="Unrealized P&L")


class SmartMoneyAnalysis(BaseModel):
    """Smart money wallet analysis for a token."""

    # How many tracked wallets hold this token
    wallets_holding: int = Field(default=0, description="Smart wallets holding")
    total_percentage: Decimal = Field(default=Decimal("0"), description="% held by smart money")
    
    # Individual wallet details
    wallets: list[SmartMoneyWallet] = Field(
        default_factory=list,
        description="Smart money wallets holding"
    )
    
    # Signals
    is_bullish_signal: bool = Field(default=False, description="Smart money accumulating")
    is_bearish_signal: bool = Field(default=False, description="Smart money exiting")


# ═══════════════════════════════════════════════════════════════════════════════
# ORIGINAL MODELS (ENHANCED)
# ═══════════════════════════════════════════════════════════════════════════════


class TokenOverview(BaseModel):
    """Basic token information."""

    address: str = Field(..., description="Token contract address")
    chain: str = Field(..., description="Blockchain (solana, ethereum, base, etc.)")
    name: str = Field(..., description="Token name")
    symbol: str = Field(..., description="Token symbol")
    decimals: int = Field(..., description="Token decimals")
    logo_uri: Optional[str] = Field(None, description="Token logo URL")
    
    # Supply info
    total_supply: Optional[Decimal] = Field(None, description="Total token supply")
    circulating_supply: Optional[Decimal] = Field(None, description="Circulating supply")
    
    # Holder info
    holder_count: Optional[int] = Field(None, description="Total number of token holders")

    # Timestamps
    created_at: Optional[datetime] = Field(None, description="Token creation time")


class TokenMarket(BaseModel):
    """Market data for a token."""

    price_usd: Decimal = Field(..., description="Current price in USD")
    price_change_24h: Optional[Decimal] = Field(None, description="24h price change %")
    price_change_1h: Optional[Decimal] = Field(None, description="1h price change %")
    
    market_cap: Optional[Decimal] = Field(None, description="Market cap in USD")
    fully_diluted_valuation: Optional[Decimal] = Field(None, description="FDV in USD")
    
    volume_24h: Optional[Decimal] = Field(None, description="24h trading volume in USD")
    liquidity_usd: Optional[Decimal] = Field(None, description="Total liquidity in USD")
    
    # Trading activity
    buy_24h: Optional[int] = Field(None, description="Number of buys in 24h")
    buy_5m: Optional[int] = Field(None, description="Number of buys in last 5 minutes")
    sell_24h: Optional[int] = Field(None, description="Number of sells in 24h")
    unique_wallets_24h: Optional[int] = Field(None, description="Unique wallets traded 24h")
    
    # Unique wallet metrics from v3 market-data (short-term tracking)
    unique_wallets_1m: Optional[int] = Field(None, description="Unique wallets in last 1 minute")
    unique_wallets_1m_change_percent: Optional[Decimal] = Field(None, description="% change in unique wallets (1m)")
    unique_wallets_5m: Optional[int] = Field(None, description="Unique wallets in last 5 minutes")
    unique_wallets_5m_change_percent: Optional[Decimal] = Field(None, description="% change in unique wallets (5m)")
    unique_wallets_1h: Optional[int] = Field(None, description="Unique wallets in last 1 hour")
    unique_wallets_1h_change_percent: Optional[Decimal] = Field(None, description="% change in unique wallets (1h)")
    
    # Holder count metrics from trade-data endpoint (short-term tracking)
    holder_count_1m: Optional[int] = Field(None, description="Holder count in last 1 minute")
    holder_count_1m_change_percent: Optional[Decimal] = Field(None, description="% change in holder count (1m)")
    holder_count_5m: Optional[int] = Field(None, description="Holder count in last 5 minutes")
    holder_count_5m_change_percent: Optional[Decimal] = Field(None, description="% change in holder count (5m)")
    holder_count_15m: Optional[int] = Field(None, description="Holder count in last 15 minutes")
    holder_count_15m_change_percent: Optional[Decimal] = Field(None, description="% change in holder count (15m)")
    holder_count_1h: Optional[int] = Field(None, description="Holder count in last 1 hour")
    holder_count_1h_change_percent: Optional[Decimal] = Field(None, description="% change in holder count (1h)")


class TokenSecurity(BaseModel):
    """Security analysis for a token."""

    # Mint/Freeze authorities (Solana-specific)
    mint_authority: Optional[str] = Field(None, description="Mint authority address")
    freeze_authority: Optional[str] = Field(None, description="Freeze authority address")
    is_mint_revoked: Optional[bool] = Field(None, description="Whether mint is revoked")
    is_freeze_revoked: Optional[bool] = Field(None, description="Whether freeze is revoked")

    # Creator info
    creator_address: Optional[str] = Field(None, description="Token creator address")
    creator_balance: Optional[Decimal] = Field(None, description="Creator's token balance")
    creator_percentage: Optional[Decimal] = Field(None, description="Creator's % of supply")

    # Top holder concentration
    top_10_holder_percentage: Optional[Decimal] = Field(
        None, description="Percentage held by top 10 holders"
    )

    # Flags
    is_mutable: Optional[bool] = Field(None, description="Metadata is mutable")
    has_transfer_fee: Optional[bool] = Field(None, description="Token has transfer fees")


class TokenHolder(BaseModel):
    """Individual token holder information."""

    address: str = Field(..., description="Holder wallet address")
    balance: Decimal = Field(..., description="Token balance")
    percentage: Decimal = Field(..., description="Percentage of total supply")
    
    # Wallet SOL balance (for whale classification by wallet size, not token value)
    sol_balance: Optional[float] = Field(None, description="Current SOL balance in wallet")
    
    # Optional labels
    is_contract: Optional[bool] = Field(None, description="Whether address is a contract")
    label: Optional[str] = Field(None, description="Known label (e.g., 'Raydium LP')")


class TokenSocial(BaseModel):
    """Social media presence for a token."""

    website: Optional[str] = Field(None, description="Official website URL")
    twitter: Optional[str] = Field(None, description="Twitter/X handle or URL")
    telegram: Optional[str] = Field(None, description="Telegram group URL")
    discord: Optional[str] = Field(None, description="Discord server URL")
    
    # Engagement metrics (if available)
    twitter_followers: Optional[int] = Field(None, description="Twitter follower count")
