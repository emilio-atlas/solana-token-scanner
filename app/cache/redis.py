"""
Redis cache client.

Provides caching for token data with configurable TTLs.
"""

import json
import logging
from typing import Any

import redis.asyncio as redis


logger = logging.getLogger(__name__)


class CacheClient:
    """
    Async Redis cache client.
    
    Used for:
    - Caching scan results
    - Rate limiting
    - Session data
    """

    def __init__(self, redis_url: str):
        """
        Initialize cache client.
        
        Args:
            redis_url: Redis connection URL
        """
        self.redis_url = redis_url
        self._client: redis.Redis | None = None

    async def connect(self) -> None:
        """Connect to Redis."""
        logger.info("Connecting to Redis...")
        self._client = redis.from_url(
            self.redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
        # Test connection
        await self._client.ping()
        logger.info("Redis connection established")

    async def disconnect(self) -> None:
        """Close Redis connection."""
        if self._client:
            await self._client.close()
            logger.info("Redis connection closed")

    async def get(self, key: str) -> dict[str, Any] | None:
        """
        Get cached value by key.
        
        Args:
            key: Cache key
            
        Returns:
            Cached data or None
        """
        if not self._client:
            return None
        
        try:
            value = await self._client.get(key)
            if value:
                return json.loads(value)
            return None
        except Exception as e:
            logger.warning(f"Cache get failed: {e}")
            return None

    async def set(
        self, 
        key: str, 
        value: dict[str, Any], 
        ttl: int = 60
    ) -> None:
        """
        Set cached value with TTL.
        
        Args:
            key: Cache key
            value: Data to cache
            ttl: Time-to-live in seconds
        """
        if not self._client:
            return
        
        try:
            await self._client.setex(
                key,
                ttl,
                json.dumps(value, default=str),
            )
        except Exception as e:
            logger.warning(f"Cache set failed: {e}")

    async def exists(self, key: str) -> bool:
        """
        Check if key exists in cache.
        
        Args:
            key: Cache key
            
        Returns:
            True if key exists
        """
        if not self._client:
            return False
        
        try:
            return await self._client.exists(key) > 0
        except Exception as e:
            logger.warning(f"Cache exists check failed: {e}")
            return False

    async def delete(self, key: str) -> None:
        """
        Delete key from cache.
        
        Args:
            key: Cache key
        """
        if not self._client:
            return
        
        try:
            await self._client.delete(key)
        except Exception as e:
            logger.warning(f"Cache delete failed: {e}")

    async def flush_pattern(self, pattern: str) -> int:
        """
        Delete all keys matching pattern.
        
        Args:
            pattern: Key pattern (e.g., "scan:*")
            
        Returns:
            Number of keys deleted
        """
        if not self._client:
            return 0
        
        try:
            keys = await self._client.keys(pattern)
            if keys:
                return await self._client.delete(*keys)
            return 0
        except Exception as e:
            logger.warning(f"Cache flush pattern failed: {e}")
            return 0
