"""
Metadata Quality Heuristic.

Scores tokens based on the quality of their metadata:
- Has image
- Has description
- Has social links (twitter, telegram, website)

Thresholds configurable via env vars (PUMPFUN_METADATA_TWITTER_POINTS, etc.)
"""

import logging
from typing import Optional

from app.pumpfun.heuristics.base import BaseHeuristic, HeuristicResult, HeuristicContext
from app.pumpfun.config import get_pumpfun_settings


logger = logging.getLogger(__name__)


class MetadataQualityHeuristic(BaseHeuristic):
    """
    Heuristic that evaluates the quality of token metadata.
    
    Modern meme coin meta: Twitter + Telegram is standard.
    Website is rare and optional. Image is expected.
    
    Scoring (default, all configurable):
    - Has image: +1 (essential for memes)
    - Has Twitter: +2 (most important social)
    - Has Telegram: +1 (community signal)
    - Has description (> 20 chars): +1 (optional but nice)
    - Has Website: +0 (not expected in current meta)
    - Zero effort (no image AND no Twitter/TG): -2
    
    Max possible: +5
    Min possible: -2
    """
    
    @property
    def name(self) -> str:
        return "metadata_quality"
    
    @property
    def category(self) -> str:
        return "metadata"
    
    @property
    def description(self) -> str:
        return "Evaluates token metadata quality (image, Twitter, Telegram)"
    
    async def evaluate(self, context: HeuristicContext) -> HeuristicResult:
        """Evaluate metadata quality for a token."""
        
        settings = get_pumpfun_settings()
        token = context.token
        score = 0
        reasons = []
        
        # Check if metadata was fetched
        if not token.metadata_fetched:
            # Metadata not fetched yet - neutral
            return HeuristicResult(
                name=self.name,
                points=0,
                details={"metadata_fetched": False, "reason": "Metadata not yet fetched"},
            )
        
        # Check for metadata fetch error
        if token.metadata_error:
            # Don't penalize - URI might just be broken/slow
            return HeuristicResult(
                name=self.name,
                points=0,
                details={"error": token.metadata_error, "reason": "Metadata fetch failed (neutral)"},
            )
        
        # Check image - essential for meme coins
        if token.image_url:
            score += settings.metadata_image_points
            reasons.append(f"has image (+{settings.metadata_image_points})")
        
        # Check Twitter - but verify it matches the token name
        if token.twitter:
            score += settings.metadata_twitter_points
            reasons.append(f"has Twitter (+{settings.metadata_twitter_points})")
            
            # Twitter-to-name match check
            # Token: PEPE | Twitter: @PepeCoinSol -> Good
            # Token: PEPE | Twitter: @JohnDoe123 -> Sus
            if token.name or token.symbol:
                twitter_handle = token.twitter.lower()
                token_name = (token.name or "").lower()
                token_symbol = (token.symbol or "").lower()
                
                # Check if Twitter handle contains token name or symbol
                name_in_twitter = token_name and len(token_name) >= 3 and token_name in twitter_handle
                symbol_in_twitter = token_symbol and len(token_symbol) >= 2 and token_symbol in twitter_handle
                
                if name_in_twitter or symbol_in_twitter:
                    score += settings.metadata_twitter_match_bonus
                    reasons.append(f"Twitter matches token (+{settings.metadata_twitter_match_bonus})")
                else:
                    score += settings.metadata_twitter_mismatch_penalty
                    reasons.append(f"Twitter doesn't match token ({settings.metadata_twitter_mismatch_penalty})")
        
        # Check Telegram - community signal
        if token.telegram:
            score += settings.metadata_telegram_points
            reasons.append(f"has Telegram (+{settings.metadata_telegram_points})")
        
        # Check description - nice to have
        if token.description and len(token.description.strip()) > 20:
            score += settings.metadata_description_points
            reasons.append(f"has description (+{settings.metadata_description_points})")
        
        # Check website - harder to fake than Twitter, upgraded value
        if token.website:
            score += settings.metadata_website_points
            reasons.append(f"has Website (+{settings.metadata_website_points})")
        
        # Penalty for absolute zero effort (no image AND no Twitter AND no Telegram)
        has_any_social = token.twitter or token.telegram
        if not token.image_url and not has_any_social:
            score += settings.metadata_zero_effort_penalty  # This is negative
            reasons.append(f"zero effort ({settings.metadata_zero_effort_penalty})")
        
        reason_str = ", ".join(reasons) if reasons else "minimal metadata"
        
        return HeuristicResult(
            name=self.name,
            points=score,
            details={
                "reason": reason_str,
                "has_image": bool(token.image_url),
                "has_twitter": bool(token.twitter),
                "has_telegram": bool(token.telegram),
                "has_description": bool(token.description),
                "has_website": bool(token.website),
            },
        )
