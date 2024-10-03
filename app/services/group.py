"""
Group service - manages Telegram groups and their settings.

Responsibilities:
- Group registration/lookup
- Group settings management
- Admin permission checks
- KOL subscription management
"""

import json
import logging
from datetime import datetime
from typing import Optional

from app.database.connection import DatabasePool
from app.models.group import (
    Group,
    GroupType,
    GroupAdmin,
    AdminRole,
    GroupSettings,
    GroupKolSubscription,
)


logger = logging.getLogger(__name__)


class GroupService:
    """
    Service for group management.
    
    Handles groups, settings, admins, and subscriptions.
    """
    
    def __init__(self, db_pool: DatabasePool):
        """
        Initialize group service.
        
        Args:
            db_pool: Database connection pool
        """
        self.db_pool = db_pool
    
    # ═══════════════════════════════════════════════════════════════════════════
    # GROUP MANAGEMENT
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def get_or_create(
        self,
        telegram_id: int,
        title: Optional[str] = None,
        username: Optional[str] = None,
        group_type: str = "group",
        added_by_user_id: Optional[int] = None,
    ) -> Group:
        """
        Get existing group or create new one.
        
        Also creates default settings for new groups.
        
        Args:
            telegram_id: Telegram chat ID
            title: Group title
            username: @username if public
            group_type: group, supergroup, or channel
            added_by_user_id: User who added the bot
            
        Returns:
            Group object
        """
        # Try to find existing group
        query = "SELECT * FROM groups WHERE telegram_id = $1"
        row = await self.db_pool.fetchrow(query, telegram_id)
        
        if row:
            return self._row_to_group(row)
        
        # Create new group
        insert_query = """
            INSERT INTO groups (telegram_id, title, username, group_type, added_by_user_id)
            VALUES ($1, $2, $3, $4, $5)
            RETURNING *
        """
        row = await self.db_pool.fetchrow(
            insert_query,
            telegram_id,
            title,
            username,
            group_type,
            added_by_user_id,
        )
        
        group = self._row_to_group(row)
        
        # Create default settings
        await self._create_default_settings(group.id)
        
        logger.info(f"Created new group: {telegram_id} ({title})")
        return group
    
    async def get_by_telegram_id(self, telegram_id: int) -> Optional[Group]:
        """Get group by Telegram chat ID."""
        query = "SELECT * FROM groups WHERE telegram_id = $1"
        row = await self.db_pool.fetchrow(query, telegram_id)
        
        if row:
            return self._row_to_group(row)
        return None
    
    async def update_activity(self, telegram_id: int) -> None:
        """Update group's last activity timestamp."""
        query = """
            UPDATE groups 
            SET last_activity_at = NOW(), 
                total_scans = total_scans + 1,
                updated_at = NOW()
            WHERE telegram_id = $1
        """
        await self.db_pool.execute(query, telegram_id)
    
    async def deactivate(self, telegram_id: int) -> None:
        """Mark group as inactive (bot was removed)."""
        query = """
            UPDATE groups 
            SET is_active = false, updated_at = NOW()
            WHERE telegram_id = $1
        """
        await self.db_pool.execute(query, telegram_id)
        logger.info(f"Deactivated group: {telegram_id}")
    
    # ═══════════════════════════════════════════════════════════════════════════
    # SETTINGS MANAGEMENT
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def get_settings(self, group_id: int) -> Optional[GroupSettings]:
        """Get settings for a group."""
        query = "SELECT * FROM group_settings WHERE group_id = $1"
        row = await self.db_pool.fetchrow(query, group_id)
        
        if row:
            return self._row_to_settings(row)
        return None
    
    async def get_settings_by_telegram_id(self, telegram_id: int) -> Optional[GroupSettings]:
        """Get settings by Telegram chat ID. Creates default settings if group exists but has none."""
        query = """
            SELECT gs.* FROM group_settings gs
            JOIN groups g ON gs.group_id = g.id
            WHERE g.telegram_id = $1
        """
        row = await self.db_pool.fetchrow(query, telegram_id)
        if row:
            return self._row_to_settings(row)
        # Group may have been registered by GroupTrackerService without group_settings
        group = await self.get_by_telegram_id(telegram_id)
        if group:
            await self._create_default_settings(group.id)
            row = await self.db_pool.fetchrow(query, telegram_id)
            if row:
                return self._row_to_settings(row)
        return None
    
    async def update_settings(
        self,
        group_id: int,
        updated_by: int,
        **kwargs,
    ) -> GroupSettings:
        """
        Update group settings.
        
        Args:
            group_id: Group database ID
            updated_by: User ID making the update
            **kwargs: Settings to update
            
        Returns:
            Updated GroupSettings
        """
        # Build dynamic update query
        set_clauses = ["updated_at = NOW()", "updated_by = $2"]
        values = [group_id, updated_by]
        param_idx = 3
        
        for key, value in kwargs.items():
            # Convert lists to JSON
            if isinstance(value, list):
                value = json.dumps(value)
            
            set_clauses.append(f"{key} = ${param_idx}")
            values.append(value)
            param_idx += 1
        
        query = f"""
            UPDATE group_settings 
            SET {', '.join(set_clauses)}
            WHERE group_id = $1
            RETURNING *
        """
        
        row = await self.db_pool.fetchrow(query, *values)
        logger.info(f"Updated settings for group {group_id}: {list(kwargs.keys())}")
        
        return self._row_to_settings(row)
    
    async def _create_default_settings(self, group_id: int) -> None:
        """Create default settings for a new group."""
        query = """
            INSERT INTO group_settings (group_id)
            VALUES ($1)
            ON CONFLICT (group_id) DO NOTHING
        """
        await self.db_pool.execute(query, group_id)
    
    # ═══════════════════════════════════════════════════════════════════════════
    # ADMIN MANAGEMENT
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def add_admin(
        self,
        group_id: int,
        user_id: int,
        role: AdminRole = AdminRole.ADMIN,
        granted_by: Optional[int] = None,
    ) -> GroupAdmin:
        """Add or update an admin for a group."""
        query = """
            INSERT INTO group_admins (group_id, user_id, role, granted_by)
            VALUES ($1, $2, $3, $4)
            ON CONFLICT (group_id, user_id) DO UPDATE SET
                role = $3,
                granted_by = $4,
                granted_at = NOW()
            RETURNING *
        """
        row = await self.db_pool.fetchrow(query, group_id, user_id, role.value, granted_by)
        logger.info(f"Added admin {user_id} to group {group_id} as {role.value}")
        
        return self._row_to_admin(row)
    
    async def remove_admin(self, group_id: int, user_id: int) -> bool:
        """Remove an admin from a group."""
        query = """
            DELETE FROM group_admins 
            WHERE group_id = $1 AND user_id = $2
            RETURNING id
        """
        result = await self.db_pool.fetchrow(query, group_id, user_id)
        return result is not None
    
    async def is_admin(self, group_id: int, user_id: int) -> bool:
        """Check if user is an admin of the group."""
        query = """
            SELECT 1 FROM group_admins 
            WHERE group_id = $1 AND user_id = $2
        """
        row = await self.db_pool.fetchrow(query, group_id, user_id)
        return row is not None
    
    async def get_admin(self, group_id: int, user_id: int) -> Optional[GroupAdmin]:
        """Get admin details for a user in a group."""
        query = """
            SELECT * FROM group_admins 
            WHERE group_id = $1 AND user_id = $2
        """
        row = await self.db_pool.fetchrow(query, group_id, user_id)
        
        if row:
            return self._row_to_admin(row)
        return None
    
    async def get_group_admins(self, group_id: int) -> list[GroupAdmin]:
        """Get all admins for a group."""
        query = "SELECT * FROM group_admins WHERE group_id = $1"
        rows = await self.db_pool.fetch(query, group_id)
        return [self._row_to_admin(row) for row in rows]
    
    # ═══════════════════════════════════════════════════════════════════════════
    # KOL SUBSCRIPTIONS
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def subscribe_to_kol(
        self,
        group_id: int,
        kol_id: int,
        subscribed_by: int,
        notify_on_call: bool = True,
        notify_on_buy: bool = False,
        notify_on_sell: bool = False,
    ) -> GroupKolSubscription:
        """Subscribe a group to KOL alerts."""
        query = """
            INSERT INTO group_kol_subscriptions 
            (group_id, kol_id, subscribed_by, notify_on_call, notify_on_buy, notify_on_sell)
            VALUES ($1, $2, $3, $4, $5, $6)
            ON CONFLICT (group_id, kol_id) DO UPDATE SET
                is_enabled = true,
                notify_on_call = $4,
                notify_on_buy = $5,
                notify_on_sell = $6
            RETURNING *
        """
        row = await self.db_pool.fetchrow(
            query, group_id, kol_id, subscribed_by, 
            notify_on_call, notify_on_buy, notify_on_sell
        )
        logger.info(f"Group {group_id} subscribed to KOL {kol_id}")
        
        return self._row_to_subscription(row)
    
    async def unsubscribe_from_kol(self, group_id: int, kol_id: int) -> bool:
        """Unsubscribe a group from KOL alerts."""
        query = """
            UPDATE group_kol_subscriptions 
            SET is_enabled = false
            WHERE group_id = $1 AND kol_id = $2
            RETURNING id
        """
        result = await self.db_pool.fetchrow(query, group_id, kol_id)
        return result is not None
    
    async def get_kol_subscriptions(self, group_id: int) -> list[GroupKolSubscription]:
        """Get all KOL subscriptions for a group."""
        query = """
            SELECT * FROM group_kol_subscriptions 
            WHERE group_id = $1 AND is_enabled = true
        """
        rows = await self.db_pool.fetch(query, group_id)
        return [self._row_to_subscription(row) for row in rows]
    
    async def get_groups_subscribed_to_kol(self, kol_id: int) -> list[int]:
        """Get all group telegram_ids subscribed to a KOL."""
        query = """
            SELECT g.telegram_id FROM groups g
            JOIN group_kol_subscriptions gks ON g.id = gks.group_id
            WHERE gks.kol_id = $1 
              AND gks.is_enabled = true 
              AND gks.notify_on_call = true
              AND g.is_active = true
        """
        rows = await self.db_pool.fetch(query, kol_id)
        return [row["telegram_id"] for row in rows]
    
    # ═══════════════════════════════════════════════════════════════════════════
    # HELPER METHODS
    # ═══════════════════════════════════════════════════════════════════════════
    
    @staticmethod
    def _row_to_group(row) -> Group:
        """Convert database row to Group model."""
        return Group(
            id=row["id"],
            telegram_id=row["telegram_id"],
            title=row.get("title"),
            username=row.get("username"),
            group_type=GroupType(row.get("group_type", "group")),
            is_active=row.get("is_active", True),
            is_premium=row.get("is_premium", False),
            member_count=row.get("member_count", 0),
            total_scans=row.get("total_scans", 0),
            created_at=row.get("created_at"),
            updated_at=row.get("updated_at"),
            last_activity_at=row.get("last_activity_at"),
        )
    
    @staticmethod
    def _row_to_settings(row) -> GroupSettings:
        """Convert database row to GroupSettings model."""
        # Parse JSON fields
        trending_chains = row.get("trending_chains", '["solana"]')
        if isinstance(trending_chains, str):
            trending_chains = json.loads(trending_chains)
        
        allowed_chains = row.get("allowed_chains", '["solana"]')
        if isinstance(allowed_chains, str):
            allowed_chains = json.loads(allowed_chains)
        
        blocked_tokens = row.get("blocked_tokens", "[]")
        if isinstance(blocked_tokens, str):
            blocked_tokens = json.loads(blocked_tokens)
        
        return GroupSettings(
            id=row["id"],
            group_id=row["group_id"],
            auto_scan_enabled=row.get("auto_scan_enabled", True),
            min_score_to_show=row.get("min_score_to_show", 0),
            show_warnings=row.get("show_warnings", True),
            compact_mode=row.get("compact_mode", False),
            quick_scan_enabled=row.get("quick_scan_enabled", False),
            trending_enabled=row.get("trending_enabled", False),
            trending_min_scans=row.get("trending_min_scans", 10),
            trending_chains=trending_chains,
            kol_calls_enabled=row.get("kol_calls_enabled", False),
            kol_min_followers=row.get("kol_min_followers", 10000),
            smart_money_enabled=row.get("smart_money_enabled", False),
            smart_money_min_wallets=row.get("smart_money_min_wallets", 3),
            new_tokens_enabled=row.get("new_tokens_enabled", False),
            new_tokens_min_liquidity=row.get("new_tokens_min_liquidity", 10000),
            allowed_chains=allowed_chains,
            blocked_tokens=blocked_tokens,
            max_scans_per_hour=row.get("max_scans_per_hour", 60),
            max_notifications_per_hour=row.get("max_notifications_per_hour", 10),
            cooldown_seconds=row.get("cooldown_seconds", 5),
            updated_at=row.get("updated_at"),
            updated_by=row.get("updated_by"),
        )
    
    @staticmethod
    def _row_to_admin(row) -> GroupAdmin:
        """Convert database row to GroupAdmin model."""
        return GroupAdmin(
            id=row["id"],
            group_id=row["group_id"],
            user_id=row["user_id"],
            role=AdminRole(row.get("role", "admin")),
            can_edit_settings=row.get("can_edit_settings", True),
            can_manage_notifications=row.get("can_manage_notifications", True),
            can_manage_kols=row.get("can_manage_kols", True),
            granted_at=row.get("granted_at"),
            granted_by=row.get("granted_by"),
        )
    
    @staticmethod
    def _row_to_subscription(row) -> GroupKolSubscription:
        """Convert database row to GroupKolSubscription model."""
        return GroupKolSubscription(
            id=row["id"],
            group_id=row["group_id"],
            kol_id=row["kol_id"],
            is_enabled=row.get("is_enabled", True),
            notify_on_call=row.get("notify_on_call", True),
            notify_on_buy=row.get("notify_on_buy", False),
            notify_on_sell=row.get("notify_on_sell", False),
            subscribed_by=row.get("subscribed_by"),
            subscribed_at=row.get("subscribed_at"),
        )
