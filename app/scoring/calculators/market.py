"""
Market data score calculator.

Analyzes liquidity, volume, and trading activity.
"""

from decimal import Decimal

from app.models.token import TokenMarket
from app.models.scores import ScoreBreakdown, ScoreLevel, HeuristicCategory
from app.scoring.heuristics import HeuristicManager


class MarketCalculator:
    """
    Calculates market-related scores.
    
    Factors:
    - Liquidity depth
    - Trading volume
    - Buy/sell ratio
    - Unique traders
    """

    def __init__(self, heuristics: HeuristicManager):
        self.heuristics = heuristics

    async def calculate(
        self,
        market: TokenMarket,
    ) -> list[ScoreBreakdown]:
        """
        Calculate market-related scores.
        
        Args:
            market: Market data
            
        Returns:
            List of score breakdowns
        """
        breakdowns = []
        
        # Liquidity score
        if market.liquidity_usd is not None:
            breakdown = self._score_liquidity(market.liquidity_usd)
            breakdowns.append(breakdown)
        
        # Volume score
        if market.volume_24h is not None:
            breakdown = self._score_volume(market.volume_24h)
            breakdowns.append(breakdown)
        
        # Buy/sell ratio
        if market.buy_24h is not None and market.sell_24h is not None:
            breakdown = self._score_buy_sell_ratio(market.buy_24h, market.sell_24h)
            breakdowns.append(breakdown)
        
        # Unique wallets
        if market.unique_wallets_24h is not None:
            breakdown = self._score_unique_wallets(market.unique_wallets_24h)
            breakdowns.append(breakdown)
        
        return breakdowns

    def _score_liquidity(self, liquidity: Decimal) -> ScoreBreakdown:
        """Score based on liquidity depth."""
        heuristic = self.heuristics.get(HeuristicCategory.MARKET, "liquidity_usd")
        
        thresholds = heuristic.thresholds if heuristic else {
            "green": 100000,
            "yellow": 10000,
            "red": 1000,
        }
        weight = heuristic.weight if heuristic else Decimal("1.0")
        
        if liquidity >= thresholds["green"]:
            score = Decimal("90")
            level = ScoreLevel.GREEN
            explanation = f"Strong liquidity: ${liquidity:,.0f}"
        elif liquidity >= thresholds["yellow"]:
            score = Decimal("60")
            level = ScoreLevel.YELLOW
            explanation = f"Moderate liquidity: ${liquidity:,.0f}"
        elif liquidity >= thresholds["red"]:
            score = Decimal("35")
            level = ScoreLevel.YELLOW
            explanation = f"Low liquidity: ${liquidity:,.0f}"
        else:
            score = Decimal("15")
            level = ScoreLevel.RED
            explanation = f"Very low liquidity: ${liquidity:,.0f}"
        
        return ScoreBreakdown(
            category=HeuristicCategory.MARKET,
            name="liquidity",
            score=score,
            level=level,
            weight=weight,
            raw_value=float(liquidity),
            explanation=explanation,
        )

    def _score_volume(self, volume: Decimal) -> ScoreBreakdown:
        """Score based on 24h trading volume."""
        heuristic = self.heuristics.get(HeuristicCategory.MARKET, "volume_24h")
        
        thresholds = heuristic.thresholds if heuristic else {
            "green": 50000,
            "yellow": 10000,
            "red": 1000,
        }
        weight = heuristic.weight if heuristic else Decimal("0.8")
        
        if volume >= thresholds["green"]:
            score = Decimal("85")
            level = ScoreLevel.GREEN
            explanation = f"High volume: ${volume:,.0f} 24h"
        elif volume >= thresholds["yellow"]:
            score = Decimal("60")
            level = ScoreLevel.YELLOW
            explanation = f"Moderate volume: ${volume:,.0f} 24h"
        elif volume >= thresholds["red"]:
            score = Decimal("40")
            level = ScoreLevel.YELLOW
            explanation = f"Low volume: ${volume:,.0f} 24h"
        else:
            score = Decimal("20")
            level = ScoreLevel.RED
            explanation = f"Very low volume: ${volume:,.0f} 24h"
        
        return ScoreBreakdown(
            category=HeuristicCategory.MARKET,
            name="volume_24h",
            score=score,
            level=level,
            weight=weight,
            raw_value=float(volume),
            explanation=explanation,
        )

    def _score_buy_sell_ratio(self, buys: int, sells: int) -> ScoreBreakdown:
        """Score based on buy/sell ratio."""
        heuristic = self.heuristics.get(HeuristicCategory.MARKET, "buy_sell_ratio")
        weight = heuristic.weight if heuristic else Decimal("0.6")
        
        total = buys + sells
        if total == 0:
            ratio = 0.5
        else:
            ratio = buys / total
        
        if ratio >= 0.55:
            score = Decimal("80")
            level = ScoreLevel.GREEN
            explanation = f"More buys than sells: {ratio:.0%} buys"
        elif ratio >= 0.45:
            score = Decimal("60")
            level = ScoreLevel.YELLOW
            explanation = f"Balanced trading: {ratio:.0%} buys"
        else:
            score = Decimal("35")
            level = ScoreLevel.YELLOW
            explanation = f"More sells than buys: {ratio:.0%} buys"
        
        return ScoreBreakdown(
            category=HeuristicCategory.MARKET,
            name="buy_sell_ratio",
            score=score,
            level=level,
            weight=weight,
            raw_value=ratio,
            explanation=explanation,
        )

    def _score_unique_wallets(self, count: int) -> ScoreBreakdown:
        """Score based on unique trading wallets."""
        heuristic = self.heuristics.get(HeuristicCategory.MARKET, "unique_wallets_24h")
        
        thresholds = heuristic.thresholds if heuristic else {
            "green": 100,
            "yellow": 30,
            "red": 10,
        }
        weight = heuristic.weight if heuristic else Decimal("0.7")
        
        if count >= thresholds["green"]:
            score = Decimal("85")
            level = ScoreLevel.GREEN
            explanation = f"Many unique traders: {count} wallets"
        elif count >= thresholds["yellow"]:
            score = Decimal("55")
            level = ScoreLevel.YELLOW
            explanation = f"Moderate traders: {count} wallets"
        elif count >= thresholds["red"]:
            score = Decimal("35")
            level = ScoreLevel.YELLOW
            explanation = f"Few traders: {count} wallets"
        else:
            score = Decimal("20")
            level = ScoreLevel.RED
            explanation = f"Very few traders: {count} wallets"
        
        return ScoreBreakdown(
            category=HeuristicCategory.MARKET,
            name="unique_wallets",
            score=score,
            level=level,
            weight=weight,
            raw_value=count,
            explanation=explanation,
        )
