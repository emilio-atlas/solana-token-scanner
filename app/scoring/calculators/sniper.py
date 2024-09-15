"""
Sniper/insider detection scoring calculator.

Analyzes first buyers and snipers to detect insider activity.
"""

from decimal import Decimal

from app.models.token import SniperAnalysis, FirstBuyersSummary
from app.models.scores import ScoreBreakdown, ScoreLevel, HeuristicCategory
from app.scoring.heuristics import HeuristicManager


class SniperCalculator:
    """
    Calculate sniper/insider risk score.
    
    Factors:
    - Block 0 snipers (wallets that bought in first block)
    - Fresh wallets holding tokens
    - Bundled wallets (same funding source)
    - First buyer exit ratio
    """

    def __init__(self, heuristic_manager: HeuristicManager):
        self.heuristics = heuristic_manager

    async def calculate(
        self,
        snipers: SniperAnalysis | None,
        first_buyers_summary: FirstBuyersSummary | None,
    ) -> list[ScoreBreakdown]:
        """
        Calculate sniper-related scores.
        
        Args:
            snipers: Sniper analysis data
            first_buyers_summary: Summary of first buyer behavior
            
        Returns:
            List of score breakdowns
        """
        breakdowns = []
        
        # ═══════════════════════════════════════════════════════════════════════
        # BLOCK 0 SNIPER SCORE
        # ═══════════════════════════════════════════════════════════════════════
        if snipers:
            b0_pct = float(snipers.block_zero_percentage)
            
            # Lower block 0 sniper % = higher score (safer)
            if b0_pct == 0:
                score = Decimal("95")
                level = ScoreLevel.GREEN
                explanation = "No block 0 snipers detected"
            elif b0_pct < 3:
                score = Decimal("85")
                level = ScoreLevel.GREEN
                explanation = f"Minimal block 0 activity ({b0_pct:.1f}%)"
            elif b0_pct < 7:
                score = Decimal("70")
                level = ScoreLevel.YELLOW
                explanation = f"Some block 0 snipers ({b0_pct:.1f}%)"
            elif b0_pct < 15:
                score = Decimal("50")
                level = ScoreLevel.YELLOW
                explanation = f"Notable block 0 snipers ({b0_pct:.1f}%)"
            elif b0_pct < 25:
                score = Decimal("30")
                level = ScoreLevel.RED
                explanation = f"High block 0 sniper activity ({b0_pct:.1f}%)"
            else:
                score = Decimal("15")
                level = ScoreLevel.RED
                explanation = f"Extreme block 0 snipers ({b0_pct:.1f}%)"
            
            breakdowns.append(ScoreBreakdown(
                category=HeuristicCategory.SNIPER,
                name="block_zero_snipers",
                score=score,
                level=level,
                weight=Decimal("1.2"),  # Higher weight - important signal
                raw_value=b0_pct,
                explanation=explanation,
            ))
            
            # ═══════════════════════════════════════════════════════════════════
            # FRESH WALLET SCORE
            # ═══════════════════════════════════════════════════════════════════
            fw_pct = float(snipers.fresh_wallet_percentage)
            
            if fw_pct == 0:
                score = Decimal("90")
                level = ScoreLevel.GREEN
                explanation = "No fresh wallets holding"
            elif fw_pct < 10:
                score = Decimal("80")
                level = ScoreLevel.GREEN
                explanation = f"Low fresh wallet exposure ({fw_pct:.1f}%)"
            elif fw_pct < 20:
                score = Decimal("60")
                level = ScoreLevel.YELLOW
                explanation = f"Some fresh wallets ({fw_pct:.1f}%)"
            elif fw_pct < 35:
                score = Decimal("40")
                level = ScoreLevel.YELLOW
                explanation = f"Notable fresh wallets ({fw_pct:.1f}%)"
            else:
                score = Decimal("20")
                level = ScoreLevel.RED
                explanation = f"High fresh wallet concentration ({fw_pct:.1f}%)"
            
            breakdowns.append(ScoreBreakdown(
                category=HeuristicCategory.SNIPER,
                name="fresh_wallets",
                score=score,
                level=level,
                weight=Decimal("0.8"),
                raw_value=fw_pct,
                explanation=explanation,
            ))
        
        # ═══════════════════════════════════════════════════════════════════════
        # FIRST BUYER EXIT RATIO SCORE
        # ═══════════════════════════════════════════════════════════════════════
        if first_buyers_summary and first_buyers_summary.total_analyzed > 0:
            total = first_buyers_summary.total_analyzed
            exited = first_buyers_summary.fully_exited
            exit_ratio = (exited / total) * 100 if total > 0 else 0
            
            # High exit ratio can be good (insiders already out) or bad (dumped)
            # We score based on balance - some exit is normal
            if exit_ratio < 20:
                score = Decimal("85")  # Most holding = bullish
                level = ScoreLevel.GREEN
                explanation = f"First buyers holding strong ({100-exit_ratio:.0f}% still in)"
            elif exit_ratio < 40:
                score = Decimal("75")
                level = ScoreLevel.GREEN
                explanation = f"Most first buyers still holding ({100-exit_ratio:.0f}%)"
            elif exit_ratio < 60:
                score = Decimal("60")
                level = ScoreLevel.YELLOW
                explanation = f"Mixed first buyer sentiment ({exit_ratio:.0f}% exited)"
            elif exit_ratio < 80:
                score = Decimal("45")
                level = ScoreLevel.YELLOW
                explanation = f"Many first buyers exited ({exit_ratio:.0f}%)"
            else:
                score = Decimal("70")  # High exit = insiders out = safer now
                level = ScoreLevel.GREEN
                explanation = f"Most first buyers exited ({exit_ratio:.0f}%) - insiders out"
            
            breakdowns.append(ScoreBreakdown(
                category=HeuristicCategory.SNIPER,
                name="first_buyer_exits",
                score=score,
                level=level,
                weight=Decimal("0.7"),
                raw_value=exit_ratio,
                explanation=explanation,
            ))
        
        return breakdowns
