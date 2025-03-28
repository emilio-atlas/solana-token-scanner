"""
Holder Concentration Heuristic.

Scores tokens based on how concentrated the top holders are.
High concentration in top 10 wallets = cabal/insider risk.

- Top 10 hold < 20%: Healthy distribution
- Top 10 hold > 30%: Cabal warning
- Top 10 hold > 50%: Rug likely

Note: Excludes the bonding curve address from this calculation.
"""

import logging
from typing import Optional, List

from app.pumpfun.heuristics.base import BaseHeuristic, HeuristicContext, HeuristicResult
from app.pumpfun.config import get_pumpfun_settings


logger = logging.getLogger(__name__)


class HolderConcentrationHeuristic(BaseHeuristic):
    """
    Evaluates the concentration of token holdings.
    
    If a small group holds a large % of supply, they can:
    - Dump at any time (rug pull)
    - Coordinate price manipulation
    - Prevent organic price discovery
    
    Scoring:
    - Top 10 > 50%: -6 (rug likely)
    - Top 10 > 30%: -3 (cabal warning)
    - Top 10 < 20%: +1 (healthy distribution)
    """
    
    @property
    def name(self) -> str:
        return "holder_concentration"
    
    @property
    def category(self) -> str:
        return "holders"
    
    @property
    def description(self) -> str:
        return "Evaluates top holder concentration (>30% = cabal risk)"
    
    async def evaluate(self, context: HeuristicContext) -> HeuristicResult:
        """Evaluate holder concentration for a token."""
        
        settings = get_pumpfun_settings()
        
        # Get top holder percentage from enriched data
        # This should be calculated during Birdeye enrichment
        top_holders_pct = getattr(context.token, 'top_holders_pct', None)
        
        # Alternative: check if we have holder data
        if top_holders_pct is None and hasattr(context.token, 'top_holders'):
            top_holders = context.token.top_holders
            if top_holders and len(top_holders) >= settings.top_holders_count:
                # Sum the top N holder percentages
                top_n = top_holders[:settings.top_holders_count]
                top_holders_pct = sum(h.get('percentage', 0) for h in top_n)
        
        if top_holders_pct is None:
            return self._result(
                points=0,
                top_holders_pct=None,
                reason="Top holder data not available"
            )
        
        top_holders_pct = float(top_holders_pct)
        
        # Evaluate concentration level
        if top_holders_pct >= settings.top_holders_danger_pct:
            return self._result(
                points=settings.top_holders_danger_penalty,
                top_holders_pct=round(top_holders_pct, 1),
                risk_level="danger",
                reason=f"Top {settings.top_holders_count} hold {top_holders_pct:.1f}% - RUG RISK ({settings.top_holders_danger_penalty})"
            )
        elif top_holders_pct >= settings.top_holders_warning_pct:
            return self._result(
                points=settings.top_holders_warning_penalty,
                top_holders_pct=round(top_holders_pct, 1),
                risk_level="warning",
                reason=f"Top {settings.top_holders_count} hold {top_holders_pct:.1f}% - cabal warning ({settings.top_holders_warning_penalty})"
            )
        elif top_holders_pct < 20.0:
            return self._result(
                points=1,  # Small bonus for healthy distribution
                top_holders_pct=round(top_holders_pct, 1),
                risk_level="healthy",
                reason=f"Top {settings.top_holders_count} hold {top_holders_pct:.1f}% - healthy distribution (+1)"
            )
        else:
            return self._result(
                points=0,
                top_holders_pct=round(top_holders_pct, 1),
                risk_level="neutral",
                reason=f"Top {settings.top_holders_count} hold {top_holders_pct:.1f}% - neutral"
            )
