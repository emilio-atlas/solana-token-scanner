"""
Group settings command handler.

Allows group admins to view and change per-group settings via inline buttons:
- Auto-scan, Quick scan, Trending, Warnings, KOL alerts (on/off toggles)
- Min score presets (0, 50, 100)
Only group admins or bot admins can change settings.
"""

import logging

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from telegram.constants import ChatMemberStatus

from app.services.group import GroupService
from app.models.group import GroupSettings
from app.config import Settings


logger = logging.getLogger(__name__)

# Callback prefix for settings buttons (must be short for 64-byte limit)
STG_PREFIX = "stg:"

# Boolean settings: callback key -> (db_field, label)
STG_TOGGLES = [
    ("auto_scan", "auto_scan_enabled", "📋 Auto-scan"),
    ("quick_scan", "quick_scan_enabled", "⚡ Quick scan"),
    ("trending", "trending_enabled", "📈 Trending"),
    ("warnings", "show_warnings", "⚠️ Warnings"),
    ("kol", "kol_calls_enabled", "📢 KOL alerts"),
]


async def _can_edit_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """True if user is bot admin or Telegram chat admin."""
    if not update.effective_user or not update.effective_chat:
        return False
    user_id = update.effective_user.id
    settings: Settings = context.bot_data.get("settings")
    if settings and user_id in settings.admin_ids:
        return True
    if update.effective_chat.type not in ("group", "supergroup"):
        return False
    try:
        member = await context.bot.get_chat_member(update.effective_chat.id, user_id)
        return member.status in (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR)
    except Exception:
        return False


async def _can_edit_settings_from_query(query, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """True if the user who pressed the button can edit settings (admin check)."""
    if not query.from_user or not query.message or not query.message.chat:
        return False
    user_id = query.from_user.id
    chat = query.message.chat
    settings: Settings = context.bot_data.get("settings")
    if settings and user_id in settings.admin_ids:
        return True
    if chat.type not in ("group", "supergroup"):
        return False
    try:
        member = await context.bot.get_chat_member(chat.id, user_id)
        return member.status in (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR)
    except Exception:
        return False


def _format_settings(gs: GroupSettings) -> str:
    """Format current group settings for display."""
    lines = [
        "⚙️ <b>Group settings</b>",
        "",
        "<b>Scan</b>",
        f"  • Auto-scan pasted addresses: {'on' if gs.auto_scan_enabled else 'off'}",
        f"  • Quick scan (fast first reply): {'on' if gs.quick_scan_enabled else 'off'}",
        f"  • Min score to show: {gs.min_score_to_show}",
        f"  • Show warnings: {'on' if gs.show_warnings else 'off'}",
        "",
        "<b>Notifications</b>",
        f"  • Trending alerts: {'on' if gs.trending_enabled else 'off'}",
        f"  • KOL call alerts: {'on' if gs.kol_calls_enabled else 'off'}",
        "",
    ]
    return "\n".join(lines)


def _build_settings_keyboard(gs: GroupSettings) -> InlineKeyboardMarkup:
    """Build inline keyboard with on/off toggles and min-score presets."""
    rows = []
    for callback_key, db_key, label in STG_TOGGLES:
        value = getattr(gs, db_key, False)
        btn_label = f"{label}: {'ON ✓' if value else 'OFF'}"
        # Toggle: current state is value, so callback encodes "set to not value"
        data = f"{STG_PREFIX}{callback_key}"
        rows.append([InlineKeyboardButton(btn_label, callback_data=data)])
    # Min score presets
    rows.append([
        InlineKeyboardButton(f"Min score: 0", callback_data=f"{STG_PREFIX}min:0"),
        InlineKeyboardButton(f"50", callback_data=f"{STG_PREFIX}min:50"),
        InlineKeyboardButton(f"100", callback_data=f"{STG_PREFIX}min:100"),
    ])
    return InlineKeyboardMarkup(rows)


async def settings_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle /settings command.

    In groups: show current settings and inline keyboard (toggles). Only admins see/use buttons.
    In private: explain that settings apply to groups.
    """
    if not update.message or not update.effective_chat:
        return

    chat = update.effective_chat
    group_service: GroupService = context.bot_data.get("group_service")

    if chat.type == "private":
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("📋 Main menu", callback_data="start:menu")],
        ])
        await update.message.reply_text(
            "⚙️ <b>Group settings</b>\n\n"
            "Settings apply to groups. Add the bot to a group and use /settings there to view "
            "or change options (auto-scan, quick scan, trending, etc.) via the button menu.",
            parse_mode="HTML",
            reply_markup=keyboard,
        )
        return

    if not group_service:
        await update.message.reply_text("❌ Group settings are not available.")
        return

    # Get or create group and its settings
    group = await group_service.get_or_create(
        telegram_id=chat.id,
        title=chat.title,
        username=chat.username,
        group_type=chat.type,
    )
    gs = await group_service.get_settings_by_telegram_id(chat.id)
    if not gs:
        await update.message.reply_text("❌ Group settings are not available.")
        return

    can_edit = await _can_edit_settings(update, context)
    text = _format_settings(gs)
    if can_edit:
        text += "\n\nTap a button to toggle (admins only)."
    else:
        text += "\n\n🔒 Only group admins can change these settings."
    keyboard = _build_settings_keyboard(gs) if can_edit else None

    await update.message.reply_text(
        text,
        parse_mode="HTML",
        reply_markup=keyboard,
    )


async def settings_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle button presses on the settings menu. Only admins can change settings.
    Callback data: stg:auto_scan, stg:quick_scan, ... (toggle) or stg:min:0|50|100.
    """
    query = update.callback_query
    if not query or not query.data or not query.data.startswith(STG_PREFIX):
        return

    # Only admins can change settings
    if not await _can_edit_settings_from_query(query, context):
        await query.answer("Only admins can change settings.", show_alert=True)
        return
    await query.answer()

    chat_id = query.message.chat.id if query.message and query.message.chat else None
    if not chat_id or query.message.chat.type not in ("group", "supergroup"):
        return

    group_service: GroupService = context.bot_data.get("group_service")
    if not group_service:
        return

    group = await group_service.get_by_telegram_id(chat_id)
    if not group:
        return

    gs = await group_service.get_settings_by_telegram_id(chat_id)
    if not gs:
        return

    # Parse callback: stg:key (toggle) or stg:min:N
    payload = query.data[len(STG_PREFIX):].strip()
    if ":" in payload:
        part, value_str = payload.split(":", 1)
        if part == "min":
            try:
                value = int(value_str)
                value = max(0, min(100, value))
                kwargs = {"min_score_to_show": value}
            except ValueError:
                return
        else:
            return
    else:
        # Toggle: find which boolean to flip
        key_to_db = {k: (db, lbl) for k, db, lbl in STG_TOGGLES}
        if payload not in key_to_db:
            return
        db_key, _ = key_to_db[payload]
        current = getattr(gs, db_key, False)
        kwargs = {db_key: not current}

    # Resolve updated_by (database user id)
    updated_by = 0
    user_service = context.bot_data.get("user_service")
    if query.from_user and user_service:
        try:
            user = await user_service.get_or_create(
                telegram_id=query.from_user.id,
                username=query.from_user.username,
            )
            updated_by = user.id
        except Exception:
            pass

    try:
        updated = await group_service.update_settings(group.id, updated_by, **kwargs)
        gs = updated
    except Exception as e:
        logger.exception("Failed to update group settings")
        await query.answer("Failed to update.", show_alert=True)
        return

    # Refresh the settings message with updated keyboard
    text = _format_settings(gs)
    keyboard = _build_settings_keyboard(gs)
    try:
        await query.edit_message_text(
            text,
            parse_mode="HTML",
            reply_markup=keyboard,
        )
    except Exception as e:
        logger.debug(f"Could not edit settings message: {e}")
