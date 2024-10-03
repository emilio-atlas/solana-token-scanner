"""
Trending tokens service.

Tracks token scan velocity and ranks tokens per chain.
Updates trending_tokens table on each scan.
"""

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional

from app.database.connection import DatabasePool
from app.models.kol import TrendingToken


logger = logging.getLogger(__name__)


class TrendingService:
    """
    Service for tracking and ranking trending tokens per chain.
    
    Updates trending metrics when tokens are scanned and calculates
    velocity scores for ranking.
    """
    
    def __init__(self, db_pool: DatabasePool):
        """
        Initialize trending service.
        
        Args:
            db_pool: Database connection pool
        """
        self.db_pool = db_pool
    
    async def record_scan(
        self,
        chain: str,
        address: str,
        token_name: Optional[str] = None,
        token_symbol: Optional[str] = None,
        user_id: Optional[int] = None,
        chat_id: Optional[int] = None,
    ) -> None:
        """
        Record a token scan and update trending metrics.
        
        This should be called after every successful scan to track
        scan velocity and update rankings.
        
        Args:
            chain: Blockchain (solana, ethereum, base, etc.)
            address: Token address
            token_name: Token name (optional, updates if provided)
            token_symbol: Token symbol (optional, updates if provided)
            user_id: Telegram user ID who scanned (for unique user tracking)
            chat_id: Telegram chat ID (for unique group tracking)
        """
        try:
            now = datetime.utcnow()
            one_hour_ago = now - timedelta(hours=1)
            one_day_ago = now - timedelta(days=1)
            
            # Upsert trending token record (scan_count column may not exist in older schemas)
            query = """
                INSERT INTO trending_tokens 
                (chain, token_address, token_name, token_symbol, scans_1h, scans_24h, 
                 unique_users_1h, unique_groups_1h, last_scan_at, updated_at)
                VALUES ($1, $2, $3, $4, 1, 1, 
                        CASE WHEN $5 IS NOT NULL THEN 1 ELSE 0 END,
                        CASE WHEN $6 IS NOT NULL THEN 1 ELSE 0 END,
                        $7, $7)
                ON CONFLICT (chain, token_address) 
                DO UPDATE SET
                    token_name = COALESCE(EXCLUDED.token_name, trending_tokens.token_name),
                    token_symbol = COALESCE(EXCLUDED.token_symbol, trending_tokens.token_symbol),
                    scans_1h = trending_tokens.scans_1h + 1,
                    scans_24h = trending_tokens.scans_24h + 1,
                    last_scan_at = EXCLUDED.last_scan_at,
                    updated_at = EXCLUDED.updated_at
            """
            
            await self.db_pool.execute(
                query,
                chain,
                address,
                token_name,
                token_symbol,
                user_id,
                chat_id,
                now,
            )
            
            # Clean up old scans (reset counters for scans older than time windows)
            # This is done periodically, but we can also do it here occasionally
            await self._cleanup_old_scans(chain, address, one_hour_ago, one_day_ago)
            
            # Recalculate velocity and rank for this chain
            await self._update_rankings(chain)
            
        except Exception as e:
            # Don't fail the scan if trending update fails
            logger.error(f"Failed to update trending for {chain}:{address}: {e}")

    async def increment_token_scan(
        self,
        chain: str,
        address: str,
        token_name: Optional[str] = None,
        token_symbol: Optional[str] = None,
    ) -> None:
        """
        Increment internal heat for a token (scan_count + last_scan_at).
        Optimized for high-frequency updates: single atomic upsert.
        Call on every scan or token-related button click (Chart, Holders, etc.).
        """
        try:
            await self.db_pool.execute(
                "SELECT increment_token_scan($1, $2, $3, $4)",
                chain,
                address,
                token_name,
                token_symbol,
            )
        except Exception as e:
            # Fallback if DB function missing: use inline upsert (without scan_count)
            try:
                now = datetime.utcnow()
                await self.db_pool.execute(
                    """
                    INSERT INTO trending_tokens (chain, token_address, token_name, token_symbol, last_scan_at, updated_at)
                    VALUES ($1, $2, $3, $4, $5, $5)
                    ON CONFLICT (chain, token_address) DO UPDATE SET
                        last_scan_at = EXCLUDED.last_scan_at,
                        updated_at = EXCLUDED.updated_at,
                        token_name = COALESCE(EXCLUDED.token_name, trending_tokens.token_name),
                        token_symbol = COALESCE(EXCLUDED.token_symbol, trending_tokens.token_symbol)
                    """,
                    chain,
                    address,
                    token_name,
                    token_symbol,
                    now,
                )
            except Exception as e2:
                logger.debug(f"Increment token scan failed for {chain}:{address[:8]}: {e2}")
    
    async def _cleanup_old_scans(
        self,
        chain: str,
        address: str,
        one_hour_ago: datetime,
        one_day_ago: datetime,
    ) -> None:
        """
        Clean up scan counts based on scan_history timestamps.
        
        This ensures scans_1h and scans_24h reflect actual recent activity.
        """
        try:
            # Count actual scans in time windows from scan_history
            query = """
                WITH recent_scans AS (
                    SELECT 
                        COUNT(*) FILTER (WHERE created_at >= $1) as scans_1h,
                        COUNT(*) FILTER (WHERE created_at >= $2) as scans_24h,
                        COUNT(DISTINCT user_id) FILTER (WHERE created_at >= $1) as users_1h,
                        COUNT(DISTINCT chat_id) FILTER (WHERE created_at >= $1) as groups_1h
                    FROM scan_history
                    WHERE chain = $3 AND address = $4
                )
                UPDATE trending_tokens
                SET 
                    scans_1h = recent_scans.scans_1h,
                    scans_24h = recent_scans.scans_24h,
                    unique_users_1h = recent_scans.users_1h,
                    unique_groups_1h = recent_scans.groups_1h
                FROM recent_scans
                WHERE trending_tokens.chain = $3 
                  AND trending_tokens.token_address = $4
            """
            
            await self.db_pool.execute(
                query,
                one_hour_ago,
                one_day_ago,
                chain,
                address,
            )
        except Exception as e:
            logger.warning(f"Failed to cleanup old scans for {chain}:{address}: {e}")
    
    async def _update_rankings(self, chain: str) -> None:
        """
        Recalculate velocity scores and rankings for a chain.
        
        Velocity formula:
        - Weight recent scans (1h) more heavily
        - Factor in unique users/groups (social proof)
        - Calculate trend direction (rising/stable/falling)
        """
        try:
            # Calculate velocity score
            # Formula: (scans_1h * 3) + (scans_24h * 1) + (unique_users_1h * 2) + (unique_groups_1h * 1)
            query = """
                UPDATE trending_tokens
                SET 
                    velocity_score = (
                        (scans_1h * 3.0) + 
                        (scans_24h * 1.0) + 
                        (unique_users_1h * 2.0) + 
                        (unique_groups_1h * 1.0)
                    ),
                    trend_direction = CASE
                        WHEN scans_1h > scans_24h / 24 THEN 'rising'
                        WHEN scans_1h < scans_24h / 48 THEN 'falling'
                        ELSE 'stable'
                    END,
                    rank = subq.rank,
                    peak_rank = LEAST(COALESCE(peak_rank, 999), subq.rank),
                    first_trending_at = COALESCE(
                        first_trending_at,
                        CASE WHEN subq.rank <= 20 THEN NOW() ELSE NULL END
                    )
                FROM (
                    SELECT 
                        token_address,
                        ROW_NUMBER() OVER (
                            ORDER BY 
                                (scans_1h * 3.0 + scans_24h * 1.0 + unique_users_1h * 2.0 + unique_groups_1h * 1.0) DESC,
                                last_scan_at DESC
                        ) as rank
                    FROM trending_tokens
                    WHERE chain = $1
                      AND scans_1h > 0  -- Only rank tokens with recent activity
                ) subq
                WHERE trending_tokens.chain = $1
                  AND trending_tokens.token_address = subq.token_address
            """
            
            await self.db_pool.execute(query, chain)
            
        except Exception as e:
            logger.error(f"Failed to update rankings for {chain}: {e}")
    
    async def get_trending(
        self,
        chain: str,
        limit: int = 20,
        min_scans: int = 2,
    ) -> list[TrendingToken]:
        """
        Get trending tokens for a chain, ranked by velocity.
        
        Args:
            chain: Blockchain to get trending for
            limit: Maximum number of tokens to return
            min_scans: Minimum scans_1h to be included
            
        Returns:
            List of TrendingToken models, sorted by rank
        """
        try:
            query = """
                SELECT 
                    id,
                    chain,
                    token_address,
                    token_name,
                    token_symbol,
                    scans_1h,
                    scans_24h,
                    unique_users_1h,
                    unique_groups_1h,
                    velocity_score,
                    trend_direction,
                    rank,
                    peak_rank,
                    first_trending_at,
                    last_scan_at,
                    updated_at
                FROM trending_tokens
                WHERE chain = $1
                  AND scans_1h >= $2
                  AND rank IS NOT NULL
                ORDER BY rank ASC
                LIMIT $3
            """
            
            rows = await self.db_pool.fetch(query, chain, min_scans, limit)
            
            trending = []
            for row in rows:
                trending.append(TrendingToken(
                    id=row["id"],
                    chain=row["chain"],
                    token_address=row["token_address"],
                    token_name=row["token_name"],
                    token_symbol=row["token_symbol"],
                    scans_1h=row["scans_1h"],
                    scans_24h=row["scans_24h"],
                    unique_users_1h=row["unique_users_1h"],
                    unique_groups_1h=row["unique_groups_1h"],
                    scan_count=0,  # Deprecated column, use scans_1h/scans_24h instead
                    velocity_score=Decimal(str(row["velocity_score"] or 0)),
                    trend_direction=row["trend_direction"] or "stable",
                    rank=row["rank"],
                    peak_rank=row["peak_rank"],
                    first_trending_at=row["first_trending_at"],
                    last_scan_at=row["last_scan_at"],
                    updated_at=row["updated_at"],
                ))
            
            return trending
            
        except Exception as e:
            logger.error(f"Failed to get trending for {chain}: {e}")
            return []
    
    async def get_all_chains(self) -> list[str]:
        """
        Get list of all chains that have trending tokens.
        
        Returns:
            List of chain names (e.g., ["solana", "ethereum", "base"])
        """
        try:
            query = """
                SELECT DISTINCT chain
                FROM trending_tokens
                WHERE scans_1h > 0
                ORDER BY chain
            """
            
            rows = await self.db_pool.fetch(query)
            return [row["chain"] for row in rows]
            
        except Exception as e:
            logger.error(f"Failed to get chains: {e}")
            return []
