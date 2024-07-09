"""
API response models.

Consistent response structures for both bot and API.
Extended for Ultimate PumpFun Scanner.
"""

from datetime import datetime
from typing import Any, Generic, Optional, TypeVar

from pydantic import BaseModel, Field

from app.models.token import (
    TokenOverview,
    TokenMarket,
    TokenSecurity,
    TokenHolder,
    TokenSocial,
    TokenCreation,
    MemeTokenInfo,
    TokenHealth,
    DevAnalysis,
    DevHistory,
    PriceHistory,
    FirstBuyer,
    FirstBuyersSummary,
    SniperAnalysis,
    BondingCurveStatus,
    SmartMoneyAnalysis,
)
from app.models.scores import ScoreResult


T = TypeVar("T")


class APIResponse(BaseModel, Generic[T]):
    """Generic API response wrapper."""

    success: bool = Field(..., description="Whether request was successful")
    data: Optional[T] = Field(None, description="Response data")
    error: Optional[str] = Field(None, description="Error message if failed")
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class ErrorResponse(BaseModel):
    """Error response structure."""

    success: bool = Field(default=False)
    error: str = Field(..., description="Error message")
    error_code: Optional[str] = Field(None, description="Error code for programmatic handling")
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class ScanResponse(BaseModel):
    """
    Complete token scan response.
    
    Extended for Ultimate PumpFun Scanner with:
    - Creation info & token age
    - Dev wallet analysis
    - Launch MC & ATH tracking
    - First buyers tracking
    - Sniper/bundle detection
    - Bonding curve status
    """

    # ═══════════════════════════════════════════════════════════════════════════
    # CORE TOKEN DATA
    # ═══════════════════════════════════════════════════════════════════════════
    
    overview: TokenOverview = Field(..., description="Basic token info")
    market: TokenMarket = Field(..., description="Market data")
    security: TokenSecurity = Field(..., description="Security analysis")
    holders: list[TokenHolder] = Field(
        default_factory=list,
        description="Top token holders"
    )
    social: Optional[TokenSocial] = Field(None, description="Social presence")
    
    # ═══════════════════════════════════════════════════════════════════════════
    # PUMPFUN SCANNER EXTENSIONS
    # ═══════════════════════════════════════════════════════════════════════════
    
    # Creation & Age
    creation: Optional[TokenCreation] = Field(None, description="Token creation info")
    token_age_seconds: Optional[int] = Field(None, description="Token age in seconds")
    meme_info: Optional[MemeTokenInfo] = Field(
        None, description="Meme token metadata (Solana PumpFun etc.); EVM uses different endpoints"
    )
    
    # Dev Analysis
    dev: Optional[DevAnalysis] = Field(None, description="Developer wallet analysis")
    dev_history: Optional[DevHistory] = Field(None, description="Dev's previous tokens")
    
    # Price History (Launch MC, ATH)
    price_history: Optional[PriceHistory] = Field(None, description="Launch MC and ATH data")
    
    # First Buyers & Snipers
    first_buyers: list[FirstBuyer] = Field(
        default_factory=list,
        description="First N buyers"
    )
    first_buyers_summary: Optional[FirstBuyersSummary] = Field(
        None, description="Summary of first buyer behavior"
    )
    snipers: Optional[SniperAnalysis] = Field(None, description="Sniper/insider detection")
    
    # Bonding Curve (PumpFun specific)
    bonding_curve: Optional[BondingCurveStatus] = Field(
        None, description="Bonding curve / migration status"
    )
    
    # Smart Money
    smart_money: Optional[SmartMoneyAnalysis] = Field(
        None, description="Smart money wallet analysis"
    )
    
    # Token Health (Rugged/Dead detection)
    health: Optional[TokenHealth] = Field(
        None, description="Token health/status indicators"
    )
    
    # ═══════════════════════════════════════════════════════════════════════════
    # SCORING & METADATA
    # ═══════════════════════════════════════════════════════════════════════════
    
    scores: ScoreResult = Field(..., description="Scoring analysis")
    
    chain: str = Field(..., description="Blockchain")
    address: str = Field(..., description="Token address")
    scanned_at: datetime = Field(default_factory=datetime.utcnow)
    cached: bool = Field(default=False, description="Whether result was from cache")
    quick_scan: bool = Field(
        default=False,
        description="True if this was a quick scan; full data loads on first Holders/First Buyers click",
    )
