"""
Pump.fun Enrichment Service.

Enriches shortlisted tokens with market data from Birdeye.
Only called for tokens that pass the shortlist threshold.
"""

import asyncio
import logging
from datetime import datetime
from decimal import Decimal
from typing import Optional, List, Dict, Any
from dataclasses import dataclass

from app.database.connection import DatabasePool
from app.providers.birdeye import BirdeyeProvider
from app.pumpfun.config import get_pumpfun_settings
from app.pumpfun.models import PumpfunToken


logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class EnrichmentResult:
    """Result of token enrichment."""
    
    mint: str
    success: bool
    error: Optional[str] = None
    
    # Enriched data
    price_usd: Optional[Decimal] = None
    market_cap: Optional[Decimal] = None
    liquidity_usd: Optional[Decimal] = None
    volume_24h: Optional[Decimal] = None
    holder_count: Optional[int] = None
    
    # Metadata
    enriched_at: Optional[datetime] = None


@dataclass
class EnrichmentStats:
    """Statistics for the enrichment service."""
    
    tokens_enriched: int = 0
    tokens_failed: int = 0
    total_api_calls: int = 0


# ═══════════════════════════════════════════════════════════════════════════════
# ENRICHMENT SERVICE
# ═══════════════════════════════════════════════════════════════════════════════

class EnrichmentService:
    """
    Service for enriching shortlisted tokens with Birdeye data.
    
    This service is intentionally lightweight to minimize API usage.
    Only shortlisted tokens are enriched, and we use a minimal set of endpoints.
    
    Enriched data:
    - Price (USD)
    - Market cap
    - Liquidity
    - 24h volume
    - Holder count
    
    Usage:
        service = EnrichmentService(db_pool, birdeye_provider)
        result = await service.enrich_token(token)
    """
    
    def __init__(
        self,
        db_pool: DatabasePool,
        birdeye_provider: BirdeyeProvider,
    ):
        """
        Initialize the enrichment service.
        
        Args:
            db_pool: Database connection pool
            birdeye_provider: Birdeye API provider
        """
        self.db_pool = db_pool
        self.birdeye = birdeye_provider
        self.settings = get_pumpfun_settings()
        
        # Rate limiting
        self._semaphore = asyncio.Semaphore(self.settings.max_concurrent_enrichments)
        self._last_call = datetime.min
        
        # Statistics
        self.stats = EnrichmentStats()
        
        # Callbacks
        self.on_enriched: Optional[callable] = None
    
    # ═══════════════════════════════════════════════════════════════════════════
    # MAIN ENRICHMENT
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def enrich_token(self, token: PumpfunToken) -> EnrichmentResult:
        """
        Enrich a single token with Birdeye data.
        
        Args:
            token: The token to enrich
            
        Returns:
            EnrichmentResult with data or error
        """
        async with self._semaphore:
            # Rate limiting delay
            await self._rate_limit()
            
            try:
                # Fetch token overview from Birdeye
                overview = await self._fetch_token_overview(token.mint)
                
                if not overview:
                    self.stats.tokens_failed += 1
                    return EnrichmentResult(
                        mint=token.mint,
                        success=False,
                        error="Failed to fetch token overview",
                    )
                
                # Extract data
                result = EnrichmentResult(
                    mint=token.mint,
                    success=True,
                    price_usd=self._safe_decimal(overview.get("price")),
                    market_cap=self._safe_decimal(overview.get("mc")),
                    liquidity_usd=self._safe_decimal(overview.get("liquidity")),
                    volume_24h=self._safe_decimal(overview.get("v24hUSD")),
                    holder_count=overview.get("holder"),
                    enriched_at=datetime.utcnow(),
                )
                
                # Update database
                await self._update_token_enrichment(result)
                
                self.stats.tokens_enriched += 1
                
                logger.info(
                    f"Enriched {token.symbol}: "
                    f"price=${result.price_usd:.8f}, "
                    f"mc=${result.market_cap:,.0f}, "
                    f"liq=${result.liquidity_usd:,.0f}"
                )
                
                # Notify callback
                if self.on_enriched:
                    await self.on_enriched(result)
                
                return result
                
            except Exception as e:
                logger.error(f"Error enriching token {token.mint[:16]}...: {e}")
                self.stats.tokens_failed += 1
                return EnrichmentResult(
                    mint=token.mint,
                    success=False,
                    error=str(e),
                )
    
    async def enrich_batch(
        self,
        tokens: List[PumpfunToken],
        max_concurrent: int = 3
    ) -> List[EnrichmentResult]:
        """
        Enrich multiple tokens with rate limiting.
        
        Args:
            tokens: List of tokens to enrich
            max_concurrent: Maximum concurrent enrichments
            
        Returns:
            List of EnrichmentResults
        """
        results = []
        
        for token in tokens:
            result = await self.enrich_token(token)
            results.append(result)
            
            # Small delay between tokens
            await asyncio.sleep(self.settings.enrichment_delay_seconds)
        
        return results
    
    # ═══════════════════════════════════════════════════════════════════════════
    # BIRDEYE API CALLS
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def _fetch_token_overview(self, mint: str) -> Optional[Dict[str, Any]]:
        """
        Fetch token overview from Birdeye.
        
        Uses the existing BirdeyeProvider which already handles:
        - Rate limiting
        - Error handling
        - Response parsing
        """
        try:
            self.stats.total_api_calls += 1
            
            # Use the provider's get_token_overview method
            overview = await self.birdeye.get_token_overview(mint, chain="solana")
            
            return overview
            
        except Exception as e:
            logger.error(f"Birdeye API error: {e}")
            return None
    
    async def _rate_limit(self) -> None:
        """Apply rate limiting between API calls."""
        now = datetime.utcnow()
        elapsed = (now - self._last_call).total_seconds()
        
        if elapsed < self.settings.enrichment_delay_seconds:
            await asyncio.sleep(self.settings.enrichment_delay_seconds - elapsed)
        
        self._last_call = datetime.utcnow()
    
    # ═══════════════════════════════════════════════════════════════════════════
    # DATABASE OPERATIONS
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def _update_token_enrichment(self, result: EnrichmentResult) -> None:
        """Update token with enrichment data."""
        query = """
            UPDATE pf_tokens
            SET is_enriched = true,
                enriched_at = $2,
                price_usd = $3,
                market_cap = $4,
                liquidity_usd = $5,
                volume_24h = $6,
                holder_count = $7,
                updated_at = NOW()
            WHERE mint = $1
        """
        
        try:
            await self.db_pool.execute(
                query,
                result.mint,
                result.enriched_at,
                result.price_usd,
                result.market_cap,
                result.liquidity_usd,
                result.volume_24h,
                result.holder_count,
            )
        except Exception as e:
            logger.error(f"Error updating token enrichment: {e}")
    
    async def get_pending_enrichments(self, limit: int = 10) -> List[PumpfunToken]:
        """Get shortlisted tokens that haven't been enriched yet."""
        query = """
            SELECT * FROM pf_tokens
            WHERE is_shortlisted = true AND is_enriched = false
            ORDER BY shortlisted_at ASC
            LIMIT $1
        """
        
        try:
            rows = await self.db_pool.fetch(query, limit)
            return [PumpfunToken(**dict(row)) for row in rows]
        except Exception as e:
            logger.error(f"Error getting pending enrichments: {e}")
            return []
    
    # ═══════════════════════════════════════════════════════════════════════════
    # UTILITIES
    # ═══════════════════════════════════════════════════════════════════════════
    
    def _safe_decimal(self, value: Any) -> Optional[Decimal]:
        """Safely convert a value to Decimal."""
        if value is None:
            return None
        try:
            return Decimal(str(value))
        except (ValueError, TypeError):
            return None
    
    # ═══════════════════════════════════════════════════════════════════════════
    # STATISTICS
    # ═══════════════════════════════════════════════════════════════════════════
    
    def get_stats(self) -> dict:
        """Get enrichment service statistics."""
        success_rate = (
            self.stats.tokens_enriched / 
            max(self.stats.tokens_enriched + self.stats.tokens_failed, 1) * 100
        )
        
        return {
            "tokens_enriched": self.stats.tokens_enriched,
            "tokens_failed": self.stats.tokens_failed,
            "total_api_calls": self.stats.total_api_calls,
            "success_rate": round(success_rate, 2),
        }
    
    def reset_stats(self) -> None:
        """Reset statistics counters."""
        self.stats = EnrichmentStats()
