"""
Scout Overlap Heuristic.

Scores tokens based on how many known scout wallets bought early.
Scout wallets are auto-discovered based on early buy frequency.

Thresholds configurable via env vars (PUMPFUN_SCOUT_TIER1_COUNT, etc.)
"""

from app.pumpfun.heuristics.base import BaseHeuristic, HeuristicContext, HeuristicResult
from app.pumpfun.config import get_pumpfun_settings


class ScoutOverlapHeuristic(BaseHeuristic):
    """
    Evaluates the overlap between early buyers and known scout wallets.
    
    Scoring (default, all configurable):
    - Scout overlap >= 2: +4 points
    - Scout overlap >= 4: +6 points (replaces +4)
    
    Scout wallets are wallets that have been flagged as consistently
    buying tokens early (based on early_buys_24h >= 8 or early_buys_7d >= 30).
    """
    
    @property
    def name(self) -> str:
        return "scout_overlap"
    
    @property
    def category(self) -> str:
        return "scout"
    
    @property
    def description(self) -> str:
        return "Evaluates overlap with known scout wallets"
    
    @property
    def weight(self) -> float:
        return 1.2  # Slightly higher weight - scout overlap is a strong signal
    
    async def evaluate(self, context: HeuristicContext) -> HeuristicResult:
        """Evaluate scout overlap for a token."""
        
        settings = get_pumpfun_settings()
        
        if not context.early_buys:
            return self._result(
                points=0,
                scout_count=0,
                reason="No early buy data available"
            )
        
        scout_count = context.early_buys.scout_count
        scout_wallets = context.early_buys.scout_wallets
        
        total_points = 0
        reason = ""
        
        if scout_count >= settings.scout_tier2_count:
            total_points = settings.scout_tier2_points
            reason = f"scout_overlap >= {settings.scout_tier2_count}: +{settings.scout_tier2_points}"
        elif scout_count >= settings.scout_tier1_count:
            total_points = settings.scout_tier1_points
            reason = f"scout_overlap >= {settings.scout_tier1_count}: +{settings.scout_tier1_points}"
        else:
            reason = f"scout_overlap = {scout_count}: no bonus"
        
        return self._result(
            points=total_points,
            scout_count=scout_count,
            scout_wallets=scout_wallets[:5],  # Limit to first 5 for brevity
            reason=reason,
        )
