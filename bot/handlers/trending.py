"""
Trending tokens handler.

Shows trending tokens per chain based on scan velocity.
"""

import logging

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from app.services.trending import TrendingService
from bot.formatters.trending import format_trending_list


logger = logging.getLogger(__name__)


async def trending_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle /trending command.
    
    Shows trending tokens for a specific chain or all chains.
    Usage: /trending [chain]
    """
    if not update.effective_message:
        return
    
    trending_service: TrendingService = context.bot_data.get("trending_service")
    
    if not trending_service:
        await update.effective_message.reply_text(
            "❌ Trending service not available."
        )
        return
    
    # Parse chain from command args
    chain = None
    if context.args and len(context.args) > 0:
        chain = context.args[0].lower()
    
    # Get available chains
    available_chains = await trending_service.get_all_chains()
    
    if not chain:
        # Show chain selector
        if not available_chains:
            await update.effective_message.reply_text(
                "📊 <b>Trending Tokens</b>\n\n"
                "No trending tokens yet. Scan some tokens to see them here!",
                parse_mode="HTML",
            )
            return
        
        # Show chain selection keyboard
        keyboard = []
        for c in available_chains:
            keyboard.append([
                InlineKeyboardButton(
                    f"📈 {c.capitalize()}",
                    callback_data=f"trending:{c}"
                )
            ])
        
        await update.effective_message.reply_text(
            "📊 <b>Select Chain</b>\n\n"
            "Choose a chain to view trending tokens:",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return
    
    # Get trending tokens for chain
    trending = await trending_service.get_trending(chain=chain, limit=20)
    
    if not trending:
        await update.effective_message.reply_text(
            f"📊 <b>Trending on {chain.capitalize()}</b>\n\n"
            f"No trending tokens yet. Scan some tokens to see them here!",
            parse_mode="HTML",
        )
        return
    
    # Format and send
    text = format_trending_list(chain, trending)
    keyboard = _get_trending_keyboard(chain, available_chains)
    
    await update.effective_message.reply_text(
        text,
        parse_mode="HTML",
        reply_markup=keyboard,
        disable_web_page_preview=True,
    )


async def trending_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle trending callback queries (chain selection).
    """
    query = update.callback_query
    if not query or not query.data:
        return
    
    await query.answer()
    
    trending_service: TrendingService = context.bot_data.get("trending_service")
    
    if not trending_service:
        await query.message.reply_text("❌ Trending service not available.")
        return
    
    # Parse callback: trending:chain
    parts = query.data.split(":")
    if len(parts) < 2:
        return
    
    chain = parts[1]
    
    # Get trending tokens
    trending = await trending_service.get_trending(chain=chain, limit=20)
    
    if not trending:
        await query.message.edit_text(
            f"📊 <b>Trending on {chain.capitalize()}</b>\n\n"
            f"No trending tokens yet.",
            parse_mode="HTML",
        )
        return
    
    # Format and update
    text = format_trending_list(chain, trending)
    available_chains = await trending_service.get_all_chains()
    keyboard = _get_trending_keyboard(chain, available_chains)
    
    await query.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=keyboard,
        disable_web_page_preview=True,
    )


def _get_trending_keyboard(current_chain: str, available_chains: list[str]) -> InlineKeyboardMarkup:
    """Build keyboard for trending view with chain switcher."""
    keyboard = []
    
    # Chain switcher row (if multiple chains)
    if len(available_chains) > 1:
        chain_buttons = []
        for chain in available_chains[:5]:  # Max 5 chains per row
            label = f"📈 {chain.capitalize()}"
            if chain == current_chain:
                label = f"[{chain.capitalize()}]"
            chain_buttons.append(
                InlineKeyboardButton(label, callback_data=f"trending:{chain}")
            )
        keyboard.append(chain_buttons)
    
    # Refresh button
    keyboard.append([
        InlineKeyboardButton("🔄 Refresh", callback_data=f"trending:{current_chain}"),
    ])
    
    return InlineKeyboardMarkup(keyboard)
