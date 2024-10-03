"""
Trading settings service for managing user trading preferences.
"""

import logging
from typing import Optional

from app.database.connection import DatabasePool

logger = logging.getLogger(__name__)


class TradingSettingsService:
    """Manage user trading settings."""
    
    def __init__(self, db: DatabasePool):
        self.db = db
    
    async def get_settings(self, user_id: int) -> dict:
        """Get user's trading settings, creating defaults if not exists."""
        # Try to get settings with new columns, fallback to old columns if migration not run
        try:
            settings = await self.db.fetchrow(
                """
                SELECT default_buy_amount, slippage_tolerance, default_wallet_id,
                       quick_buy_enabled_in_groups, auto_confirm_trades,
                       transaction_priority, max_price_impact_percent, max_slippage_percent
                FROM trading_settings
                WHERE user_id = $1
                """,
                user_id,
            )
        except Exception:
            # Fallback to old schema if new columns don't exist
            settings = await self.db.fetchrow(
                """
                SELECT default_buy_amount, slippage_tolerance, default_wallet_id,
                       quick_buy_enabled_in_groups, auto_confirm_trades
                FROM trading_settings
                WHERE user_id = $1
                """,
                user_id,
            )
        
        if settings:
            result = dict(settings)
            # Add defaults for new columns if they don't exist
            if "transaction_priority" not in result:
                result["transaction_priority"] = "medium"
            if "max_price_impact_percent" not in result:
                result["max_price_impact_percent"] = 5.0
            if "max_slippage_percent" not in result:
                result["max_slippage_percent"] = 5.0
            return result
        
        # Create default settings
        try:
            await self.db.execute(
                """
                INSERT INTO trading_settings (user_id, transaction_priority, max_price_impact_percent, max_slippage_percent)
                VALUES ($1, 'medium', 5.0, 5.0)
                """,
                user_id,
            )
        except Exception:
            # Fallback if new columns don't exist
            await self.db.execute(
                """
                INSERT INTO trading_settings (user_id)
                VALUES ($1)
                """,
                user_id,
            )
        
        return {
            "default_buy_amount": 0.5,
            "slippage_tolerance": 1.0,
            "default_wallet_id": None,
            "quick_buy_enabled_in_groups": True,
            "auto_confirm_trades": False,
            "transaction_priority": "medium",
            "max_price_impact_percent": 5.0,
            "max_slippage_percent": 5.0,
        }
    
    async def update_default_buy_amount(self, user_id: int, amount: float) -> bool:
        """Update default buy amount."""
        result = await self.db.execute(
            """
            INSERT INTO trading_settings (user_id, default_buy_amount, updated_at)
            VALUES ($1, $2, NOW())
            ON CONFLICT (user_id) DO UPDATE
            SET default_buy_amount = $2, updated_at = NOW()
            """,
            user_id,
            amount,
        )
        return "INSERT" in result or "UPDATE" in result
    
    async def update_slippage(self, user_id: int, slippage: float) -> bool:
        """Update slippage tolerance."""
        result = await self.db.execute(
            """
            INSERT INTO trading_settings (user_id, slippage_tolerance, updated_at)
            VALUES ($1, $2, NOW())
            ON CONFLICT (user_id) DO UPDATE
            SET slippage_tolerance = $2, updated_at = NOW()
            """,
            user_id,
            slippage,
        )
        return "INSERT" in result or "UPDATE" in result
    
    async def update_default_wallet(self, user_id: int, wallet_id: Optional[int]) -> bool:
        """Update default wallet for quick buy."""
        result = await self.db.execute(
            """
            INSERT INTO trading_settings (user_id, default_wallet_id, updated_at)
            VALUES ($1, $2, NOW())
            ON CONFLICT (user_id) DO UPDATE
            SET default_wallet_id = $2, updated_at = NOW()
            """,
            user_id,
            wallet_id,
        )
        return "INSERT" in result or "UPDATE" in result
    
    async def update_quick_buy_in_groups(self, user_id: int, enabled: bool) -> bool:
        """Update quick buy enabled in groups setting."""
        result = await self.db.execute(
            """
            INSERT INTO trading_settings (user_id, quick_buy_enabled_in_groups, updated_at)
            VALUES ($1, $2, NOW())
            ON CONFLICT (user_id) DO UPDATE
            SET quick_buy_enabled_in_groups = $2, updated_at = NOW()
            """,
            user_id,
            enabled,
        )
        return "INSERT" in result or "UPDATE" in result
    
    async def update_auto_confirm(self, user_id: int, enabled: bool) -> bool:
        """Update auto-confirm trades setting."""
        result = await self.db.execute(
            """
            INSERT INTO trading_settings (user_id, auto_confirm_trades, updated_at)
            VALUES ($1, $2, NOW())
            ON CONFLICT (user_id) DO UPDATE
            SET auto_confirm_trades = $2, updated_at = NOW()
            """,
            user_id,
            enabled,
        )
        return "INSERT" in result or "UPDATE" in result
    
    async def update_transaction_priority(self, user_id: int, priority: str) -> bool:
        """Update transaction priority (low, medium, high, very_high)."""
        if priority not in ("low", "medium", "high", "very_high"):
            raise ValueError(f"Invalid priority: {priority}")
        result = await self.db.execute(
            """
            INSERT INTO trading_settings (user_id, transaction_priority, updated_at)
            VALUES ($1, $2, NOW())
            ON CONFLICT (user_id) DO UPDATE
            SET transaction_priority = $2, updated_at = NOW()
            """,
            user_id,
            priority,
        )
        return "INSERT" in result or "UPDATE" in result
    
    async def update_max_price_impact(self, user_id: int, max_impact: float) -> bool:
        """Update maximum price impact percentage."""
        result = await self.db.execute(
            """
            INSERT INTO trading_settings (user_id, max_price_impact_percent, updated_at)
            VALUES ($1, $2, NOW())
            ON CONFLICT (user_id) DO UPDATE
            SET max_price_impact_percent = $2, updated_at = NOW()
            """,
            user_id,
            max_impact,
        )
        return "INSERT" in result or "UPDATE" in result
    
    async def update_max_slippage(self, user_id: int, max_slippage: float) -> bool:
        """Update maximum slippage tolerance percentage."""
        result = await self.db.execute(
            """
            INSERT INTO trading_settings (user_id, max_slippage_percent, updated_at)
            VALUES ($1, $2, NOW())
            ON CONFLICT (user_id) DO UPDATE
            SET max_slippage_percent = $2, updated_at = NOW()
            """,
            user_id,
            max_slippage,
        )
        return "INSERT" in result or "UPDATE" in result
