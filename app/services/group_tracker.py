"""
Group tracking service.

Tracks groups, messages, and provides detailed analytics.
"""

import logging
from datetime import datetime, timedelta
from typing import Optional

from app.database.connection import DatabasePool


logger = logging.getLogger(__name__)


class GroupTrackerService:
    """
    Service for tracking groups and messages.
    
    Provides:
    - Group registration when bot is added
    - Message tracking and analytics
    - Activity statistics
    """
    
    def __init__(self, db_pool: DatabasePool):
        """
        Initialize group tracker service.
        
        Args:
            db_pool: Database connection pool
        """
        self.db_pool = db_pool
    
    async def register_group(
        self,
        telegram_id: int,
        title: Optional[str] = None,
        username: Optional[str] = None,
        group_type: str = "group",
        added_by_user_id: Optional[int] = None,
        member_count: int = 0,
    ) -> int:
        """
        Register a new group or update existing group.
        
        Args:
            telegram_id: Telegram chat ID
            title: Group title
            username: Group username (@handle)
            group_type: group, supergroup, or channel
            added_by_user_id: User who added the bot
            member_count: Current member count
            
        Returns:
            Database group ID
        """
        try:
            # Check if group exists
            existing = await self.db_pool.fetchrow(
                "SELECT id FROM groups WHERE telegram_id = $1",
                telegram_id,
            )
            
            if existing:
                # Update existing group
                await self.db_pool.execute(
                    """
                    UPDATE groups 
                    SET 
                        title = COALESCE($2, title),
                        username = COALESCE($3, username),
                        group_type = COALESCE($4, group_type),
                        member_count = $5,
                        is_active = true,
                        updated_at = NOW(),
                        last_activity_at = NOW()
                    WHERE telegram_id = $1
                    """,
                    telegram_id, title, username, group_type, member_count,
                )
                return existing["id"]
            else:
                # Insert new group
                result = await self.db_pool.fetchrow(
                    """
                    INSERT INTO groups 
                    (telegram_id, title, username, group_type, added_by_user_id, member_count)
                    VALUES ($1, $2, $3, $4, $5, $6)
                    RETURNING id
                    """,
                    telegram_id, title, username, group_type, added_by_user_id, member_count,
                )
                group_id = result["id"]
                # Create default group_settings so admins can configure immediately
                await self.db_pool.execute(
                    """
                    INSERT INTO group_settings (group_id)
                    VALUES ($1)
                    ON CONFLICT (group_id) DO NOTHING
                    """,
                    group_id,
                )
                logger.info(f"Registered new group: {telegram_id} ({title})")
                return group_id
                
        except Exception as e:
            logger.error(f"Failed to register group {telegram_id}: {e}")
            raise
    
    async def unregister_group(self, telegram_id: int) -> None:
        """
        Mark group as inactive (bot was removed).
        
        Args:
            telegram_id: Telegram chat ID
        """
        try:
            await self.db_pool.execute(
                """
                UPDATE groups 
                SET is_active = false, updated_at = NOW()
                WHERE telegram_id = $1
                """,
                telegram_id,
            )
            logger.info(f"Unregistered group: {telegram_id}")
        except Exception as e:
            logger.error(f"Failed to unregister group {telegram_id}: {e}")
    
    async def track_message(
        self,
        group_id: int,
        telegram_message_id: int,
        user_id: Optional[int] = None,
        message_type: str = "text",
        has_address: bool = False,
        address: Optional[str] = None,
        scan_performed: bool = False,
    ) -> None:
        """
        Track a message in a group.
        
        Args:
            group_id: Database group ID
            telegram_message_id: Telegram message ID
            user_id: User who sent the message (if available)
            message_type: text, photo, document, etc.
            has_address: Whether message contains an address
            address: The address if found
            scan_performed: Whether a scan was performed
        """
        try:
            await self.db_pool.execute(
                """
                INSERT INTO group_messages 
                (group_id, telegram_message_id, user_id, message_type, 
                 has_address, address, scan_performed, created_at)
                VALUES ($1, $2, $3, $4, $5, $6, $7, NOW())
                ON CONFLICT (group_id, telegram_message_id) DO NOTHING
                """,
                group_id, telegram_message_id, user_id, message_type,
                has_address, address, scan_performed,
            )
            
            # Update group activity timestamp
            await self.db_pool.execute(
                """
                UPDATE groups 
                SET last_activity_at = NOW(), 
                    total_scans = total_scans + CASE WHEN $1 THEN 1 ELSE 0 END
                WHERE id = $2
                """,
                scan_performed, group_id,
            )
            
        except Exception as e:
            logger.debug(f"Failed to track message: {e}")
    
    async def get_group_stats(
        self,
        group_id: int,
        days: int = 7,
    ) -> dict:
        """
        Get detailed statistics for a group.
        
        Args:
            group_id: Database group ID
            days: Number of days to analyze
            
        Returns:
            Dictionary with statistics
        """
        try:
            cutoff = datetime.utcnow() - timedelta(days=days)
            
            # Message stats
            msg_stats = await self.db_pool.fetchrow(
                """
                SELECT 
                    COUNT(*) as total_messages,
                    COUNT(*) FILTER (WHERE has_address) as messages_with_addresses,
                    COUNT(*) FILTER (WHERE scan_performed) as scans_performed,
                    COUNT(DISTINCT user_id) as unique_users
                FROM group_messages
                WHERE group_id = $1 AND created_at >= $2
                """,
                group_id, cutoff,
            )
            
            # Address stats
            address_stats = await self.db_pool.fetchrow(
                """
                SELECT 
                    COUNT(DISTINCT address) as unique_addresses,
                    address,
                    COUNT(*) as scan_count
                FROM group_messages
                WHERE group_id = $1 
                  AND has_address = true 
                  AND created_at >= $2
                GROUP BY address
                ORDER BY scan_count DESC
                LIMIT 10
                """,
                group_id, cutoff,
            )
            
            # Activity by hour
            hourly_activity = await self.db_pool.fetch(
                """
                SELECT 
                    EXTRACT(HOUR FROM created_at) as hour,
                    COUNT(*) as message_count
                FROM group_messages
                WHERE group_id = $1 AND created_at >= $2
                GROUP BY hour
                ORDER BY hour
                """,
                group_id, cutoff,
            )
            
            return {
                "total_messages": msg_stats["total_messages"] or 0,
                "messages_with_addresses": msg_stats["messages_with_addresses"] or 0,
                "scans_performed": msg_stats["scans_performed"] or 0,
                "unique_users": msg_stats["unique_users"] or 0,
                "top_addresses": address_stats if address_stats else [],
                "hourly_activity": [dict(row) for row in hourly_activity],
            }
            
        except Exception as e:
            logger.error(f"Failed to get group stats: {e}")
            return {}
    
    async def get_all_groups(self, active_only: bool = True) -> list[dict]:
        """
        Get all tracked groups.
        
        Args:
            active_only: Only return active groups
            
        Returns:
            List of group dictionaries
        """
        try:
            if active_only:
                rows = await self.db_pool.fetch(
                    """
                    SELECT g.*, 
                           COUNT(DISTINCT gm.id) as message_count,
                           COUNT(DISTINCT gm.user_id) as active_users
                    FROM groups g
                    LEFT JOIN group_messages gm ON g.id = gm.group_id 
                        AND gm.created_at >= NOW() - INTERVAL '7 days'
                    WHERE g.is_active = true
                    GROUP BY g.id
                    ORDER BY g.last_activity_at DESC
                    """
                )
            else:
                rows = await self.db_pool.fetch(
                    """
                    SELECT g.*, 
                           COUNT(DISTINCT gm.id) as message_count,
                           COUNT(DISTINCT gm.user_id) as active_users
                    FROM groups g
                    LEFT JOIN group_messages gm ON g.id = gm.group_id 
                        AND gm.created_at >= NOW() - INTERVAL '7 days'
                    GROUP BY g.id
                    ORDER BY g.last_activity_at DESC
                    """
                )
            
            return [dict(row) for row in rows]
            
        except Exception as e:
            logger.error(f"Failed to get groups: {e}")
            return []
