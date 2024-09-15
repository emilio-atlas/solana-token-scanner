"""
Scoring engine - combines all calculators into final score.

This is the core of the scanner's intelligence.
Enhanced for Ultimate PumpFun Scanner with dev and sniper risk.
"""

import logging
from decimal import Decimal
from typing import Any

from app.models.token import (
    TokenOverview, 
    TokenMarket, 
    TokenSecurity, 
    TokenHolder, 
    TokenSocial,
    DevAnalysis,
    SniperAnalysis,
    FirstBuyersSummary,
)
from app.models.scores import ScoreResult, ScoreBreakdown, ScoreLevel, HeuristicCategory
from app.scoring.heuristics import HeuristicManager
from app.scoring.calculators.holder import HolderCalculator
from app.scoring.calculators.whale import WhaleCalculator
from app.scoring.calculators.market import MarketCalculator
from app.scoring.calculators.social import SocialCalculator
from app.scoring.calculators.dev import DevCalculator
from app.scoring.calculators.sniper import SniperCalculator


logger = logging.getLogger(__name__)


class ScoringEngine:
    """
    Main scoring engine that combines all calculators.
    
    The engine:
    1. Loads heuristics from database
    2. Runs each calculator with relevant data
    3. Combines weighted scores into final result
    
    Enhanced for PumpFun with:
    - Dev wallet risk scoring
    - Sniper/insider risk scoring
    """

    def __init__(self, heuristic_manager: HeuristicManager):
        """
        Initialize scoring engine.
        
        Args:
            heuristic_manager: Manager for database-backed heuristics
        """
        self.heuristics = heuristic_manager
        
        # Initialize calculators
        self.holder_calc = HolderCalculator(heuristic_manager)
        self.whale_calc = WhaleCalculator(heuristic_manager)
        self.market_calc = MarketCalculator(heuristic_manager)
        self.social_calc = SocialCalculator(heuristic_manager)
        self.dev_calc = DevCalculator(heuristic_manager)
        self.sniper_calc = SniperCalculator(heuristic_manager)

    async def calculate(
        self,
        overview: TokenOverview,
        market: TokenMarket,
        security: TokenSecurity,
        holders: list[TokenHolder],
        social: TokenSocial | None = None,
        dev: DevAnalysis | None = None,
        snipers: SniperAnalysis | None = None,
        first_buyers_summary: FirstBuyersSummary | None = None,
    ) -> ScoreResult:
        """
        Calculate complete score for a token.
        
        Args:
            overview: Basic token info
            market: Market data
            security: Security analysis
            holders: Top holders
            social: Social presence (optional)
            dev: Developer wallet analysis (optional)
            snipers: Sniper analysis (optional)
            first_buyers_summary: First buyers summary (optional)
            
        Returns:
            ScoreResult with overall score and breakdown
        """
        breakdowns: list[ScoreBreakdown] = []
        category_scores: dict[HeuristicCategory, list[Decimal]] = {
            cat: [] for cat in HeuristicCategory
        }
        
        # Calculate holder scores
        holder_breakdowns = await self.holder_calc.calculate(security, holders)
        breakdowns.extend(holder_breakdowns)
        for b in holder_breakdowns:
            category_scores[b.category].append(b.score * b.weight)
        
        # Calculate whale scores
        whale_breakdowns = await self.whale_calc.calculate(holders)
        breakdowns.extend(whale_breakdowns)
        for b in whale_breakdowns:
            category_scores[b.category].append(b.score * b.weight)
        
        # Calculate market scores
        market_breakdowns = await self.market_calc.calculate(market)
        breakdowns.extend(market_breakdowns)
        for b in market_breakdowns:
            category_scores[b.category].append(b.score * b.weight)
        
        # Calculate social scores
        if social:
            social_breakdowns = await self.social_calc.calculate(social)
            breakdowns.extend(social_breakdowns)
            for b in social_breakdowns:
                category_scores[b.category].append(b.score * b.weight)
        
        # Calculate dev scores (PumpFun extension)
        if dev:
            dev_breakdowns = await self.dev_calc.calculate(dev)
            breakdowns.extend(dev_breakdowns)
            for b in dev_breakdowns:
                category_scores[b.category].append(b.score * b.weight)
        
        # Calculate sniper scores (PumpFun extension)
        if snipers or first_buyers_summary:
            sniper_breakdowns = await self.sniper_calc.calculate(snipers, first_buyers_summary)
            breakdowns.extend(sniper_breakdowns)
            for b in sniper_breakdowns:
                category_scores[b.category].append(b.score * b.weight)
        
        # Calculate category averages
        holder_score = self._average(category_scores[HeuristicCategory.HOLDER])
        whale_score = self._average(category_scores[HeuristicCategory.WHALE])
        market_score = self._average(category_scores[HeuristicCategory.MARKET])
        social_score = self._average(category_scores[HeuristicCategory.SOCIAL])
        security_score = self._average(category_scores[HeuristicCategory.SECURITY])
        dev_score = self._average(category_scores[HeuristicCategory.DEV])
        sniper_score = self._average(category_scores[HeuristicCategory.SNIPER])
        
        # Calculate overall score (weighted average of categories)
        # Dev and sniper scores are weighted higher for PumpFun risk assessment
        weighted_scores = []
        
        if holder_score is not None:
            weighted_scores.append(holder_score)
        if whale_score is not None:
            weighted_scores.append(whale_score)
        if market_score is not None:
            weighted_scores.append(market_score)
        if social_score is not None:
            weighted_scores.append(social_score * Decimal("0.5"))  # Lower weight
        if security_score is not None:
            weighted_scores.append(security_score)
        if dev_score is not None:
            weighted_scores.append(dev_score * Decimal("1.5"))  # Higher weight
        if sniper_score is not None:
            weighted_scores.append(sniper_score * Decimal("1.5"))  # Higher weight
        
        overall = self._average(weighted_scores) if weighted_scores else Decimal("50")
        
        # Clamp to 0-100
        overall = max(Decimal("0"), min(Decimal("100"), overall))
        
        # Determine overall level
        overall_level = self._score_to_level(overall)
        
        return ScoreResult(
            overall_score=overall,
            overall_level=overall_level,
            holder_score=holder_score,
            whale_score=whale_score,
            market_score=market_score,
            social_score=social_score,
            security_score=security_score,
            dev_score=dev_score,
            sniper_score=sniper_score,
            breakdown=breakdowns,
        )

    @staticmethod
    def _average(scores: list[Decimal]) -> Decimal | None:
        """Calculate average of scores."""
        if not scores:
            return None
        return sum(scores) / len(scores)

    @staticmethod
    def _score_to_level(score: Decimal) -> ScoreLevel:
        """Convert numeric score to level."""
        if score >= 70:
            return ScoreLevel.GREEN
        elif score >= 40:
            return ScoreLevel.YELLOW
        else:
            return ScoreLevel.RED
