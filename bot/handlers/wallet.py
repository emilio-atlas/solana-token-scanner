"""
Wallet research handler.

Handles wallet address analysis and profiling.
"""

import logging
import re
from typing import Optional

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from app.services.wallet_forensics import WalletForensicsService
from bot.formatters.wallet import format_wallet_profile


def extract_address(text: str) -> Optional[str]:
    """Extract address from text (helper function)."""
    # Solana address pattern
    solana_pattern = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")
    # EVM address pattern
    evm_pattern = re.compile(r"0x[a-fA-F0-9]{40}")
    
    # Try EVM first (more specific)
    evm_match = evm_pattern.search(text)
    if evm_match:
        return evm_match.group(0)
    
    # Try Solana
    solana_match = solana_pattern.search(text)
    if solana_match:
        return solana_match.group(0)
    
    return None


logger = logging.getLogger(__name__)


async def wallet_handler(update: Update, context: ContextTypes.DEFAULT_TYPE, loading_msg=None) -> None:
    """
    Handle wallet address analysis.
    
    Usage: /wallet <address> or paste wallet address
    
    Args:
        loading_msg: Optional existing loading message to update
    """
    message = update.effective_message or update.message
    if not message:
        return
    
    # Get address from command args or message text
    if context.args and len(context.args) > 0:
        address = context.args[0].strip()
    elif message.text:
        # Try to extract address from text
        address = extract_address(message.text)
        if not address:
            # Fallback: use text as-is (might be just the address)
            address = message.text.strip()
    else:
        if not loading_msg:
            await message.reply_text(
                "👤 <b>Wallet Research</b>\n\n"
                "Send a wallet address to analyze:\n"
                "<code>/wallet &lt;address&gt;</code>\n\n"
                "Or just paste a wallet address.",
                parse_mode="HTML",
            )
        return
    
    # Validate address format (Solana for now)
    if not _is_valid_solana_address(address):
        error_text = "❌ Invalid Solana wallet address.\n\nPlease provide a valid Solana address (32-44 base58 characters)."
        if loading_msg:
            await loading_msg.edit_text(error_text)
        else:
            await message.reply_text(error_text)
        return
    
    # Get services
    wallet_service: Optional[WalletForensicsService] = context.bot_data.get("wallet_service")
    
    if not wallet_service:
        error_text = "❌ Wallet forensics service not available.\n\nHelius API key required for wallet analysis."
        if loading_msg:
            await loading_msg.edit_text(error_text)
        else:
            await message.reply_text(error_text)
        return
    
    # Create or update loading message
    if not loading_msg:
        loading_msg = await message.reply_text(
            f"👤 <b>Wallet Research</b>\n"
            f"<code>{address[:8]}...{address[-4:]}</code>\n\n"
            f"⏳ Analyzing wallet...\n"
            f"├ Fetching transactions\n"
            f"├ Calculating PnL\n"
            f"└ Tracing funding sources",
            parse_mode="HTML",
        )
    else:
        await loading_msg.edit_text(
            f"👤 <b>Wallet Research</b>\n"
            f"<code>{address[:8]}...{address[-4:]}</code>\n\n"
            f"⏳ Analyzing wallet...\n"
            f"├ Fetching transactions\n"
            f"├ Calculating PnL\n"
            f"└ Tracing funding sources",
            parse_mode="HTML",
        )
    
    try:
        # Update progress: Fetching transactions
        await loading_msg.edit_text(
            f"👤 <b>Wallet Research</b>\n"
            f"<code>{address[:8]}...{address[-4:]}</code>\n\n"
            f"⏳ Analyzing wallet...\n"
            f"✅ Fetching transactions\n"
            f"├ Calculating PnL\n"
            f"└ Tracing funding sources",
            parse_mode="HTML",
        )
        
        # Analyze wallet
        profile = await wallet_service.analyze_wallet(
            wallet_address=address,
            chain="solana",
            max_trades=50,
        )
        
        # Format and send results
        text = format_wallet_profile(profile)
        keyboard = _get_wallet_keyboard(address)
        
        await loading_msg.edit_text(
            text,
            parse_mode="HTML",
            reply_markup=keyboard,
            disable_web_page_preview=True,
        )
        
    except Exception as e:
        logger.error(f"Wallet analysis failed: {e}", exc_info=True)
        error_msg = f"❌ Failed to analyze wallet.\n\nError: {str(e)[:200]}"
        if "get_token_accounts_by_owner" in str(e) or "get_signatures_for_address" in str(e):
            error_msg += "\n\n💡 Make sure Helius API key is valid and has RPC access."
        await loading_msg.edit_text(error_msg)


def _is_valid_solana_address(address: str) -> bool:
    """Check if address is valid Solana format."""
    import re
    pattern = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
    return bool(pattern.match(address.strip()))


def _get_wallet_keyboard(address: str) -> InlineKeyboardMarkup:
    """Build keyboard for wallet view."""
    solscan_url = f"https://solscan.io/account/{address}"
    birdeye_url = f"https://birdeye.so/profile/{address}"
    
    keyboard = [
        [
            InlineKeyboardButton("🔍 Solscan", url=solscan_url),
            InlineKeyboardButton("🦅 Birdeye", url=birdeye_url),
        ],
        [
            InlineKeyboardButton("📊 Copy Trade", callback_data=f"copy_trade:{address}"),
            InlineKeyboardButton("🔗 Trace Funding", callback_data=f"trace_funding:{address}"),
        ],
    ]
    
    return InlineKeyboardMarkup(keyboard)
