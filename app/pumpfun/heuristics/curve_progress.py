"""
Bonding Curve Progress Heuristic.

Scores tokens based on how far along they are on the Pump.fun bonding curve.

- Token at 1% progress = risky, too early
- Token at 30% progress = gaining traction
- Token at 60%+ progress = heating up, approaching graduation

Pump.fun tokens "graduate" when they hit 100% and migrate to Raydium.
"""

import logging
from typing import Optional

from app.pumpfun.heuristics.base import BaseHeuristic, HeuristicContext, HeuristicResult
from app.pumpfun.config import get_pumpfun_settings


logger = logging.getLogger(__name__)


class CurveProgressHeuristic(BaseHeuristic):
    """
    Evaluates the bonding curve progress of a token.
    
    Scoring:
    - Progress < 10%: -1 (too early/risky)
    - Progress >= 30%: +2 (gaining traction)
    - Progress >= 60%: +4 (heating up!)
    
    The idea is: tokens that have already proven some demand are
    more likely to continue. Very early tokens are often pump-and-dumps.
    """
    
    @property
    def name(self) -> str:
        return "curve_progress"
    
    @property
    def category(self) -> str:
        return "market"
    
    @property
    def description(self) -> str:
        return "Evaluates bonding curve progress (30%+ = traction)"
    
    async def evaluate(self, context: HeuristicContext) -> HeuristicResult:
        """Evaluate bonding curve progress for a token."""
        
        settings = get_pumpfun_settings()
        
        # Get curve progress from token data
        # This should be set during enrichment or from the curve account
        curve_progress = getattr(context.token, 'curve_progress', None)
        
        if curve_progress is None:
            # Try to get from enrichment data
            if context.token.is_enriched and hasattr(context.token, 'market_cap'):
                # Estimate progress from market cap
                # Pump.fun graduation happens around $69k market cap
                # This is a rough estimate
                mcap = float(context.token.market_cap or 0)
                graduation_mcap = 69000  # Approximate graduation threshold
                curve_progress = min(100.0, (mcap / graduation_mcap) * 100)
            else:
                return self._result(
                    points=0,
                    curve_progress=None,
                    reason="Curve progress not available"
                )
        
        curve_progress = float(curve_progress)
        
        # Evaluate based on progress
        if curve_progress >= settings.curve_progress_tier2_pct:
            return self._result(
                points=settings.curve_progress_tier2_points,
                curve_progress=round(curve_progress, 1),
                status="heating_up",
                reason=f"Curve at {curve_progress:.1f}% - heating up! (+{settings.curve_progress_tier2_points})"
            )
        elif curve_progress >= settings.curve_progress_tier1_pct:
            return self._result(
                points=settings.curve_progress_tier1_points,
                curve_progress=round(curve_progress, 1),
                status="gaining_traction",
                reason=f"Curve at {curve_progress:.1f}% - gaining traction (+{settings.curve_progress_tier1_points})"
            )
        elif curve_progress < 10.0:
            return self._result(
                points=settings.curve_progress_low_penalty,
                curve_progress=round(curve_progress, 1),
                status="too_early",
                reason=f"Curve at {curve_progress:.1f}% - too early/risky ({settings.curve_progress_low_penalty})"
            )
        else:
            return self._result(
                points=0,
                curve_progress=round(curve_progress, 1),
                status="neutral",
                reason=f"Curve at {curve_progress:.1f}% - neutral"
            )
