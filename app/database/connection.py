"""
PostgreSQL database connection pool.

Uses asyncpg for high-performance async operations.
"""

import logging
from typing import Any

import asyncpg


logger = logging.getLogger(__name__)


class DatabasePool:
    """
    Async PostgreSQL connection pool wrapper.
    
    Provides a clean interface for database operations
    with proper connection management.
    """

    def __init__(self, database_url: str):
        """
        Initialize database pool.
        
        Args:
            database_url: PostgreSQL connection string
        """
        self.database_url = database_url
        self._pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        """Create the connection pool."""
        logger.info("Connecting to database...")
        self._pool = await asyncpg.create_pool(
            self.database_url,
            min_size=2,
            max_size=10,
            command_timeout=30,
        )
        logger.info("Database connection pool created")

    async def disconnect(self) -> None:
        """Close the connection pool."""
        if self._pool:
            await self._pool.close()
            logger.info("Database connection pool closed")

    async def execute(self, query: str, *args: Any) -> str:
        """
        Execute a query without returning results.
        
        Args:
            query: SQL query
            *args: Query parameters
            
        Returns:
            Status string (e.g., "UPDATE 5")
        """
        if not self._pool:
            raise RuntimeError("Database pool not connected")
        
        async with self._pool.acquire() as conn:
            return await conn.execute(query, *args)

    async def fetch(self, query: str, *args: Any) -> list[asyncpg.Record]:
        """
        Execute a query and return all rows.
        
        Args:
            query: SQL query
            *args: Query parameters
            
        Returns:
            List of records
        """
        if not self._pool:
            raise RuntimeError("Database pool not connected")
        
        async with self._pool.acquire() as conn:
            return await conn.fetch(query, *args)

    async def fetchrow(self, query: str, *args: Any) -> asyncpg.Record | None:
        """
        Execute a query and return first row.
        
        Args:
            query: SQL query
            *args: Query parameters
            
        Returns:
            Single record or None
        """
        if not self._pool:
            raise RuntimeError("Database pool not connected")
        
        async with self._pool.acquire() as conn:
            return await conn.fetchrow(query, *args)

    async def fetchval(self, query: str, *args: Any) -> Any:
        """
        Execute a query and return first column of first row.
        
        Args:
            query: SQL query
            *args: Query parameters
            
        Returns:
            Single value
        """
        if not self._pool:
            raise RuntimeError("Database pool not connected")
        
        async with self._pool.acquire() as conn:
            return await conn.fetchval(query, *args)
