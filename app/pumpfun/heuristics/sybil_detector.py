"""
Sybil Detector Heuristic.

Detects potential sybil/wash trading patterns in early buyers.

Thresholds configurable via env vars (PUMPFUN_SYBIL_PENALTY, etc.)
"""

import logging
from collections import Counter
from typing import List, Dict, Any

from app.pumpfun.heuristics.base import BaseHeuristic, HeuristicContext, HeuristicResult
from app.pumpfun.config import get_pumpfun_settings


logger = logging.getLogger(__name__)


class SybilDetectorHeuristic(BaseHeuristic):
    """
    Detects sybil attacks and wash trading patterns.
    
    Scoring (default, all configurable):
    - Sybil pattern detected: -3 points
    
    Detection methods:
    1. New wallet concentration: Most buyers are brand new wallets
    2. Similar behavior: Buyers exhibit similar timing patterns
    3. Small amounts: Many small, identical buy amounts
    
    This is a simplified heuristic - more sophisticated detection
    can be added later (funding source analysis, wallet clustering, etc.)
    """
    
    @property
    def name(self) -> str:
        return "sybil_detector"
    
    @property
    def category(self) -> str:
        return "sybil"
    
    @property
    def description(self) -> str:
        return "Detects sybil/wash trading patterns"
    
    async def evaluate(self, context: HeuristicContext) -> HeuristicResult:
        """Evaluate sybil patterns for a token."""
        
        settings = get_pumpfun_settings()
        
        if not context.early_buys:
            return self._result(
                points=0,
                sybil_detected=False,
                reason="No early buy data available"
            )
        
        # Check for sybil patterns
        patterns_detected = []
        
        # Pattern 1: Very low average SOL (suggests split buying)
        avg_sol = float(context.early_buys.avg_sol_per_buy)
        if context.early_buys.unique_buyers >= 10 and avg_sol < settings.sybil_min_avg_sol:
            patterns_detected.append(f"very_low_avg_sol: {avg_sol:.4f}")
        
        # Pattern 2: Suspiciously high buy ratio
        # (e.g., each wallet bought multiple times suggests automation)
        if context.early_buys.unique_buyers >= 15:
            buy_ratio = context.early_buys.total_buys / max(context.early_buys.unique_buyers, 1)
            if buy_ratio > settings.sybil_buy_ratio_threshold:
                patterns_detected.append(f"high_buy_ratio: {buy_ratio:.2f}")
        
        # Pattern 3: No scouts among many buyers (suggests new/coordinated wallets)
        if (context.early_buys.unique_buyers >= 20 and 
            context.early_buys.scout_count == 0):
            patterns_detected.append("no_scouts_despite_many_buyers")
        
        # Determine if sybil is detected (need at least 2 patterns)
        sybil_detected = len(patterns_detected) >= 2
        
        if sybil_detected:
            return self._result(
                points=settings.sybil_penalty,
                sybil_detected=True,
                patterns=patterns_detected,
                reason=f"Sybil patterns detected: {', '.join(patterns_detected)}"
            )
        
        return self._result(
            points=0,
            sybil_detected=False,
            patterns=patterns_detected if patterns_detected else ["none"],
            reason="No significant sybil patterns"
        )
