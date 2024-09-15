"""
Developer wallet scoring calculator.

Analyzes developer behavior and holdings to assess rug risk.
"""

from decimal import Decimal

from app.models.token import DevAnalysis
from app.models.scores import ScoreBreakdown, ScoreLevel, HeuristicCategory
from app.scoring.heuristics import HeuristicManager


class DevCalculator:
    """
    Calculate developer wallet risk score.
    
    Factors:
    - Current holdings (lower is safer)
    - Whether dev sold everything
    - Dev's SOL balance (can they still operate?)
    """

    def __init__(self, heuristic_manager: HeuristicManager):
        self.heuristics = heuristic_manager

    async def calculate(self, dev: DevAnalysis | None) -> list[ScoreBreakdown]:
        """
        Calculate dev-related scores.
        
        Args:
            dev: Developer analysis data
            
        Returns:
            List of score breakdowns
        """
        breakdowns = []
        
        if not dev:
            # No dev data - neutral score
            return breakdowns
        
        # Score based on dev's current holdings
        dev_pct = float(dev.token_percentage)
        
        # Lower dev holdings = higher score (safer)
        if dev_pct == 0 or dev.sold_all:
            score = Decimal("90")  # Dev sold all - very safe (but could be exit)
            level = ScoreLevel.GREEN
            explanation = "Dev holds 0% - sold all tokens"
        elif dev_pct < 1:
            score = Decimal("85")
            level = ScoreLevel.GREEN
            explanation = f"Dev holds only {dev_pct:.2f}%"
        elif dev_pct < 3:
            score = Decimal("75")
            level = ScoreLevel.GREEN
            explanation = f"Dev holds {dev_pct:.1f}%"
        elif dev_pct < 5:
            score = Decimal("60")
            level = ScoreLevel.YELLOW
            explanation = f"Dev holds {dev_pct:.1f}% - moderate"
        elif dev_pct < 10:
            score = Decimal("45")
            level = ScoreLevel.YELLOW
            explanation = f"Dev holds {dev_pct:.1f}% - watch"
        elif dev_pct < 20:
            score = Decimal("30")
            level = ScoreLevel.RED
            explanation = f"Dev holds {dev_pct:.1f}% - high risk"
        else:
            score = Decimal("15")
            level = ScoreLevel.RED
            explanation = f"Dev holds {dev_pct:.1f}% - very high risk"
        
        breakdowns.append(ScoreBreakdown(
            category=HeuristicCategory.DEV,
            name="dev_holdings",
            score=score,
            level=level,
            weight=Decimal("1.0"),
            raw_value=dev_pct,
            explanation=explanation,
        ))
        
        return breakdowns
