"""
Social presence score calculator.

Analyzes social media presence and engagement.
"""

from decimal import Decimal

from app.models.token import TokenSocial
from app.models.scores import ScoreBreakdown, ScoreLevel, HeuristicCategory
from app.scoring.heuristics import HeuristicManager


class SocialCalculator:
    """
    Calculates social-related scores.
    
    Factors:
    - Website presence
    - Twitter presence
    - Telegram/Discord presence
    - Follower counts (when available)
    """

    def __init__(self, heuristics: HeuristicManager):
        self.heuristics = heuristics

    async def calculate(
        self,
        social: TokenSocial,
    ) -> list[ScoreBreakdown]:
        """
        Calculate social-related scores.
        
        Args:
            social: Social presence data
            
        Returns:
            List of score breakdowns
        """
        breakdowns = []
        
        # Website presence
        breakdown = self._score_website(social.website)
        breakdowns.append(breakdown)
        
        # Twitter presence
        breakdown = self._score_twitter(social.twitter, social.twitter_followers)
        breakdowns.append(breakdown)
        
        # Community presence (Telegram/Discord)
        breakdown = self._score_community(social.telegram, social.discord)
        breakdowns.append(breakdown)
        
        return breakdowns

    def _score_website(self, website: str | None) -> ScoreBreakdown:
        """Score based on website presence."""
        heuristic = self.heuristics.get(HeuristicCategory.SOCIAL, "has_website")
        weight = heuristic.weight if heuristic else Decimal("0.5")
        
        if website:
            score = Decimal("80")
            level = ScoreLevel.GREEN
            explanation = f"Has website: {website}"
        else:
            score = Decimal("40")
            level = ScoreLevel.YELLOW
            explanation = "No website found"
        
        return ScoreBreakdown(
            category=HeuristicCategory.SOCIAL,
            name="website_presence",
            score=score,
            level=level,
            weight=weight,
            raw_value=bool(website),
            explanation=explanation,
        )

    def _score_twitter(
        self, 
        twitter: str | None, 
        followers: int | None
    ) -> ScoreBreakdown:
        """Score based on Twitter presence and followers."""
        heuristic = self.heuristics.get(HeuristicCategory.SOCIAL, "has_twitter")
        weight = heuristic.weight if heuristic else Decimal("0.7")
        
        if not twitter:
            score = Decimal("30")
            level = ScoreLevel.YELLOW
            explanation = "No Twitter/X found"
        elif followers is not None:
            # Score based on follower count
            if followers >= 10000:
                score = Decimal("90")
                level = ScoreLevel.GREEN
                explanation = f"Strong Twitter: {followers:,} followers"
            elif followers >= 1000:
                score = Decimal("70")
                level = ScoreLevel.GREEN
                explanation = f"Good Twitter: {followers:,} followers"
            elif followers >= 100:
                score = Decimal("50")
                level = ScoreLevel.YELLOW
                explanation = f"Small Twitter: {followers:,} followers"
            else:
                score = Decimal("35")
                level = ScoreLevel.YELLOW
                explanation = f"New Twitter: {followers} followers"
        else:
            # Has Twitter but no follower count
            score = Decimal("60")
            level = ScoreLevel.YELLOW
            explanation = f"Has Twitter: {twitter}"
        
        return ScoreBreakdown(
            category=HeuristicCategory.SOCIAL,
            name="twitter_presence",
            score=score,
            level=level,
            weight=weight,
            raw_value={"handle": twitter, "followers": followers},
            explanation=explanation,
        )

    def _score_community(
        self, 
        telegram: str | None, 
        discord: str | None
    ) -> ScoreBreakdown:
        """Score based on community channels."""
        heuristic = self.heuristics.get(HeuristicCategory.SOCIAL, "has_community")
        weight = heuristic.weight if heuristic else Decimal("0.5")
        
        has_telegram = bool(telegram)
        has_discord = bool(discord)
        
        if has_telegram and has_discord:
            score = Decimal("85")
            level = ScoreLevel.GREEN
            explanation = "Has both Telegram and Discord"
        elif has_telegram or has_discord:
            score = Decimal("60")
            level = ScoreLevel.YELLOW
            channel = "Telegram" if has_telegram else "Discord"
            explanation = f"Has {channel} community"
        else:
            score = Decimal("30")
            level = ScoreLevel.YELLOW
            explanation = "No community channels found"
        
        return ScoreBreakdown(
            category=HeuristicCategory.SOCIAL,
            name="community_presence",
            score=score,
            level=level,
            weight=weight,
            raw_value={"telegram": has_telegram, "discord": has_discord},
            explanation=explanation,
        )
