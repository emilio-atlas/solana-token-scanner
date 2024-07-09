"""
Scoring models.

These models represent the scoring system with database-backed heuristics.
"""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class HeuristicCategory(str, Enum):
    """Categories for scoring heuristics."""

    HOLDER = "holder"
    WHALE = "whale"
    MARKET = "market"
    SOCIAL = "social"
    SECURITY = "security"
    DEV = "dev"          # Developer wallet analysis
    SNIPER = "sniper"    # Sniper/insider detection


class ScoreLevel(str, Enum):
    """Score level indicators."""

    GREEN = "green"   # Good/Safe
    YELLOW = "yellow"  # Caution
    RED = "red"        # Warning/Danger


class Heuristic(BaseModel):
    """
    A single scoring heuristic loaded from database.
    
    Heuristics define how raw data is converted to scores.
    All thresholds and weights are adjustable via database.
    """

    id: int = Field(..., description="Database ID")
    category: HeuristicCategory = Field(..., description="Scoring category")
    name: str = Field(..., description="Heuristic identifier (e.g., 'top_holder_pct')")
    description: Optional[str] = Field(None, description="Human-readable description")
    weight: Decimal = Field(default=Decimal("1.0"), description="Score weight multiplier")
    thresholds: dict[str, Any] = Field(
        ..., 
        description="Thresholds for scoring (e.g., {'green': 10, 'yellow': 25, 'red': 50})"
    )
    enabled: bool = Field(default=True, description="Whether heuristic is active")
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class ScoreBreakdown(BaseModel):
    """Individual score component with details."""

    category: HeuristicCategory = Field(..., description="Score category")
    name: str = Field(..., description="Score name")
    score: Decimal = Field(..., ge=0, le=100, description="Score value 0-100")
    level: ScoreLevel = Field(..., description="Score level indicator")
    weight: Decimal = Field(..., description="Weight applied to this score")
    raw_value: Optional[Any] = Field(None, description="Raw value that was scored")
    explanation: Optional[str] = Field(None, description="Human-readable explanation")


class ScoreResult(BaseModel):
    """Complete scoring result for a token."""

    overall_score: Decimal = Field(..., ge=0, le=100, description="Overall score 0-100")
    overall_level: ScoreLevel = Field(..., description="Overall level indicator")
    
    # Category scores
    holder_score: Optional[Decimal] = Field(None, ge=0, le=100)
    whale_score: Optional[Decimal] = Field(None, ge=0, le=100)
    market_score: Optional[Decimal] = Field(None, ge=0, le=100)
    social_score: Optional[Decimal] = Field(None, ge=0, le=100)
    security_score: Optional[Decimal] = Field(None, ge=0, le=100)
    
    # PumpFun scanner additions
    dev_score: Optional[Decimal] = Field(None, ge=0, le=100, description="Developer wallet risk score")
    sniper_score: Optional[Decimal] = Field(None, ge=0, le=100, description="Sniper/insider risk score")
    
    # Detailed breakdown
    breakdown: list[ScoreBreakdown] = Field(
        default_factory=list,
        description="Individual score components"
    )
    
    # Metadata
    calculated_at: datetime = Field(default_factory=datetime.utcnow)
