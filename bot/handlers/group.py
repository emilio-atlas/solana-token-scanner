"""
Group event handlers.

Handles bot being added/removed from groups and tracks messages.
"""

import logging

from telegram import Update
from telegram.ext import ContextTypes

from app.services.group_tracker import GroupTrackerService
from app.services.user import UserService


logger = logging.getLogger(__name__)


async def group_chat_created_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle when bot is added to a new group."""
    if not update.message or not update.effective_chat:
        return
    
    chat = update.effective_chat
    tracker: GroupTrackerService = context.bot_data.get("group_tracker")
    user_service: UserService = context.bot_data.get("user_service")
    
    if not tracker:
        logger.warning("Group tracker service not available")
        return
    
    try:
        # Get or create user who added bot
        added_by_user_id = None
        if update.effective_user:
            user = await user_service.get_or_create(
                telegram_id=update.effective_user.id,
                username=update.effective_user.username,
            )
            added_by_user_id = user.id
        
        # Register group (members_count not always present on Chat in PTB)
        member_count = getattr(chat, "members_count", None) or 0
        group_id = await tracker.register_group(
            telegram_id=chat.id,
            title=chat.title,
            username=chat.username,
            group_type=chat.type,
            added_by_user_id=added_by_user_id,
            member_count=member_count,
        )
        
        logger.info(f"Bot added to group: {chat.id} ({chat.title})")
        
        # Send welcome message
        welcome_text = (
            "👋 <b>Kero Scanner Bot</b>\n\n"
            "I'm ready to scan tokens and analyze wallets!\n\n"
            "Just paste a token or wallet address to get started.\n\n"
            "Use /help for more info."
        )
        
        await update.message.reply_text(
            welcome_text,
            parse_mode="HTML",
        )
        
    except Exception as e:
        logger.error(f"Failed to handle group creation: {e}", exc_info=True)


async def left_chat_member_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle when bot is removed from a group."""
    if not update.message or not update.effective_chat:
        return
    
    chat = update.effective_chat
    tracker: GroupTrackerService = context.bot_data.get("group_tracker")
    
    if not tracker:
        return
    
    try:
        # Check if bot was the one removed
        if update.message.left_chat_member:
            bot_id = context.bot.id if hasattr(context, 'bot') and context.bot else None
            if bot_id and update.message.left_chat_member.id == bot_id:
                await tracker.unregister_group(chat.id)
                logger.info(f"Bot removed from group: {chat.id}")
    except Exception as e:
        logger.error(f"Failed to handle bot removal: {e}", exc_info=True)


async def new_chat_members_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle when new members join (including bot)."""
    if not update.message or not update.effective_chat or not update.message.new_chat_members:
        return
    
    # Check if bot was added
    bot_id = context.bot.id if hasattr(context, 'bot') and context.bot else None
    bot_added = False
    if bot_id:
        bot_added = any(
            member.id == bot_id 
            for member in update.message.new_chat_members
        )
    
    if bot_added:
        await group_chat_created_handler(update, context)


async def group_message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Track messages in groups.
    
    This should be called for every message in a group to track activity.
    """
    if not update.message or not update.effective_chat:
        return
    
    # Only track group messages
    if update.effective_chat.type not in ("group", "supergroup"):
        return
    
    tracker: GroupTrackerService = context.bot_data.get("group_tracker")
    if not tracker:
        return
    
    try:
        # Get group ID
        group_row = await tracker.db_pool.fetchrow(
            "SELECT id FROM groups WHERE telegram_id = $1",
            update.effective_chat.id,
        )
        
        if not group_row:
            # Group not registered yet, register it
            await group_chat_created_handler(update, context)
            group_row = await tracker.db_pool.fetchrow(
                "SELECT id FROM groups WHERE telegram_id = $1",
                update.effective_chat.id,
            )
        
        if not group_row:
            return
        
        group_id = group_row["id"]
        
        # Get user ID if available
        user_id = None
        if update.effective_user:
            user_service: UserService = context.bot_data.get("user_service")
            if user_service:
                try:
                    user = await user_service.get_or_create(
                        telegram_id=update.effective_user.id,
                        username=update.effective_user.username,
                    )
                    user_id = user.id
                except:
                    pass
        
        # Check if message contains address
        from bot.handlers.scan import extract_address
        address = extract_address(update.message.text or "")
        has_address = bool(address)
        
        # Track message (scan_performed will be updated later if scan happens)
        await tracker.track_message(
            group_id=group_id,
            telegram_message_id=update.message.message_id,
            user_id=user_id,
            message_type=update.message.content_type or "text",
            has_address=has_address,
            address=address,
            scan_performed=False,  # Will be updated when scan completes
        )
        
        # IMPORTANT: Don't return here - let address_message_handler process the address
        # The group_message_handler just tracks, doesn't consume the message
        
    except Exception as e:
        logger.debug(f"Failed to track group message: {e}")
