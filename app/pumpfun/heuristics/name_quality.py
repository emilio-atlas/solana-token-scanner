"""
Name Quality Heuristic.

Scores tokens based on the quality of their name and symbol.

Thresholds configurable via env vars (PUMPFUN_NAME_GARBAGE_PENALTY, etc.)
"""

import re
import unicodedata
from typing import Tuple

from app.pumpfun.heuristics.base import BaseHeuristic, HeuristicContext, HeuristicResult
from app.pumpfun.config import get_pumpfun_settings


class NameQualityHeuristic(BaseHeuristic):
    """
    Evaluates the quality of the token's name and symbol.
    
    Scoring (default, all configurable):
    - Garbage/spam name: -2 points
    - Clean meme name: +1 point
    
    Detection methods:
    - Excessive unicode/emoji
    - Too long (spam-like)
    - All caps with random characters
    - Known spam patterns
    - Clean 1-2 word meme format
    """
    
    @property
    def name(self) -> str:
        return "name_quality"
    
    @property
    def category(self) -> str:
        return "quality"
    
    @property
    def description(self) -> str:
        return "Evaluates token name and symbol quality"
    
    @property
    def weight(self) -> float:
        return 0.8  # Slightly lower weight - name is a weak signal
    
    # Known spam patterns (regex)
    SPAM_PATTERNS = [
        r'^[A-Z0-9]{20,}$',  # Long random alphanumeric
        r'^\d+$',  # Just numbers
        r'^(test|airdrop|presale|whitelist|claim)\b',  # Spam keywords
        r'(FREE|MOON|100X|1000X)',  # Hype spam
        r'(\$\$\$|💰💰💰)',  # Money spam
    ]
    
    # Clean meme patterns
    CLEAN_MEME_PATTERNS = [
        r'^[A-Z][a-z]+$',  # Single capitalized word: Pepe
        r'^[A-Z]{2,6}$',  # Short all-caps: PEPE, DOGE
        r'^[A-Z][a-z]+\s[A-Z][a-z]+$',  # Two words: Baby Doge
        r'^(baby|mini|inu|moon|safe)\s?\w+$',  # Common meme prefixes
        r'\w+(inu|doge|pepe|cat|frog)$',  # Common meme suffixes
    ]
    
    async def evaluate(self, context: HeuristicContext) -> HeuristicResult:
        """Evaluate name quality for a token."""
        
        settings = get_pumpfun_settings()
        
        name = context.token.name or ""
        symbol = context.token.symbol or ""
        
        # Analyze name and symbol
        name_score, name_reasons = self._analyze_text(name, "name", settings)
        symbol_score, symbol_reasons = self._analyze_text(symbol, "symbol", settings)
        
        # Combine scores
        total_score = name_score + symbol_score
        all_reasons = name_reasons + symbol_reasons
        
        # Determine final score
        if total_score < 0:
            return self._result(
                points=settings.name_garbage_penalty,
                name=name[:50],
                symbol=symbol[:10],
                is_garbage=True,
                reasons=all_reasons,
            )
        elif total_score > 0:
            return self._result(
                points=settings.name_clean_bonus,
                name=name[:50],
                symbol=symbol[:10],
                is_clean_meme=True,
                reasons=all_reasons,
            )
        
        return self._result(
            points=0,
            name=name[:50],
            symbol=symbol[:10],
            reasons=all_reasons or ["neutral"],
        )
    
    def _analyze_text(self, text: str, field: str, settings) -> Tuple[int, list]:
        """
        Analyze a text field for quality.
        
        Returns:
            Tuple of (score, reasons)
            - Negative score = garbage
            - Positive score = clean meme
            - Zero = neutral
        """
        if not text:
            return 0, [f"{field}: empty"]
        
        score = 0
        reasons = []
        
        # Check length (from settings)
        max_len = settings.name_max_length if field == "name" else settings.symbol_max_length
        if len(text) > max_len:
            score -= 1
            reasons.append(f"{field}: too long ({len(text)} chars)")
        
        # Check for excessive unicode
        non_ascii_ratio = self._non_ascii_ratio(text)
        if non_ascii_ratio > 0.5:
            score -= 1
            reasons.append(f"{field}: excessive unicode ({non_ascii_ratio:.0%})")
        
        # Check for spam patterns
        for pattern in self.SPAM_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                score -= 1
                reasons.append(f"{field}: spam pattern match")
                break
        
        # Check for clean meme patterns
        for pattern in self.CLEAN_MEME_PATTERNS:
            if re.match(pattern, text, re.IGNORECASE):
                score += 1
                reasons.append(f"{field}: clean meme format")
                break
        
        return score, reasons
    
    def _non_ascii_ratio(self, text: str) -> float:
        """Calculate the ratio of non-ASCII characters."""
        if not text:
            return 0.0
        
        non_ascii = sum(1 for c in text if ord(c) > 127)
        return non_ascii / len(text)
    
    def _has_excessive_emoji(self, text: str) -> bool:
        """Check if text has too many emojis."""
        emoji_count = sum(1 for c in text if self._is_emoji(c))
        return emoji_count > 3 or (len(text) > 0 and emoji_count / len(text) > 0.3)
    
    def _is_emoji(self, char: str) -> bool:
        """Check if a character is an emoji."""
        try:
            return unicodedata.category(char) in ('So', 'Sk')
        except (TypeError, ValueError):
            return False
