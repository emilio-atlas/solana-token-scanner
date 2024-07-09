"""
User models.

User management for tracking, tiers, and future monetization.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class UserTier(str, Enum):
    """User subscription tiers."""

    FREE = "free"
    PRO = "pro"
    ENTERPRISE = "enterprise"


class User(BaseModel):
    """Telegram user with tracking data."""

    id: int = Field(..., description="Database ID")
    telegram_id: int = Field(..., description="Telegram user ID")
    username: Optional[str] = Field(None, description="Telegram username")
    
    # Tier and usage
    tier: UserTier = Field(default=UserTier.FREE, description="Subscription tier")
    scans_today: int = Field(default=0, description="Scans performed today")
    scans_total: int = Field(default=0, description="Total scans performed")
    
    # Referral tracking
    referred_by: Optional[int] = Field(None, description="Referrer user ID")
    referral_count: int = Field(default=0, description="Number of users referred")
    
    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    last_scan_at: Optional[datetime] = Field(None, description="Last scan timestamp")


class ScanHistory(BaseModel):
    """Record of a token scan."""

    id: int = Field(..., description="Database ID")
    user_id: int = Field(..., description="User who performed scan")
    chat_id: int = Field(..., description="Telegram chat where scan was performed")
    
    # Token info
    chain: str = Field(..., description="Blockchain")
    address: str = Field(..., description="Token address")
    token_name: Optional[str] = Field(None, description="Token name at time of scan")
    token_symbol: Optional[str] = Field(None, description="Token symbol at time of scan")
    
    # Score at time of scan
    overall_score: Optional[float] = Field(None, description="Overall score")
    scores: Optional[dict[str, Any]] = Field(None, description="Full score breakdown JSON")
    
    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
