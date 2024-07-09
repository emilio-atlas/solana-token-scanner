"""
KOL (Key Opinion Leader) models.

Tracks influencers, their calls, and performance metrics.

KOLs can be tracked by:
- X (Twitter) handle
- Telegram handle
- Wallet address
"""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class KolTier(str, Enum):
    """KOL reputation tiers based on performance."""
    
    WHALE = "whale"           # Large holder, high win rate
    ALPHA = "alpha"           # Consistent early calls
    DEGEN = "degen"           # High risk, mixed results
    UNVERIFIED = "unverified" # Not yet rated


class CallSource(str, Enum):
    """Where the token call was made."""
    
    TWITTER = "twitter"
    TELEGRAM = "telegram"
    ON_CHAIN = "on_chain"     # Detected from wallet activity
    MANUAL = "manual"         # Manually logged


class CallStatus(str, Enum):
    """Outcome of a token call."""
    
    ACTIVE = "active"         # Still in play
    HIT_TARGET = "hit_target" # Reached 2x+ or target
    RUGGED = "rugged"         # Token rugged
    DEAD = "dead"             # Token died without rug


class Kol(BaseModel):
    """
    Key Opinion Leader (influencer/caller).
    
    Tracks performance metrics across all their calls.
    Can be identified by X handle, Telegram, or wallet.
    """
    
    id: int = Field(..., description="Database ID")
    
    # ─────────────────────────────────────────────────────────────────────────
    # IDENTITY
    # ─────────────────────────────────────────────────────────────────────────
    name: str = Field(..., description="Display name")
    x_handle: Optional[str] = Field(None, description="Twitter/X handle (without @)")
    x_user_id: Optional[str] = Field(None, description="Twitter/X numeric user ID")
    telegram_handle: Optional[str] = Field(None, description="Telegram @username")
    telegram_user_id: Optional[int] = Field(None, description="Telegram user ID")
    
    # ─────────────────────────────────────────────────────────────────────────
    # WALLETS
    # ─────────────────────────────────────────────────────────────────────────
    wallets: list[str] = Field(
        default=[], 
        description="Known wallet addresses"
    )
    primary_wallet: Optional[str] = Field(
        None, 
        description="Main wallet for tracking"
    )
    
    # ─────────────────────────────────────────────────────────────────────────
    # SOCIAL METRICS
    # ─────────────────────────────────────────────────────────────────────────
    followers_count: int = Field(default=0, description="X followers")
    subscribers_count: int = Field(default=0, description="Telegram subscribers")
    
    # ─────────────────────────────────────────────────────────────────────────
    # PERFORMANCE METRICS
    # ─────────────────────────────────────────────────────────────────────────
    total_calls: int = Field(default=0, description="Total token calls")
    successful_calls: int = Field(default=0, description="Calls that hit 2x+")
    avg_call_return: Decimal = Field(
        default=Decimal("0"), 
        description="Average return on calls"
    )
    win_rate: Decimal = Field(
        default=Decimal("0"), 
        description="Win rate percentage"
    )
    
    # ─────────────────────────────────────────────────────────────────────────
    # TRUST & STATUS
    # ─────────────────────────────────────────────────────────────────────────
    tier: KolTier = Field(default=KolTier.UNVERIFIED)
    is_verified: bool = Field(default=False, description="Manually verified")
    is_active: bool = Field(default=True, description="Still actively calling")
    
    # Notes & tags
    notes: Optional[str] = Field(None, description="Admin notes")
    tags: list[str] = Field(default=[], description="Tags for filtering")
    
    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    last_call_at: Optional[datetime] = Field(None, description="Last token call")


class TokenCall(BaseModel):
    """
    Record of a KOL calling/promoting a token.
    
    Tracks the call source, price at call time, and performance.
    This is the core data for KOL performance analysis.
    """
    
    id: int = Field(..., description="Database ID")
    kol_id: int = Field(..., description="KOL who made the call")
    
    # ─────────────────────────────────────────────────────────────────────────
    # TOKEN INFO
    # ─────────────────────────────────────────────────────────────────────────
    chain: str = Field(..., description="Blockchain")
    token_address: str = Field(..., description="Token address")
    token_name: Optional[str] = Field(None, description="Token name")
    token_symbol: Optional[str] = Field(None, description="Token symbol")
    
    # ─────────────────────────────────────────────────────────────────────────
    # CALL SOURCE
    # ─────────────────────────────────────────────────────────────────────────
    source: CallSource = Field(..., description="Where they called it")
    source_url: Optional[str] = Field(None, description="Link to the call")
    source_message_id: Optional[str] = Field(None, description="Tweet/message ID")
    
    # ─────────────────────────────────────────────────────────────────────────
    # PRICE AT CALL
    # ─────────────────────────────────────────────────────────────────────────
    call_price: Optional[Decimal] = Field(None, description="Price when called")
    call_market_cap: Optional[Decimal] = Field(None, description="MC when called")
    call_liquidity: Optional[Decimal] = Field(None, description="Liquidity when called")
    
    # ─────────────────────────────────────────────────────────────────────────
    # PERFORMANCE TRACKING
    # ─────────────────────────────────────────────────────────────────────────
    ath_price: Optional[Decimal] = Field(None, description="ATH after call")
    ath_multiplier: Optional[Decimal] = Field(None, description="ATH / call price")
    ath_timestamp: Optional[datetime] = None
    
    current_price: Optional[Decimal] = Field(None, description="Current price")
    current_multiplier: Optional[Decimal] = Field(None, description="Current / call")
    
    # ─────────────────────────────────────────────────────────────────────────
    # OUTCOME
    # ─────────────────────────────────────────────────────────────────────────
    status: CallStatus = Field(default=CallStatus.ACTIVE)
    peak_return: Optional[Decimal] = Field(None, description="Best return %")
    
    # ─────────────────────────────────────────────────────────────────────────
    # DETECTION
    # ─────────────────────────────────────────────────────────────────────────
    detected_by: str = Field(
        default="manual", 
        description="How call was detected"
    )  # manual, x_monitor, wallet_monitor
    detected_at: datetime = Field(default_factory=datetime.utcnow)
    
    # ─────────────────────────────────────────────────────────────────────────
    # TIMESTAMPS
    # ─────────────────────────────────────────────────────────────────────────
    called_at: datetime = Field(..., description="When the call was made")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class SmartMoneyWallet(BaseModel):
    """
    Known profitable/smart money wallet.
    
    Separate from KOLs - these are wallets to track,
    not necessarily influencers.
    """
    
    id: int = Field(..., description="Database ID")
    address: str = Field(..., description="Wallet address")
    chain: str = Field(default="solana")
    label: Optional[str] = Field(None, description="Optional label")
    
    # Metrics
    win_rate: Decimal = Field(default=Decimal("0"))
    avg_roi: Decimal = Field(default=Decimal("0"))
    total_trades: int = Field(default=0)
    profitable_trades: int = Field(default=0)
    
    # Status
    tier: str = Field(default="tracked")  # whale, alpha, degen, tracked
    source: str = Field(default="manual")  # manual, imported, detected
    is_active: bool = Field(default=True)
    
    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    last_trade_at: Optional[datetime] = None


class TrendingToken(BaseModel):
    """
    Token that is trending based on scan velocity.
    
    Used for trending alerts and leaderboards.
    """
    
    id: int = Field(..., description="Database ID")
    
    # Token info
    chain: str
    token_address: str
    token_name: Optional[str] = None
    token_symbol: Optional[str] = None
    
    # Trending metrics
    scans_1h: int = Field(default=0, description="Scans in last hour")
    scans_24h: int = Field(default=0, description="Scans in last 24 hours")
    unique_users_1h: int = Field(default=0, description="Unique users scanning")
    unique_groups_1h: int = Field(default=0, description="Unique groups scanning")
    scan_count: int = Field(default=0, description="All-time scan/click count (internal heat)")
    
    # Velocity
    velocity_score: Decimal = Field(default=Decimal("0"))
    trend_direction: str = Field(default="stable")  # rising, stable, falling
    
    # Position
    rank: Optional[int] = Field(None, description="Current trending rank")
    peak_rank: Optional[int] = Field(None, description="Best rank achieved")
    
    # Timestamps
    first_trending_at: Optional[datetime] = None
    last_scan_at: Optional[datetime] = None
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class NotificationLog(BaseModel):
    """
    Record of a notification sent to a user or group.
    
    Used for analytics and preventing duplicate notifications.
    """
    
    id: int = Field(..., description="Database ID")
    
    # Recipient
    recipient_type: str  # user, group
    recipient_id: int  # telegram_id
    
    # Type
    notification_type: str  # kol_call, trending, smart_money, etc.
    
    # Reference
    reference_type: Optional[str] = None  # token_call, scan, etc.
    reference_id: Optional[int] = None
    
    # Token (for deduplication)
    chain: Optional[str] = None
    token_address: Optional[str] = None
    
    # Message
    telegram_message_id: Optional[int] = None
    message_text: Optional[str] = None
    
    # Status
    status: str = Field(default="sent")  # pending, sent, failed, clicked
    error_message: Optional[str] = None
    
    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    clicked_at: Optional[datetime] = None
