"""
Holder distribution score calculator.

Analyzes token holder concentration and distribution.
"""

from decimal import Decimal

from app.models.token import TokenSecurity, TokenHolder
from app.models.scores import ScoreBreakdown, ScoreLevel, HeuristicCategory
from app.scoring.heuristics import HeuristicManager


class HolderCalculator:
    """
    Calculates holder-related scores.
    
    Factors:
    - Top holder concentration
    - Holder count
    - Distribution fairness
    """

    def __init__(self, heuristics: HeuristicManager):
        self.heuristics = heuristics

    async def calculate(
        self,
        security: TokenSecurity,
        holders: list[TokenHolder],
    ) -> list[ScoreBreakdown]:
        """
        Calculate holder-related scores.
        
        Args:
            security: Token security data
            holders: List of top holders
            
        Returns:
            List of score breakdowns
        """
        breakdowns = []
        
        # Top holder concentration
        if security.top_10_holder_percentage is not None:
            breakdown = self._score_concentration(security.top_10_holder_percentage)
            breakdowns.append(breakdown)
        
        # Holder count (inferred from list)
        if holders:
            breakdown = self._score_holder_count(len(holders))
            breakdowns.append(breakdown)
        
        return breakdowns

    def _score_concentration(self, percentage: Decimal) -> ScoreBreakdown:
        """Score based on top holder concentration."""
        heuristic = self.heuristics.get(HeuristicCategory.HOLDER, "top_holder_pct")
        
        # Default thresholds if heuristic not in DB
        thresholds = heuristic.thresholds if heuristic else {
            "green": 15,
            "yellow": 30,
            "red": 50,
        }
        weight = heuristic.weight if heuristic else Decimal("1.0")
        
        # Calculate score and level
        if percentage <= thresholds["green"]:
            score = Decimal("85")
            level = ScoreLevel.GREEN
            explanation = f"Low concentration: {percentage:.1f}% held by top 10"
        elif percentage <= thresholds["yellow"]:
            score = Decimal("55")
            level = ScoreLevel.YELLOW
            explanation = f"Moderate concentration: {percentage:.1f}% held by top 10"
        else:
            score = Decimal("25")
            level = ScoreLevel.RED
            explanation = f"High concentration: {percentage:.1f}% held by top 10"
        
        return ScoreBreakdown(
            category=HeuristicCategory.HOLDER,
            name="top_holder_concentration",
            score=score,
            level=level,
            weight=weight,
            raw_value=float(percentage),
            explanation=explanation,
        )

    def _score_holder_count(self, count: int) -> ScoreBreakdown:
        """Score based on number of holders."""
        heuristic = self.heuristics.get(HeuristicCategory.HOLDER, "holder_count")
        
        thresholds = heuristic.thresholds if heuristic else {
            "green": 1000,
            "yellow": 100,
            "red": 50,
        }
        weight = heuristic.weight if heuristic else Decimal("0.8")
        
        # Note: We only have top N holders, not total count
        # This is a placeholder - real implementation would use total holder count
        if count >= 10:
            score = Decimal("70")
            level = ScoreLevel.GREEN
            explanation = f"Has at least {count} holders"
        else:
            score = Decimal("40")
            level = ScoreLevel.YELLOW
            explanation = f"Only {count} top holders found"
        
        return ScoreBreakdown(
            category=HeuristicCategory.HOLDER,
            name="holder_count",
            score=score,
            level=level,
            weight=weight,
            raw_value=count,
            explanation=explanation,
        )
