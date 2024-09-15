"""
Whale/Smart money score calculator.

Analyzes presence of profitable wallets and whale behavior.
"""

from decimal import Decimal

from app.models.token import TokenHolder
from app.models.scores import ScoreBreakdown, ScoreLevel, HeuristicCategory
from app.scoring.heuristics import HeuristicManager


class WhaleCalculator:
    """
    Calculates whale-related scores.
    
    Factors:
    - Smart money presence
    - Whale concentration
    - Known wallet labels
    """

    def __init__(self, heuristics: HeuristicManager):
        self.heuristics = heuristics

    async def calculate(
        self,
        holders: list[TokenHolder],
    ) -> list[ScoreBreakdown]:
        """
        Calculate whale-related scores.
        
        Args:
            holders: List of top holders
            
        Returns:
            List of score breakdowns
        """
        breakdowns = []
        
        # Analyze labeled wallets (smart money indicators)
        labeled_count = sum(1 for h in holders if h.label)
        breakdown = self._score_smart_money(labeled_count)
        breakdowns.append(breakdown)
        
        # Analyze top whale concentration
        if holders:
            top_whale_pct = holders[0].percentage if holders[0].percentage else Decimal("0")
            breakdown = self._score_top_whale(top_whale_pct)
            breakdowns.append(breakdown)
        
        return breakdowns

    def _score_smart_money(self, labeled_count: int) -> ScoreBreakdown:
        """Score based on presence of labeled/smart money wallets."""
        heuristic = self.heuristics.get(HeuristicCategory.WHALE, "smart_money_holders")
        
        thresholds = heuristic.thresholds if heuristic else {
            "green": 3,
            "yellow": 1,
            "red": 0,
        }
        weight = heuristic.weight if heuristic else Decimal("1.2")
        
        if labeled_count >= thresholds["green"]:
            score = Decimal("85")
            level = ScoreLevel.GREEN
            explanation = f"Found {labeled_count} known/labeled wallets"
        elif labeled_count >= thresholds["yellow"]:
            score = Decimal("55")
            level = ScoreLevel.YELLOW
            explanation = f"Found {labeled_count} known wallet(s)"
        else:
            score = Decimal("40")
            level = ScoreLevel.YELLOW
            explanation = "No known wallets detected"
        
        return ScoreBreakdown(
            category=HeuristicCategory.WHALE,
            name="smart_money_presence",
            score=score,
            level=level,
            weight=weight,
            raw_value=labeled_count,
            explanation=explanation,
        )

    def _score_top_whale(self, percentage: Decimal) -> ScoreBreakdown:
        """Score based on top whale holdings."""
        heuristic = self.heuristics.get(HeuristicCategory.WHALE, "top_whale_pct")
        
        thresholds = heuristic.thresholds if heuristic else {
            "green": 5,
            "yellow": 15,
            "red": 25,
        }
        weight = heuristic.weight if heuristic else Decimal("1.0")
        
        if percentage <= thresholds["green"]:
            score = Decimal("85")
            level = ScoreLevel.GREEN
            explanation = f"Top holder owns only {percentage:.1f}%"
        elif percentage <= thresholds["yellow"]:
            score = Decimal("55")
            level = ScoreLevel.YELLOW
            explanation = f"Top holder owns {percentage:.1f}%"
        else:
            score = Decimal("25")
            level = ScoreLevel.RED
            explanation = f"Top holder owns {percentage:.1f}% - whale risk"
        
        return ScoreBreakdown(
            category=HeuristicCategory.WHALE,
            name="top_whale_concentration",
            score=score,
            level=level,
            weight=weight,
            raw_value=float(percentage),
            explanation=explanation,
        )
