"""
Base Heuristic Class.

Provides the interface for all Pump.fun scoring heuristics.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional, Dict, Any

from app.database.connection import DatabasePool
from app.pumpfun.models import PumpfunToken, EarlyBuysSummary


# ═══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class HeuristicResult:
    """Result from evaluating a heuristic."""
    
    name: str
    points: int
    is_reject: bool = False
    rejection_reason: Optional[str] = None
    details: Dict[str, Any] = field(default_factory=dict)
    
    def __repr__(self) -> str:
        if self.is_reject:
            return f"HeuristicResult({self.name}: REJECT - {self.rejection_reason})"
        return f"HeuristicResult({self.name}: {self.points:+d})"


@dataclass
class HeuristicContext:
    """Context passed to heuristic evaluation."""
    
    token: PumpfunToken
    early_buys: Optional[EarlyBuysSummary] = None
    deployer_deploys_24h: int = 0
    deployer_is_blacklisted: bool = False
    deployer_is_whitelisted: bool = False
    
    # Additional context can be added here
    extra: Dict[str, Any] = field(default_factory=dict)


# ═══════════════════════════════════════════════════════════════════════════════
# BASE HEURISTIC CLASS
# ═══════════════════════════════════════════════════════════════════════════════

class BaseHeuristic(ABC):
    """
    Base class for all scoring heuristics.
    
    Each heuristic evaluates a specific aspect of a token and returns
    a score contribution (positive or negative) or a rejection.
    
    Subclasses must implement:
    - name: The heuristic identifier
    - category: The category (velocity, scout, deployer, sybil, quality)
    - evaluate(): The scoring logic
    """
    
    @property
    @abstractmethod
    def name(self) -> str:
        """Unique identifier for this heuristic."""
        pass
    
    @property
    @abstractmethod
    def category(self) -> str:
        """Category of this heuristic."""
        pass
    
    @property
    def description(self) -> str:
        """Human-readable description."""
        return ""
    
    @property
    def weight(self) -> float:
        """Weight multiplier for this heuristic's score."""
        return 1.0
    
    @property
    def enabled(self) -> bool:
        """Whether this heuristic is enabled."""
        return True
    
    def __init__(self, db_pool: Optional[DatabasePool] = None):
        """
        Initialize the heuristic.
        
        Args:
            db_pool: Optional database connection for heuristics that need DB access
        """
        self.db_pool = db_pool
    
    @abstractmethod
    async def evaluate(self, context: HeuristicContext) -> HeuristicResult:
        """
        Evaluate this heuristic for a token.
        
        Args:
            context: The evaluation context containing token data
            
        Returns:
            HeuristicResult with points or rejection
        """
        pass
    
    def _result(
        self,
        points: int = 0,
        is_reject: bool = False,
        rejection_reason: Optional[str] = None,
        **details
    ) -> HeuristicResult:
        """Helper to create a result."""
        # Apply weight
        weighted_points = int(points * self.weight)
        
        return HeuristicResult(
            name=self.name,
            points=weighted_points,
            is_reject=is_reject,
            rejection_reason=rejection_reason,
            details=details,
        )
