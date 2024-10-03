"""
User service - manages Telegram users.

Handles user registration, tier management, and stats.
"""

import logging
from datetime import datetime
from typing import Optional

from app.models.user import User, UserTier
from app.database.connection import DatabasePool


logger = logging.getLogger(__name__)


class UserService:
    """
    Service for user management.
    
    Responsibilities:
    - User registration/lookup
    - Scan counting
    - Tier management
    - Referral tracking
    """

    def __init__(self, db_pool: DatabasePool):
        """
        Initialize user service.
        
        Args:
            db_pool: Database connection pool
        """
        self.db_pool = db_pool

    async def get_or_create(
        self,
        telegram_id: int,
        username: str | None = None,
        referred_by: int | None = None,
    ) -> User:
        """
        Get existing user or create new one.
        
        Args:
            telegram_id: Telegram user ID
            username: Telegram username (optional)
            referred_by: Referrer's user ID (optional)
            
        Returns:
            User object
        """
        # Try to find existing user
        query = "SELECT * FROM users WHERE telegram_id = $1"
        row = await self.db_pool.fetchrow(query, telegram_id)
        
        if row:
            return self._row_to_user(row)
        
        # Create new user
        insert_query = """
            INSERT INTO users (telegram_id, username, referred_by)
            VALUES ($1, $2, $3)
            RETURNING *
        """
        row = await self.db_pool.fetchrow(
            insert_query, 
            telegram_id, 
            username, 
            referred_by
        )
        
        logger.info(f"Created new user: {telegram_id}")
        
        # Update referrer's count if applicable
        if referred_by:
            await self._increment_referral_count(referred_by)
        
        return self._row_to_user(row)

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        """
        Get user by Telegram ID.
        
        Args:
            telegram_id: Telegram user ID
            
        Returns:
            User or None if not found
        """
        query = "SELECT * FROM users WHERE telegram_id = $1"
        row = await self.db_pool.fetchrow(query, telegram_id)
        
        if row:
            return self._row_to_user(row)
        return None

    async def increment_scan_count(self, telegram_id: int) -> None:
        """
        Increment user's scan count.
        
        Args:
            telegram_id: Telegram user ID
        """
        query = """
            UPDATE users 
            SET scans_today = scans_today + 1,
                scans_total = scans_total + 1,
                last_scan_at = NOW(),
                updated_at = NOW()
            WHERE telegram_id = $1
        """
        await self.db_pool.execute(query, telegram_id)

    async def reset_daily_scans(self) -> int:
        """
        Reset daily scan counts for all users.
        
        Should be called by a scheduled job at midnight.
        
        Returns:
            Number of users updated
        """
        query = "UPDATE users SET scans_today = 0 WHERE scans_today > 0"
        result = await self.db_pool.execute(query)
        # Extract count from result string like "UPDATE 5"
        count = int(result.split()[-1]) if result else 0
        logger.info(f"Reset daily scans for {count} users")
        return count

    async def update_tier(self, telegram_id: int, tier: UserTier) -> None:
        """
        Update user's subscription tier.
        
        Args:
            telegram_id: Telegram user ID
            tier: New tier level
        """
        query = """
            UPDATE users 
            SET tier = $2, updated_at = NOW()
            WHERE telegram_id = $1
        """
        await self.db_pool.execute(query, telegram_id, tier.value)
        logger.info(f"Updated user {telegram_id} tier to {tier.value}")

    async def get_top_scanners(self, limit: int = 10) -> list[User]:
        """
        Get top users by total scans.
        
        Args:
            limit: Number of users to return
            
        Returns:
            List of top users
        """
        query = """
            SELECT * FROM users 
            ORDER BY scans_total DESC 
            LIMIT $1
        """
        rows = await self.db_pool.fetch(query, limit)
        return [self._row_to_user(row) for row in rows]

    async def _increment_referral_count(self, user_id: int) -> None:
        """Increment referral count for a user."""
        query = """
            UPDATE users 
            SET referral_count = referral_count + 1,
                updated_at = NOW()
            WHERE id = $1
        """
        await self.db_pool.execute(query, user_id)

    @staticmethod
    def _row_to_user(row) -> User:
        """Convert database row to User model."""
        return User(
            id=row["id"],
            telegram_id=row["telegram_id"],
            username=row["username"],
            tier=UserTier(row["tier"]),
            scans_today=row["scans_today"],
            scans_total=row["scans_total"],
            referred_by=row["referred_by"],
            referral_count=row.get("referral_count", 0),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            last_scan_at=row.get("last_scan_at"),
        )
