"""
Admin command handlers.

Only accessible by users in ADMIN_TELEGRAM_IDS.
"""

import logging

from telegram import Update
from telegram.ext import ContextTypes

from app.config import Settings
from app.scoring.heuristics import HeuristicManager


logger = logging.getLogger(__name__)


def is_admin(user_id: int, settings: Settings) -> bool:
    """Check if user is an admin."""
    return user_id in settings.admin_ids


async def admin_reload_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle /reload command - reloads heuristics from database.
    
    Allows adjusting scoring without bot restart.
    """
    if not update.message or not update.effective_user:
        return
    
    settings: Settings = context.bot_data["settings"]
    
    # Check admin permission
    if not is_admin(update.effective_user.id, settings):
        await update.message.reply_text("This command is admin-only.")
        return
    
    heuristics: HeuristicManager = context.bot_data["heuristics"]
    
    try:
        await heuristics.reload()
        count = len(heuristics.get_all())
        
        await update.message.reply_text(
            f"Heuristics reloaded successfully.\n"
            f"Loaded {count} active heuristics."
        )
        
        logger.info(f"Admin {update.effective_user.id} reloaded heuristics")
        
    except Exception as e:
        logger.error(f"Failed to reload heuristics: {e}")
        await update.message.reply_text(
            f"Failed to reload heuristics: {e}"
        )


async def admin_stats_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle /stats command - shows bot statistics.
    """
    if not update.message or not update.effective_user:
        return
    
    settings: Settings = context.bot_data["settings"]
    
    # Check admin permission
    if not is_admin(update.effective_user.id, settings):
        await update.message.reply_text("This command is admin-only.")
        return
    
    # Get stats from database
    from app.database.connection import DatabasePool
    from app.services.user import UserService
    
    user_service: UserService = context.bot_data["user_service"]
    
    try:
        # Get basic stats
        top_scanners = await user_service.get_top_scanners(5)
        
        stats_text = "<b>Bot Statistics</b>\n\n"
        
        if top_scanners:
            stats_text += "<b>Top Scanners:</b>\n"
            for i, user in enumerate(top_scanners, 1):
                username = user.username or f"User {user.telegram_id}"
                stats_text += f"{i}. {username}: {user.scans_total} scans\n"
        
        await update.message.reply_text(stats_text, parse_mode="HTML")
        
    except Exception as e:
        logger.error(f"Failed to get stats: {e}")
        await update.message.reply_text(f"Failed to get stats: {e}")
