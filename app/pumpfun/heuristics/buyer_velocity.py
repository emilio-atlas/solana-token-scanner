"""
Buyer Velocity Heuristic.

Scores tokens based on:
1. Unique buyer count (raised threshold to filter bundle bots)
2. BURST velocity (buys in first 30 seconds) - this is what matters
3. Legacy per-minute velocity (less important now)

On Pump.fun, a "moon" candidate hits the bonding curve in 2-5 minutes.
Per-minute averages are too slow - we need BURST detection.

All thresholds configurable via env vars.
"""

from app.pumpfun.heuristics.base import BaseHeuristic, HeuristicContext, HeuristicResult
from app.pumpfun.config import get_pumpfun_settings


class BuyerVelocityHeuristic(BaseHeuristic):
    """
    Evaluates the velocity and volume of early buyers.
    
    Scoring (default, all configurable):
    - Unique buyers >= 40: +2 points (raised from 15 to filter bundles)
    - Unique buyers >= 60: +4 points
    - BURST (first 30s) >= 15 buys: +3 points
    - BURST (first 30s) >= 30 buys: +5 points
    - Legacy velocity >= 20/min: +1 point (less important)
    - Legacy velocity >= 40/min: +2 points
    
    BURST is the most important signal for Pump.fun!
    """
    
    @property
    def name(self) -> str:
        return "buyer_velocity"
    
    @property
    def category(self) -> str:
        return "velocity"
    
    @property
    def description(self) -> str:
        return "Evaluates burst velocity and unique buyer count"
    
    async def evaluate(self, context: HeuristicContext) -> HeuristicResult:
        """Evaluate buyer velocity for a token."""
        
        settings = get_pumpfun_settings()
        
        if not context.early_buys:
            return self._result(
                points=0,
                unique_buyers=0,
                burst_count=0,
                buys_per_minute=0.0,
                reason="No early buy data available"
            )
        
        unique_buyers = context.early_buys.unique_buyers
        buys_per_minute = context.early_buys.buys_per_minute
        
        # Get burst count (buys in first N seconds)
        # This should be tracked by the buyer_tracker
        burst_count = getattr(context.early_buys, 'burst_count', 0)
        if burst_count == 0:
            # Estimate from total buys if burst not tracked
            # Assume first 30s captures ~half the early buys
            burst_count = context.early_buys.total_buys // 2
        
        total_points = 0
        reasons = []
        
        # 1. Evaluate BURST velocity (most important for pump.fun)
        if burst_count >= settings.burst_tier2_count:
            total_points += settings.burst_tier2_points
            reasons.append(f"BURST {burst_count} in {settings.burst_window_seconds}s: +{settings.burst_tier2_points}")
        elif burst_count >= settings.burst_tier1_count:
            total_points += settings.burst_tier1_points
            reasons.append(f"BURST {burst_count} in {settings.burst_window_seconds}s: +{settings.burst_tier1_points}")
        
        # 2. Evaluate unique buyers (raised thresholds to filter bundles)
        if unique_buyers >= settings.buyer_tier2_count:
            total_points += settings.buyer_tier2_points
            reasons.append(f"unique_buyers >= {settings.buyer_tier2_count}: +{settings.buyer_tier2_points}")
        elif unique_buyers >= settings.buyer_tier1_count:
            total_points += settings.buyer_tier1_points
            reasons.append(f"unique_buyers >= {settings.buyer_tier1_count}: +{settings.buyer_tier1_points}")
        
        # 3. Evaluate legacy per-minute velocity (less weight now)
        if buys_per_minute >= settings.velocity_tier2_per_min:
            total_points += settings.velocity_tier2_points
            reasons.append(f"velocity >= {settings.velocity_tier2_per_min}/min: +{settings.velocity_tier2_points}")
        elif buys_per_minute >= settings.velocity_tier1_per_min:
            total_points += settings.velocity_tier1_points
            reasons.append(f"velocity >= {settings.velocity_tier1_per_min}/min: +{settings.velocity_tier1_points}")
        
        return self._result(
            points=total_points,
            unique_buyers=unique_buyers,
            burst_count=burst_count,
            burst_window_seconds=settings.burst_window_seconds,
            buys_per_minute=round(buys_per_minute, 2),
            total_buys=context.early_buys.total_buys,
            reasons=reasons,
        )
