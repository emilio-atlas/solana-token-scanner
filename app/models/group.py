"""
Group models.

Telegram group/channel management with per-group settings.

Groups can have:
- Custom settings (notifications, filters, rate limits)
- Admin permissions
- KOL subscriptions
"""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class GroupType(str, Enum):
    """Telegram group types."""
    
    GROUP = "group"
    SUPERGROUP = "supergroup"
    CHANNEL = "channel"


class AdminRole(str, Enum):
    """Admin permission levels."""
    
    OWNER = "owner"          # Full control
    ADMIN = "admin"          # Can edit settings
    MODERATOR = "moderator"  # Limited permissions


class Group(BaseModel):
    """
    Telegram group or channel where bot is active.
    
    Each group can have custom settings configured by admins.
    """
    
    id: int = Field(..., description="Database ID")
    telegram_id: int = Field(..., description="Telegram chat ID")
    title: Optional[str] = Field(None, description="Group title")
    username: Optional[str] = Field(None, description="@username if public")
    group_type: GroupType = Field(default=GroupType.GROUP)
    
    # Status
    is_active: bool = Field(default=True, description="Bot is active")
    is_premium: bool = Field(default=False, description="Premium group")
    
    # Stats
    member_count: int = Field(default=0)
    total_scans: int = Field(default=0)
    
    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    last_activity_at: Optional[datetime] = None


class GroupAdmin(BaseModel):
    """
    Group administrator with permissions.
    
    Admins can configure group settings based on their role.
    """
    
    id: int = Field(..., description="Database ID")
    group_id: int = Field(..., description="Group ID")
    user_id: int = Field(..., description="User ID")
    
    # Role & permissions
    role: AdminRole = Field(default=AdminRole.ADMIN)
    can_edit_settings: bool = Field(default=True)
    can_manage_notifications: bool = Field(default=True)
    can_manage_kols: bool = Field(default=True)
    
    # Timestamps
    granted_at: datetime = Field(default_factory=datetime.utcnow)
    granted_by: Optional[int] = None


class GroupSettings(BaseModel):
    """
    Per-group configurable settings.
    
    Admins can customize bot behavior for their specific group.
    """
    
    id: int = Field(..., description="Database ID")
    group_id: int = Field(..., description="Group ID")
    
    # ─────────────────────────────────────────────────────────────────────────
    # SCAN SETTINGS
    # ─────────────────────────────────────────────────────────────────────────
    auto_scan_enabled: bool = Field(
        default=True, 
        description="Auto-scan pasted addresses"
    )
    min_score_to_show: int = Field(
        default=0, 
        description="Hide tokens below this score"
    )
    show_warnings: bool = Field(
        default=True, 
        description="Show red flag warnings"
    )
    compact_mode: bool = Field(
        default=False, 
        description="Use compact message format"
    )
    quick_scan_enabled: bool = Field(
        default=False, 
        description="Quick scan first (~3-5s); full data on first Holders/First Buyers click"
    )
    
    # ─────────────────────────────────────────────────────────────────────────
    # NOTIFICATION SETTINGS
    # ─────────────────────────────────────────────────────────────────────────
    
    # Trending
    trending_enabled: bool = Field(
        default=False, 
        description="Send trending alerts"
    )
    trending_min_scans: int = Field(
        default=10, 
        description="Min scans to trigger trending"
    )
    trending_chains: list[str] = Field(
        default=["solana"], 
        description="Chains to track for trending"
    )
    
    # KOL calls
    kol_calls_enabled: bool = Field(
        default=False, 
        description="Alert when tracked KOLs call"
    )
    kol_min_followers: int = Field(
        default=10000, 
        description="Min followers for KOL alerts"
    )
    
    # Smart money
    smart_money_enabled: bool = Field(
        default=False, 
        description="Alert on smart money moves"
    )
    smart_money_min_wallets: int = Field(
        default=3, 
        description="Min smart wallets to alert"
    )
    
    # New tokens
    new_tokens_enabled: bool = Field(
        default=False, 
        description="Alert on new token launches"
    )
    new_tokens_min_liquidity: int = Field(
        default=10000, 
        description="Min liquidity to alert"
    )
    
    # ─────────────────────────────────────────────────────────────────────────
    # FILTER SETTINGS
    # ─────────────────────────────────────────────────────────────────────────
    allowed_chains: list[str] = Field(
        default=["solana"], 
        description="Allowed chains"
    )
    blocked_tokens: list[str] = Field(
        default=[], 
        description="Blocked token addresses"
    )
    
    # ─────────────────────────────────────────────────────────────────────────
    # RATE LIMITING
    # ─────────────────────────────────────────────────────────────────────────
    max_scans_per_hour: int = Field(
        default=60, 
        description="Rate limit scans"
    )
    max_notifications_per_hour: int = Field(
        default=10, 
        description="Rate limit notifications"
    )
    cooldown_seconds: int = Field(
        default=5, 
        description="Min seconds between scans"
    )
    
    # Timestamps
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    updated_by: Optional[int] = None


class GroupKolSubscription(BaseModel):
    """
    Group subscription to a specific KOL.
    
    Allows groups to subscribe to alerts for specific influencers.
    """
    
    id: int = Field(..., description="Database ID")
    group_id: int = Field(..., description="Group ID")
    kol_id: int = Field(..., description="KOL ID")
    
    # Subscription settings
    is_enabled: bool = Field(default=True)
    notify_on_call: bool = Field(
        default=True, 
        description="Notify when KOL calls a token"
    )
    notify_on_buy: bool = Field(
        default=False, 
        description="Notify when KOL buys"
    )
    notify_on_sell: bool = Field(
        default=False, 
        description="Notify when KOL sells"
    )
    
    # Metadata
    subscribed_by: Optional[int] = None
    subscribed_at: datetime = Field(default_factory=datetime.utcnow)
