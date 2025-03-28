"""
Bundle Detector Heuristic.

Detects bundled/coordinated buys where multiple wallets buy identical amounts
in the same block - a clear sign of automated bundle bots.

Real organic interest has variance. Uniformity = Bots.
"""

import logging
from collections import Counter
from typing import List, Optional
from decimal import Decimal

from app.pumpfun.heuristics.base import BaseHeuristic, HeuristicContext, HeuristicResult
from app.pumpfun.config import get_pumpfun_settings


logger = logging.getLogger(__name__)


class BundleDetectorHeuristic(BaseHeuristic):
    """
    Detects bundle bot activity by looking for identical buy amounts.
    
    Bundle bots typically:
    - Buy in Block 0 or Block 1
    - Use multiple wallets
    - Buy IDENTICAL amounts (e.g., all 0.1 SOL or all 0.05 SOL)
    
    Real organic buyers have variance:
    - User A buys 0.12 SOL
    - User B buys 0.5 SOL  
    - User C buys 0.04 SOL
    
    If >50% of first 20 buys are identical amounts -> BUNDLED
    """
    
    @property
    def name(self) -> str:
        return "bundle_detector"
    
    @property
    def category(self) -> str:
        return "sybil"
    
    @property
    def description(self) -> str:
        return "Detects bundled buys (identical amounts = bots)"
    
    async def evaluate(self, context: HeuristicContext) -> HeuristicResult:
        """Evaluate bundle patterns for a token."""
        
        settings = get_pumpfun_settings()
        
        if not context.early_buys:
            return self._result(
                points=0,
                bundle_detected=False,
                reason="No early buy data available"
            )
        
        # Need raw buy amounts for this check
        # If we only have summary, we can't detect bundles accurately
        if not hasattr(context.early_buys, 'buy_amounts') or not context.early_buys.buy_amounts:
            # Fall back to checking avg variance if available
            return self._check_with_summary(context, settings)
        
        buy_amounts = context.early_buys.buy_amounts[:settings.bundle_check_count]
        
        if len(buy_amounts) < 5:
            return self._result(
                points=0,
                bundle_detected=False,
                reason="Not enough buys to analyze"
            )
        
        # Round amounts to detect near-identical values (e.g., 0.0999 and 0.1001)
        rounded_amounts = [round(float(amt), 3) for amt in buy_amounts]
        
        # Count occurrences of each amount
        amount_counts = Counter(rounded_amounts)
        most_common_amount, most_common_count = amount_counts.most_common(1)[0]
        
        # Calculate uniformity ratio
        uniformity_ratio = most_common_count / len(rounded_amounts)
        
        # Check for bundle pattern
        bundle_detected = uniformity_ratio >= settings.bundle_uniformity_threshold
        
        if bundle_detected:
            return self._result(
                points=settings.bundle_detected_penalty,
                bundle_detected=True,
                uniformity_ratio=round(uniformity_ratio, 2),
                most_common_amount=most_common_amount,
                most_common_count=most_common_count,
                total_checked=len(rounded_amounts),
                reason=f"Bundle detected: {most_common_count}/{len(rounded_amounts)} buys at {most_common_amount} SOL ({uniformity_ratio:.0%} uniform)"
            )
        
        return self._result(
            points=0,
            bundle_detected=False,
            uniformity_ratio=round(uniformity_ratio, 2),
            reason=f"Buy amounts appear organic ({uniformity_ratio:.0%} uniformity)"
        )
    
    def _check_with_summary(self, context: HeuristicContext, settings) -> HeuristicResult:
        """
        Fallback check using summary stats when raw amounts aren't available.
        
        Less accurate but can still detect obvious bundles via:
        - Very low variance in avg_sol_per_buy
        - Suspiciously round total amounts
        """
        
        # If total_sol / unique_buyers is a very round number, suspicious
        if context.early_buys.unique_buyers >= 10:
            avg = float(context.early_buys.avg_sol_per_buy)
            
            # Check if avg is suspiciously round (e.g., exactly 0.1, 0.05, 0.5)
            common_bundle_amounts = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0]
            
            for bundle_amt in common_bundle_amounts:
                # If avg is within 5% of a common bundle amount
                if abs(avg - bundle_amt) / bundle_amt < 0.05:
                    return self._result(
                        points=settings.bundle_detected_penalty // 2,  # Half penalty for inference
                        bundle_detected=True,
                        inferred=True,
                        avg_buy_amount=round(avg, 4),
                        suspected_bundle_amount=bundle_amt,
                        reason=f"Possible bundle: avg buy {avg:.4f} SOL matches common bundle amount {bundle_amt}"
                    )
        
        return self._result(
            points=0,
            bundle_detected=False,
            inferred=True,
            reason="Cannot determine bundle status (no raw amounts)"
        )
