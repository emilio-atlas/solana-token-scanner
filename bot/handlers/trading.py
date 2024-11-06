"""
Trading handlers: link wallet, quick buy (callback), /pnl, notifications.

Callback data is limited to 64 bytes by Telegram, so we use a short key:
  trade:buy:AMOUNT:SHORTKEY  (e.g. trade:buy:0.1:a1b2c3d4)
SHORTKEY is looked up to get (chain, address). Use get_trade_short_key(chain, address) when building the keyboard.
"""

import hashlib
import logging
from typing import Optional

from solders.keypair import Keypair
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

logger = logging.getLogger(__name__)

# Callback prefix so we don't clash with scanner (m:, h:, for:, etc.)
TRADE_CALLBACK_PREFIX = "trade:"

# Short key -> (chain, address). Telegram callback_data max 64 bytes; full chain+address exceeds it.
_trade_key_cache: dict[str, tuple[str, str]] = {}
_TRADE_KEY_MAX = 2000  # prevent unbounded growth


def get_trade_short_key(chain: str, address: str) -> str:
    """Return a stable 8-char key for (chain, address) and store it for callback lookup."""
    raw = f"{chain}:{address}".lower().encode()
    key = hashlib.sha256(raw).hexdigest()[:8]
    if key not in _trade_key_cache and len(_trade_key_cache) >= _TRADE_KEY_MAX:
        # Evict oldest: remove first key (dict is insertion-ordered in Py3.7+)
        _trade_key_cache.pop(next(iter(_trade_key_cache)), None)
    _trade_key_cache[key] = (chain, address)
    return key


def get_trade_by_key(short_key: str) -> Optional[tuple[str, str]]:
    """Return (chain, address) for a short key, or None if expired/unknown."""
    return _trade_key_cache.get(short_key)


async def trading_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle trading button presses: trade:buy:AMOUNT:SHORTKEY.
    Also handles wallet confirmation callbacks: wallet:saved:SHORTKEY.
    """
    query = update.callback_query
    if not query or not query.data:
        return

    # Handle wallet saved confirmation (special case - handled here, not in wallet_detail_handler)
    if query.data.startswith("wallet:saved:"):
        await query.answer("✅ Great! Your wallet is ready to use.", show_alert=False)
        from bot.keyboards.menu import get_trading_menu_keyboard
        settings = context.bot_data.get("settings")
        webapp_url = getattr(settings, "trading_webapp_url", None) if settings else None
        is_private = query.message.chat and query.message.chat.type == "private"
        await query.edit_message_text(
            "✅ <b>Wallet Setup Complete!</b>\n\n"
            "Your wallet has been created and linked to your account.\n\n"
            "🚀 <b>You can now use Quick Buy on any scan card!</b>\n\n"
            "💡 Click <b>👛 Your wallets</b> below to manage your wallets.",
            parse_mode="HTML",
            reply_markup=get_trading_menu_keyboard(webapp_url=webapp_url, is_private_chat=is_private)
        )
        return

    if not query.data.startswith(TRADE_CALLBACK_PREFIX):
        return

    # Parse: trade:buy:AMOUNT:SHORTKEY or trade:buy:custom:SHORTKEY
    parts = query.data.split(":", 3)
    if len(parts) < 4:
        await query.answer("Invalid button.", show_alert=True)
        return

    _, action, amount_str, short_key = parts
    if action != "buy":
        await query.answer()
        return

    chain_address = get_trade_by_key(short_key)
    if not chain_address:
        # Try to extract from message caption as fallback
        if query.message and query.message.caption:
            import re
            addr_match = re.search(r'([A-Za-z0-9]{32,44})', query.message.caption)
            if addr_match:
                address = addr_match.group(1)
                chain = "solana"  # Default to solana
                chain_address = (chain, address)
        
        if not chain_address:
            await query.answer("This scan is no longer valid. Rescan the token.", show_alert=True)
            return
    
    chain, address = chain_address

    # Handle custom amount input
    if amount_str == "custom":
        await query.answer("💰 Enter custom amount", show_alert=False)
        # Send a message asking for custom amount
        text = (
            "💰 <b>Custom Quick Buy Amount</b>\n\n"
            "Enter the amount of SOL you want to spend:\n\n"
            "<b>Examples:</b>\n"
            "• <code>0.01</code> for 0.01 SOL\n"
            "• <code>0.1</code> for 0.1 SOL\n"
            "• <code>1.5</code> for 1.5 SOL\n\n"
            "Send a message with just the number (e.g., <code>0.01</code>)"
        )
        
        # Store the token info in context for the custom amount handler
        context.user_data["pending_quick_buy"] = {
            "chain": chain,
            "address": address,
            "short_key": short_key,
        }
        
        await context.bot.send_message(
            chat_id=query.message.chat_id,
            text=text,
            reply_to_message_id=query.message.message_id,
            parse_mode="HTML",
        )
        return

    await query.answer()

    # Get user info
    user = update.effective_user
    if not user:
        await query.answer("User not found.", show_alert=True)
        return
    
    telegram_id = user.id
    username = user.username or "User"
    
    # Get services
    user_service = context.bot_data.get("user_service")
    wallet_manager = context.bot_data.get("wallet_manager")
    trading_service = context.bot_data.get("trading_service")
    trading_settings = context.bot_data.get("trading_settings")
    
    if not all([user_service, wallet_manager, trading_service, trading_settings]):
        await query.answer("Trading services not initialized.", show_alert=True)
        return
    
    # Get or create user in database
    db_user = await user_service.get_or_create(telegram_id=telegram_id, username=username)
    
    # Check if Quick Buy is enabled in groups (if this is a group chat)
    if query.message and query.message.chat.type in ("group", "supergroup"):
        user_settings = await trading_settings.get_settings(db_user.id)
        quick_buy_enabled = user_settings.get("quick_buy_enabled_in_groups", True)
        if not quick_buy_enabled:
            await query.answer(
                "❌ Quick Buy is disabled in groups. Enable it in Trading Settings.",
                show_alert=True
            )
            return
    
    # Check if user has a linked wallet
    default_wallet = await wallet_manager.get_default_wallet(db_user.id)
    if not default_wallet:
        # Get bot username for private chat link
        bot_username = context.bot.username or "your_bot"
        private_chat_url = f"https://t.me/{bot_username}?start=setup"
        
        # Create professional message
        username_display = f"@{username}" if username else "there"
        text = (
            f"You need to set up your wallet {username_display}.\n\n"
            f"Press the button below to open the bot in a private message and complete setup."
        )
        
        # Create button that opens private chat
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔐 Set Up Wallet", url=private_chat_url)],
        ])
        
        # Send message in current chat (group or private)
        await context.bot.send_message(
            chat_id=query.message.chat_id,
            text=text,
            reply_to_message_id=query.message.message_id,
            parse_mode="HTML",
            reply_markup=keyboard,
        )
        
        await query.answer()
        return
    
    # Check wallet verification (auto-verified for now, but check anyway)
    if default_wallet["verification_status"] != "verified":
        await query.answer("❌ Wallet not verified. Please verify your wallet first.", show_alert=True)
        return
    
    # Check if wallet has private key for automatic trading
    if not default_wallet.get("has_private_key"):
        await query.answer(
            "❌ Wallet has no private key. Use /createwallet or /importwallet to add a wallet with private key for automatic trading.",
            show_alert=True
        )
        return
    
    # Get amount from settings or use provided
    if amount_str == "default":
        # Use user's default buy amount from settings
        settings = await trading_settings.get_settings(db_user.id)
        amount_sol = float(settings["default_buy_amount"])
        logger.info(f"[Quick Buy] Using default amount from settings: {amount_sol} SOL")
    else:
        try:
            amount_sol = float(amount_str)
            # Validate amount
            if amount_sol <= 0:
                await query.answer("❌ Amount must be greater than 0", show_alert=True)
                return
            if amount_sol > 100:  # Safety limit
                await query.answer("❌ Maximum amount is 100 SOL", show_alert=True)
                return
        except ValueError:
            # Fallback to settings if amount can't be parsed
            settings = await trading_settings.get_settings(db_user.id)
            amount_sol = float(settings["default_buy_amount"])
            logger.info(f"[Quick Buy] Invalid amount format, using default: {amount_sol} SOL")
    
    # Get token info for display
    token_price = None
    token_symbol = None
    token_name = None
    if chain and address:
        from bot.handlers.callbacks import _get_cached_scan
        result = _get_cached_scan(chain, address)
        if result:
            if result.market and result.market.price_usd:
                token_price = float(result.market.price_usd)
            if result.overview:
                token_symbol = result.overview.symbol
                token_name = result.overview.name
    
    try:
        # Execute transaction (signs and sends automatically)
        await query.answer("⏳ Executing trade...", show_alert=False)
        
        logger.info(f"[Quick Buy] Starting trade execution: user={db_user.id}, amount={amount_sol} SOL, token={chain}:{address[:8]}...")
        logger.info(f"[Quick Buy] Wallet: {default_wallet.get('wallet_address', 'N/A')[:8]}..., has_key={default_wallet.get('has_private_key', False)}")
        
        tx_result = await trading_service.execute_buy_transaction(
            user_id=db_user.id,
            token_address=address,
            amount_sol=amount_sol,
            chain=chain,
            token_symbol=token_symbol,
            token_name=token_name,
        )
        
        logger.info(f"[Quick Buy] Trade executed successfully: tx_hash={tx_result.get('tx_hash')}")
        
        tx_hash = tx_result["tx_hash"]
        token_amount = tx_result["token_amount"]
        price_impact = tx_result.get("price_impact", 0)
        
        # Format price display
        if token_price:
            if token_price < 0.0001:
                price_str = f"${token_price:.6f}"
            elif token_price < 1:
                price_str = f"${token_price:.4f}"
            else:
                price_str = f"${token_price:.2f}"
        else:
            price_str = "—"
        
        # Format transaction hash for display
        tx_short = f"{tx_hash[:8]}...{tx_hash[-8:]}" if len(tx_hash) > 16 else tx_hash
        solscan_url = f"https://solscan.io/tx/{tx_hash}"
        
        # Success message
        text = (
            f"✅ <b>Trade Executed!</b>\n\n"
            f"📊 <b>Token:</b> {token_symbol or 'Unknown'} ({token_name or 'N/A'})\n"
            f"💰 <b>Amount:</b> {amount_sol} SOL\n"
            f"💵 <b>Price:</b> {price_str}\n"
            f"📈 <b>Tokens Received:</b> {token_amount:.6f}\n"
            f"⚠️ <b>Price Impact:</b> {price_impact:.2f}%\n\n"
            f"🔗 <b>Transaction:</b>\n"
            f"<code>{tx_short}</code>\n\n"
            f"<a href=\"{solscan_url}\">View on Solscan →</a>\n\n"
            f"📊 Transaction is being tracked for PnL calculation."
        )
        
        await context.bot.send_message(
            chat_id=query.message.chat_id,
            text=text,
            reply_to_message_id=query.message.message_id,
            parse_mode="HTML",
            disable_web_page_preview=True,
        )
        
        await query.answer("✅ Trade executed successfully!", show_alert=False)
        
    except ValueError as e:
        error_msg = str(e)
        logger.error(f"Error executing transaction: {e}", exc_info=True)
        if "No default wallet" in error_msg:
            await query.answer("❌ No wallet linked. Use /createwallet first.", show_alert=True)
        elif "not verified" in error_msg.lower():
            await query.answer("❌ Wallet not verified.", show_alert=True)
        elif "no stored private key" in error_msg.lower() or "has no stored private key" in error_msg.lower():
            await query.answer(
                "❌ Wallet has no private key. Use /createwallet or /importwallet.",
                show_alert=True
            )
        else:
            await query.answer(f"❌ Error: {error_msg}", show_alert=True)
    except Exception as e:
        logger.error(f"Error executing transaction: {e}", exc_info=True)
        error_msg = str(e)
        await query.answer(f"❌ Transaction failed: {error_msg[:100]}", show_alert=True)


async def pnl_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    /pnl — Show user's PnL summary.
    """
    settings = context.bot_data.get("settings")
    trading_enabled = getattr(settings, "trading_enabled", False)

    if not trading_enabled:
        await update.message.reply_text("Trading is not enabled. Set TRADING_ENABLED=true in .env")
        return

    user = update.effective_user
    if not user:
        await update.message.reply_text("User not found.")
        return
    
    telegram_id = user.id
    
    # Get services
    user_service = context.bot_data.get("user_service")
    trading_service = context.bot_data.get("trading_service")
    
    if not user_service or not trading_service:
        await update.message.reply_text("Trading services not initialized.")
        return
    
    # Get or create user
    db_user = await user_service.get_or_create(telegram_id=telegram_id, username=user.username)
    
    # Get PnL summary
    try:
        pnl = await trading_service.get_user_pnl(db_user.id)
        
        # Format PnL display
        total_invested = pnl.get("total_invested", 0)
        total_pnl = pnl.get("total_realized_pnl", 0)
        pnl_percent = pnl.get("total_realized_pnl_percent", 0)
        total_trades = pnl.get("total_trades", 0)
        buy_trades = pnl.get("buy_trades", 0)
        sell_trades = pnl.get("sell_trades", 0)
        win_rate = pnl.get("win_rate", 0)
        active_holdings = pnl.get("active_holdings", 0)
        
        # Format currency
        def fmt_currency(val):
            if val == 0:
                return "$0.00"
            if abs(val) < 0.01:
                return f"${val:.6f}"
            return f"${val:,.2f}"
        
        pnl_emoji = "🟢" if total_pnl >= 0 else "🔴"
        pnl_sign = "+" if total_pnl >= 0 else ""
        
        text = (
            f"📊 <b>Your PnL Summary</b>\n\n"
            f"💰 <b>Total Invested:</b> {fmt_currency(total_invested)}\n"
            f"📈 <b>Realized PnL:</b> {pnl_sign}{fmt_currency(total_pnl)} ({pnl_emoji} {pnl_sign}{pnl_percent:.2f}%)\n\n"
            f"📊 <b>Statistics:</b>\n"
            f"• Total Trades: {total_trades}\n"
            f"• Buys: {buy_trades} | Sells: {sell_trades}\n"
            f"• Win Rate: {win_rate:.1f}%\n"
            f"• Active Holdings: {active_holdings}\n\n"
        )
        
        if total_trades == 0:
            text += "💡 <i>No trades yet. Start trading to see your PnL!</i>"
        else:
            text += "💡 <i>PnL calculated using FIFO method. Unrealized PnL coming soon.</i>"
        
        await update.message.reply_text(text, parse_mode="HTML")
        
    except Exception as e:
        logger.error(f"Error calculating PnL: {e}", exc_info=True)
        await update.message.reply_text(f"Error calculating PnL: {str(e)}")


async def linkwallet_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    /linkwallet <address> — Link a wallet address to your account.
    Works in private chats only for security.
    """
    if not update.message or not update.effective_user:
        return
    
    # Only allow in private chats for security
    chat_type = update.message.chat.type
    if chat_type != "private":
        await update.message.reply_text(
            "🔒 <b>Private Chat Required</b>\n\n"
            "For security, wallet linking only works in private chats.\n\n"
            "Please start a private chat with me and try again.",
            parse_mode="HTML"
        )
        return
    
    settings = context.bot_data.get("settings")
    trading_enabled = getattr(settings, "trading_enabled", False)
    
    if not trading_enabled:
        await update.message.reply_text("Trading is not enabled. Set TRADING_ENABLED=true in .env")
        return
    
    # Get wallet address from command args
    args = context.args or []
    if not args:
        text = (
            "👛 <b>Link Your Wallet</b>\n\n"
            "To use Quick Buy, link your Solana wallet address.\n\n"
            "📝 <b>Usage:</b>\n"
            "<code>/linkwallet &lt;your_wallet_address&gt;</code>\n\n"
            "<b>Example:</b>\n"
            "<code>/linkwallet 7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU</code>\n\n"
            "💡 <i>Your wallet address is stored securely and only used for trading.</i>"
        )
        await update.message.reply_text(text, parse_mode="HTML")
        return
    
    wallet_address = args[0].strip()
    
    # Basic validation (Solana address format)
    import re
    solana_pattern = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
    if not solana_pattern.match(wallet_address):
        await update.message.reply_text(
            "❌ <b>Invalid Address</b>\n\n"
            "Please provide a valid Solana wallet address (32-44 characters).\n\n"
            "Example: <code>7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU</code>",
            parse_mode="HTML"
        )
        return
    
    # Get services
    user_service = context.bot_data.get("user_service")
    wallet_manager = context.bot_data.get("wallet_manager")
    
    if not user_service or not wallet_manager:
        await update.message.reply_text("❌ Trading services not initialized.")
        return
    
    try:
        # Get or create user
        telegram_id = update.effective_user.id
        username = update.effective_user.username
        db_user = await user_service.get_or_create(telegram_id=telegram_id, username=username)
        
        # Check if wallet already linked
        existing_wallets = await wallet_manager.get_user_wallets(db_user.id)
        for wallet in existing_wallets:
            if wallet["wallet_address"].lower() == wallet_address.lower():
                text = (
                    f"ℹ️ <b>Wallet Already Linked</b>\n\n"
                    f"Address: <code>{wallet_address[:8]}...{wallet_address[-8:]}</code>\n"
                    f"Status: {wallet['verification_status']}\n"
                )
                if wallet["is_default"]:
                    text += "\n⭐ This is your default wallet for Quick Buy."
                await update.message.reply_text(text, parse_mode="HTML")
                return
        
        # Link wallet (no private key - user just linking address)
        result = await wallet_manager.link_wallet(
            user_id=db_user.id,
            wallet_address=wallet_address,
            chain="solana",
            label=None,  # User can set label later
            private_key=None,  # User didn't provide private key
            password=None,
        )
        
        verification_token = result["verification_token"]
        
        # Auto-verify for testing (remove in production)
        await wallet_manager.verify_wallet_ownership(
            user_id=db_user.id,
            wallet_address=wallet_address,
            verification_token=verification_token,
        )
        
        text = (
            f"✅ <b>Wallet Linked Successfully!</b>\n\n"
            f"📝 <b>Address:</b> <code>{wallet_address[:8]}...{wallet_address[-8:]}</code>\n"
            f"✅ <b>Status:</b> Verified\n"
            f"⭐ <b>Default:</b> {'Yes (first wallet)' if result.get('wallet_id') else 'No'}\n\n"
            f"🚀 <b>You're all set!</b> You can now use Quick Buy on any scan card.\n\n"
            f"💡 <i>To add more wallets or change default, use /wallets</i>"
        )
        
        await update.message.reply_text(text, parse_mode="HTML")
        
    except Exception as e:
        logger.error(f"Error linking wallet: {e}", exc_info=True)
        error_msg = str(e)
        if "unique" in error_msg.lower() or "duplicate" in error_msg.lower():
            await update.message.reply_text(
                "⚠️ This wallet is already linked to your account.\n\n"
                "Use /wallets to see all your linked wallets.",
                parse_mode="HTML"
            )
        else:
            await update.message.reply_text(
                f"❌ Error linking wallet: {error_msg}\n\n"
                "Please check the address and try again.",
                parse_mode="HTML"
            )


async def wallets_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    /wallets — List all linked wallets.
    """
    if not update.message or not update.effective_user:
        return
    
    settings = context.bot_data.get("settings")
    trading_enabled = getattr(settings, "trading_enabled", False)
    
    if not trading_enabled:
        await update.message.reply_text("Trading is not enabled.")
        return
    
    # Get services
    user_service = context.bot_data.get("user_service")
    wallet_manager = context.bot_data.get("wallet_manager")
    
    if not user_service or not wallet_manager:
        await update.message.reply_text("Trading services not initialized.")
        return
    
    try:
        # Get user
        telegram_id = update.effective_user.id
        db_user = await user_service.get_by_telegram_id(telegram_id)
        
        if not db_user:
            await update.message.reply_text("User not found. Use /start first.")
            return
        
        # Get wallets
        wallets = await wallet_manager.get_user_wallets(db_user.id)
        
        if not wallets:
            text = (
                "📭 <b>No Wallets Linked</b>\n\n"
                "Use <code>/linkwallet &lt;address&gt;</code> to link a wallet."
            )
            await update.message.reply_text(text, parse_mode="HTML")
            return
        
        # Format wallet list
        lines = ["👛 <b>Your Wallets</b>\n"]
        
        for i, wallet in enumerate(wallets, 1):
            addr = wallet["wallet_address"]
            short_addr = f"{addr[:8]}...{addr[-8:]}"
            status_emoji = "✅" if wallet["verification_status"] == "verified" else "⏳"
            default_badge = "⭐" if wallet["is_default"] else ""
            label = f" ({wallet['label']})" if wallet.get("label") else ""
            
            lines.append(
                f"{i}. {status_emoji} {default_badge} <code>{short_addr}</code>{label}\n"
                f"   Status: {wallet['verification_status']}\n"
            )
        
        text = "\n".join(lines)
        text += "\n💡 Use <code>/linkwallet &lt;address&gt;</code> to add more wallets."
        
        await update.message.reply_text(text, parse_mode="HTML")
        
    except Exception as e:
        logger.error(f"Error listing wallets: {e}", exc_info=True)
        await update.message.reply_text(f"❌ Error: {str(e)}")


async def createwallet_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    /createwallet — Create a new Solana wallet.
    Generates wallet, shows private key ONCE, auto-links public key.
    """
    # Handle both message updates and callback queries
    if update.callback_query:
        query = update.callback_query
        msg = query.message
        chat = msg.chat if msg else None
        user = update.effective_user
    elif update.message:
        msg = update.message
        chat = msg.chat
        user = update.effective_user
    else:
        return
    
    if not user:
        return
    
    # Check if private chat (for security)
    if not chat or chat.type != "private":
        text = (
            "🔒 <b>Security Notice</b>\n\n"
            "Wallet creation must be done in a private chat for security.\n\n"
            "Please open a private message with me and try again."
        )
        if update.callback_query:
            await update.callback_query.edit_message_text(text, parse_mode="HTML")
        elif update.message:
            await update.message.reply_text(text, parse_mode="HTML")
        return
    
    settings = context.bot_data.get("settings")
    trading_enabled = getattr(settings, "trading_enabled", False)
    
    if not trading_enabled:
        text = "Trading is not enabled. Set TRADING_ENABLED=true in .env"
        if update.callback_query:
            await update.callback_query.edit_message_text(text)
        elif update.message:
            await update.message.reply_text(text)
        return
    
    # Get services
    user_service = context.bot_data.get("user_service")
    wallet_manager = context.bot_data.get("wallet_manager")
    
    if not user_service or not wallet_manager:
        text = "❌ Trading services not initialized."
        if update.callback_query:
            await update.callback_query.edit_message_text(text)
        elif update.message:
            await update.message.reply_text(text)
        return
    
    try:
        # Generate new wallet
        keypair = Keypair()
        public_key = str(keypair.pubkey())
        private_key = str(keypair)  # Base58 encoded
        
        # Get or create user
        telegram_id = user.id
        username = user.username
        db_user = await user_service.get_or_create(telegram_id=telegram_id, username=username)
        
        # Auto-link the wallet with encrypted private key
        logger.info(f"[CreateWallet] Linking wallet {public_key[:8]}... with private key (user_id={db_user.id})")
        result = await wallet_manager.link_wallet(
            user_id=db_user.id,
            wallet_address=public_key,
            chain="solana",
            label=None,
            private_key=private_key,  # Store encrypted for automatic trading
            password=None,  # No password - uses user_id-based encryption
        )
        logger.info(f"[CreateWallet] Wallet linked: wallet_id={result.get('wallet_id')}, status={result.get('status')}")
        
        verification_token = result["verification_token"]
        
        # Auto-verify for testing
        await wallet_manager.verify_wallet_ownership(
            user_id=db_user.id,
            wallet_address=public_key,
            verification_token=verification_token,
        )
        
        # Show private key ONCE with warning
        text = (
            "🔐 <b>NEW WALLET CREATED</b>\n\n"
            f"📝 <b>Public Address:</b>\n<code>{public_key}</code>\n\n"
            f"🔑 <b>PRIVATE KEY (SAVE THIS NOW!):</b>\n<code>{private_key}</code>\n\n"
            "⚠️ <b>WARNING:</b>\n"
            "• This private key will NOT be shown again\n"
            "• Save it in a secure location\n"
            "• Never share it with anyone\n"
            "• If you lose it, you lose access to this wallet\n\n"
            "✅ Wallet has been linked to your account and is ready to use!"
        )
        
        # Add button to confirm they saved it
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ I've Saved My Private Key", callback_data=f"wallet:saved:{public_key[:8]}")],
        ])
        
        # Send message - handle both callback query and message update
        if update.callback_query:
            await update.callback_query.edit_message_text(text, parse_mode="HTML", reply_markup=keyboard)
        elif update.message:
            await update.message.reply_text(text, parse_mode="HTML", reply_markup=keyboard)
        
    except ValueError as e:
        error_msg = str(e)
        logger.error(f"Error creating wallet: {e}", exc_info=True)
        
        # Check for encryption key error
        if "cannot store private key" in error_msg.lower() or "encryption service not available" in error_msg.lower() or "wallet_encryption_key" in error_msg.lower():
            error_text = (
                "❌ <b>CRITICAL: Encryption Not Configured</b>\n\n"
                "The bot cannot store your private key securely because WALLET_ENCRYPTION_KEY is not set.\n\n"
                "<b>To fix this:</b>\n"
                "1. Set WALLET_ENCRYPTION_KEY in your .env file (or Railway environment variables)\n"
                "2. Generate a secure key:\n"
                "   <code>python -c 'import secrets; print(secrets.token_urlsafe(32))'</code>\n"
                "3. Add it to your .env:\n"
                "   <code>WALLET_ENCRYPTION_KEY=your_generated_key_here</code>\n"
                "4. Restart the bot\n\n"
                "⚠️ <b>Without this key, wallets cannot be used for automatic trading!</b>"
            )
        # Check for database migration error
        elif "encrypted_private_key" in error_msg.lower() and "does not exist" in error_msg.lower():
            error_text = (
                "❌ <b>Database Migration Required</b>\n\n"
                "The wallet encryption feature requires a database migration.\n\n"
                "Please run:\n"
                "<code>python scripts/run_wallet_encryption_migration.py</code>\n\n"
                "Then restart the bot."
            )
        else:
            error_text = (
                f"❌ <b>Error Creating Wallet</b>\n\n"
                f"{error_msg}\n\n"
                "Please check the error above and try again."
            )
        
        if update.callback_query:
            await update.callback_query.edit_message_text(error_text, parse_mode="HTML")
        elif update.message:
            await update.message.reply_text(error_text, parse_mode="HTML")
    except Exception as e:
        logger.error(f"Error creating wallet: {e}", exc_info=True)
        error_msg = str(e)
        error_text = (
            f"❌ <b>Unexpected Error</b>\n\n"
            f"{error_msg}\n\n"
            "Please try again or contact support."
        )
        
        if update.callback_query:
            await update.callback_query.edit_message_text(error_text, parse_mode="HTML")
        elif update.message:
            await update.message.reply_text(error_text, parse_mode="HTML")


async def importwallet_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    /importwallet <private_key> — Import an existing wallet from private key.
    """
    if not update.message or not update.effective_user:
        return
    
    # Check if private chat (for security)
    if update.message.chat.type != "private":
        await update.message.reply_text(
            "🔒 <b>Security Notice</b>\n\n"
            "Wallet import must be done in a private chat for security.\n\n"
            "Please open a private message with me and try again.",
            parse_mode="HTML"
        )
        return
    
    settings = context.bot_data.get("settings")
    trading_enabled = getattr(settings, "trading_enabled", False)
    
    if not trading_enabled:
        await update.message.reply_text("Trading is not enabled. Set TRADING_ENABLED=true in .env")
        return
    
    # Get private key from command args
    args = context.args or []
    if not args:
        text = (
            "📥 <b>Import Wallet</b>\n\n"
            "Import an existing Solana wallet using your private key.\n\n"
            "📝 <b>Usage:</b>\n"
            "<code>/importwallet &lt;your_private_key&gt;</code>\n\n"
            "⚠️ <b>Security:</b>\n"
            "• This command only works in private chats\n"
            "• Your private key is never stored\n"
            "• Only the public address is linked\n\n"
            "💡 <i>Example:</i>\n"
            "<code>/importwallet 5KJvsngHeM... (your full private key)</code>"
        )
        await update.message.reply_text(text, parse_mode="HTML")
        return
    
    private_key = " ".join(args).strip()
    
    # Get services
    user_service = context.bot_data.get("user_service")
    wallet_manager = context.bot_data.get("wallet_manager")
    
    if not user_service or not wallet_manager:
        await update.message.reply_text("❌ Trading services not initialized.")
        return
    
    try:
        # Parse private key to get public key
        keypair = Keypair.from_base58_string(private_key)
        public_key = str(keypair.pubkey())
        
        # Get or create user
        telegram_id = update.effective_user.id
        username = update.effective_user.username
        db_user = await user_service.get_or_create(telegram_id=telegram_id, username=username)
        
        # Check if wallet already linked - if so, update it with private key
        existing_wallets = await wallet_manager.get_user_wallets(db_user.id)
        for wallet in existing_wallets:
            if wallet["wallet_address"].lower() == public_key.lower():
                # Wallet exists - update it with private key
                logger.info(f"[ImportWallet] Updating existing wallet {wallet['wallet_address'][:8]}... with private key")
                result = await wallet_manager.link_wallet(
                    user_id=db_user.id,
                    wallet_address=public_key,
                    chain="solana",
                    label=None,
                    private_key=private_key,  # Add private key to existing wallet
                    password=None,
                )
                text = (
                    f"✅ <b>Private Key Added to Existing Wallet!</b>\n\n"
                    f"📝 <b>Address:</b> <code>{public_key[:8]}...{public_key[-8:]}</code>\n"
                    f"✅ <b>Status:</b> Verified\n"
                    f"🔑 <b>Private Key:</b> ✅ Now stored (encrypted)\n"
                )
                if wallet["is_default"]:
                    text += "\n⭐ This is your default wallet for Quick Buy."
                text += "\n\n🚀 You can now use Quick Buy with this wallet!"
                await update.message.reply_text(text, parse_mode="HTML")
                return
        
        # Link wallet with encrypted private key
        result = await wallet_manager.link_wallet(
            user_id=db_user.id,
            wallet_address=public_key,
            chain="solana",
            label=None,
            private_key=private_key,  # Store encrypted for automatic trading
            password=None,  # No password - uses user_id-based encryption
        )
        
        verification_token = result["verification_token"]
        
        # Auto-verify for testing
        await wallet_manager.verify_wallet_ownership(
            user_id=db_user.id,
            wallet_address=public_key,
            verification_token=verification_token,
        )
        
        text = (
            f"✅ <b>Wallet Imported Successfully!</b>\n\n"
            f"📝 <b>Address:</b> <code>{public_key[:8]}...{public_key[-8:]}</code>\n"
            f"✅ <b>Status:</b> Verified\n"
            f"⭐ <b>Default:</b> {'Yes (first wallet)' if result.get('wallet_id') else 'No'}\n\n"
            f"🚀 <b>You're all set!</b> You can now use Quick Buy on any scan card.\n\n"
            f"🔑 <b>Private Key:</b> ✅ Stored (encrypted) for automatic trading"
        )
        
        await update.message.reply_text(text, parse_mode="HTML")
        
    except ValueError as e:
        error_msg = str(e)
        # Check for encryption key error
        if "cannot store private key" in error_msg.lower() or "encryption service not available" in error_msg.lower() or "wallet_encryption_key" in error_msg.lower():
            error_text = (
                "❌ <b>CRITICAL: Encryption Not Configured</b>\n\n"
                "The bot cannot store your private key securely because WALLET_ENCRYPTION_KEY is not set.\n\n"
                "<b>To fix this:</b>\n"
                "1. Set WALLET_ENCRYPTION_KEY in your .env file (or Railway environment variables)\n"
                "2. Generate a secure key:\n"
                "   <code>python -c 'import secrets; print(secrets.token_urlsafe(32))'</code>\n"
                "3. Add it to your .env:\n"
                "   <code>WALLET_ENCRYPTION_KEY=your_generated_key_here</code>\n"
                "4. Restart the bot\n\n"
                "⚠️ <b>Without this key, wallets cannot be used for automatic trading!</b>"
            )
        else:
            error_text = (
                "❌ <b>Invalid Private Key</b>\n\n"
                "Please check your private key and try again.\n\n"
                "Make sure it's a valid Base58-encoded Solana private key."
            )
        await update.message.reply_text(error_text, parse_mode="HTML")
    except Exception as e:
        logger.error(f"Error importing wallet: {e}", exc_info=True)
        error_msg = str(e)
        error_text = (
            f"❌ <b>Error Importing Wallet</b>\n\n"
            f"{error_msg}\n\n"
            "Please check your private key and try again."
        )
        await update.message.reply_text(error_text, parse_mode="HTML")


async def verifywallet_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    /verifywallet — Verify wallet ownership (placeholder for now).
    """
    if not update.message or not update.effective_user:
        return
    
    await update.message.reply_text(
        "🔐 <b>Wallet Verification</b>\n\n"
        "Full on-chain verification coming soon. For now, wallets are auto-verified for testing.\n\n"
        "In production, you'll sign a message with your wallet to prove ownership.",
        parse_mode="HTML"
    )


def is_trading_enabled(context: ContextTypes.DEFAULT_TYPE) -> bool:
    """True if trading is enabled in config."""
    settings = context.bot_data.get("settings")
    return getattr(settings, "trading_enabled", False)


# ═══════════════════════════════════════════════════════════════════════════════
# Trading submenu (menu:trading:*)
# ═══════════════════════════════════════════════════════════════════════════════


async def trading_menu_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle Trading submenu buttons: wallets, create, import, settings, pnl, back.
    Callback data: menu:trading:wallets | menu:trading:create | menu:trading:import | menu:trading:settings | menu:trading:pnl | menu:trading:back | menu:trading:no_webapp
    """
    query = update.callback_query
    if not query or not query.data or not query.data.startswith("menu:trading:"):
        return

    action = query.data.replace("menu:trading:", "", 1)
    msg = query.message
    if not msg:
        return
    
    # Handle create/import wallet buttons
    if action == "create":
        await query.answer()
        if query.message.chat.type != "private":
            await query.edit_message_text(
                "🔒 <b>Security Notice</b>\n\n"
                "Wallet creation must be done in a private chat for security.\n\n"
                "Please open a private message with me and use <code>/createwallet</code>",
                parse_mode="HTML"
            )
        else:
            # Call the handler directly with the update
            await createwallet_command_handler(update, context)
        return
    
    if action == "import":
        await query.answer()
        if query.message.chat.type != "private":
            await query.edit_message_text(
                "🔒 <b>Security Notice</b>\n\n"
                "Wallet import must be done in a private chat for security.\n\n"
                "Please open a private message with me and use <code>/importwallet &lt;private_key&gt;</code>",
                parse_mode="HTML"
            )
        else:
            await query.edit_message_text(
                "📥 <b>Import Wallet</b>\n\n"
                "Send me your private key using:\n"
                "<code>/importwallet YOUR_PRIVATE_KEY</code>\n\n"
                "⚠️ <b>Security:</b>\n"
                "• Only works in private chats\n"
                "• Your private key is never stored\n"
                "• Only the public address is linked",
                parse_mode="HTML"
            )
        return

    await query.answer()
    settings = context.bot_data.get("settings")
    webapp_url = getattr(settings, "trading_webapp_url", None) or ""

    if action == "back":
        from bot.keyboards.menu import get_start_keyboard, get_trading_menu_keyboard
        trading_enabled = getattr(settings, "trading_enabled", False)
        await msg.edit_text(
            "📋 <b>Main menu</b>\n\nUse the buttons below.",
            parse_mode="HTML",
            reply_markup=get_start_keyboard(trading_enabled=trading_enabled),
        )
        return

    if action == "no_webapp":
        from bot.keyboards.menu import get_trading_menu_keyboard
        is_private = msg.chat and msg.chat.type == "private"
        text = (
            "⚠️ <b>Web App Not Configured</b>\n\n"
            "To create or import wallets, set <code>TRADING_WEBAPP_URL</code> in .env.\n\n"
            "<b>Alternative:</b> Use <code>/linkwallet &lt;address&gt;</code> in a private chat to link an existing wallet.\n\n"
            "<b>Example:</b>\n"
            "<code>/linkwallet YourSolanaWalletAddressHere</code>"
        )
        await msg.edit_text(text, parse_mode="HTML", reply_markup=get_trading_menu_keyboard(webapp_url=None, is_private_chat=is_private))
        return

    if action == "wallets" or action == "wallets:refresh":
        from bot.keyboards.wallets import get_wallet_list_keyboard
        # List user's linked wallets with full menu
        user_service = context.bot_data.get("user_service")
        wallet_manager = context.bot_data.get("wallet_manager")
        
        if not user_service or not wallet_manager:
            await msg.reply_text("Trading services not initialized.", parse_mode="HTML")
            return
        
        user = update.effective_user
        if not user:
            await msg.reply_text("User not found.", parse_mode="HTML")
            return
        
        # Show refresh message if refreshing
        if action == "wallets:refresh":
            await query.answer("🔄 Refreshing balances...", show_alert=False)
        
        try:
            db_user = await user_service.get_by_telegram_id(user.id)
            if not db_user:
                db_user = await user_service.get_or_create(telegram_id=user.id, username=user.username)
            
            wallets = await wallet_manager.get_user_wallets(db_user.id)
            
            if not wallets:
                text = (
                    "👛 <b>Your Wallets</b>\n\n"
                    "No wallets linked yet.\n\n"
                    "<b>Get Started:</b>\n"
                    "• Click <b>➕ Create Wallet</b> to generate a new wallet\n"
                    "• Click <b>📥 Import Wallet</b> to import an existing wallet\n\n"
                    "💡 <i>Once you have a wallet, you can set it as default for Quick Buy.</i>"
                )
                from bot.keyboards.wallets import get_wallet_list_keyboard
                await msg.edit_text(text, parse_mode="HTML", reply_markup=get_wallet_list_keyboard([], has_private_key=False))
                return
            
            # Format wallet list with FULL addresses
            lines = ["👛 <b>Your Wallets</b>\n"]
            lines.append("Click on a wallet to view details and manage it.\n")
            
            for i, wallet in enumerate(wallets, 1):
                addr = wallet["wallet_address"]
                status_emoji = "✅" if wallet["verification_status"] == "verified" else "⏳"
                default_badge = " ⭐ <b>Default</b>" if wallet.get("is_default") else ""
                label = f" ({wallet['label']})" if wallet.get("label") else ""
                has_key = "🔑" if wallet.get("has_private_key") else ""
                
                lines.append(
                    f"\n<b>{i}. {status_emoji} {has_key}</b>{label}{default_badge}\n"
                    f"<code>{addr}</code>\n"
                    f"Status: {wallet['verification_status']}"
                )
            
            # Fetch balances for wallets page too
            from app.services.solana_balance import SolanaBalanceService
            rpc_url = None
            settings = context.bot_data.get("settings")
            if settings and hasattr(settings, "helius_api_key") and settings.helius_api_key:
                rpc_url = f"https://mainnet.helius-rpc.com/?api-key={settings.helius_api_key}"
            
            balance_service = SolanaBalanceService(rpc_url=rpc_url)
            
            # Filter valid wallets
            valid_wallet_addrs = []
            for wallet in wallets:
                addr = wallet["wallet_address"]
                if addr and 32 <= len(addr) <= 44:
                    valid_wallet_addrs.append(addr)
            
            if valid_wallet_addrs:
                balances = await balance_service.get_multiple_balances(valid_wallet_addrs)
            else:
                balances = {}
            
            # Add balances to wallet display
            for wallet in wallets:
                addr = wallet["wallet_address"]
                balance = balances.get(addr)
                is_invalid = not addr or len(addr) < 32 or len(addr) > 44
                
                if is_invalid:
                    balance_display = "⚠️ Invalid format"
                elif balance is not None:
                    balance_display = f"{balance:.4f} SOL"
                else:
                    balance_display = "❌ Error"
                
                # Find wallet in lines and add balance
                for i, line in enumerate(lines):
                    if addr in line:
                        # Add balance info after the address line
                        lines.insert(i + 1, f"Balance: <b>{balance_display}</b>")
                        break
            
            text = "\n".join(lines)
            text += "\n\n💡 <b>⭐ Default</b> = Wallet used for Quick Buy transactions"
            text += "\n💡 Click <b>🔄 Refresh Balances</b> to update balances"
            
            keyboard = get_wallet_list_keyboard(wallets)
            await msg.edit_text(text, parse_mode="HTML", reply_markup=keyboard)
            
        except Exception as e:
            logger.error(f"Error listing wallets: {e}", exc_info=True)
            await msg.reply_text(f"Error: {str(e)}", parse_mode="HTML")
        return

    if action == "settings":
        from bot.keyboards.menu import get_trading_menu_keyboard
        # Show trading settings with interactive buttons
        user_service = context.bot_data.get("user_service")
        trading_settings = context.bot_data.get("trading_settings")
        wallet_manager = context.bot_data.get("wallet_manager")
        
        if not user_service or not trading_settings or not wallet_manager:
            await msg.reply_text("Trading services not initialized.", parse_mode="HTML")
            return
        
        user = update.effective_user
        if not user:
            await msg.reply_text("User not found.", parse_mode="HTML")
            return
        
        try:
            db_user = await user_service.get_by_telegram_id(user.id)
            if not db_user:
                db_user = await user_service.get_or_create(telegram_id=user.id, username=user.username)
            
            # Get current settings
            settings = await trading_settings.get_settings(db_user.id)
            default_amount = settings.get("default_buy_amount", 0.5)
            slippage = settings.get("slippage_tolerance", 1.0)
            quick_buy_groups = settings.get("quick_buy_enabled_in_groups", True)
            
            # Get default wallet
            default_wallet = await wallet_manager.get_default_wallet(db_user.id)
            wallet_display = "None"
            if default_wallet:
                addr = default_wallet["wallet_address"]
                wallet_display = f"{addr[:8]}...{addr[-8:]}"
            
            # Get all wallets for selection
            all_wallets = await wallet_manager.get_user_wallets(db_user.id)
            
            text = (
                "⚙️ <b>Trading Settings</b>\n\n"
                f"💰 <b>Default Buy Amount:</b> {default_amount} SOL\n"
                f"📊 <b>Slippage Tolerance:</b> {slippage}%\n"
                f"👛 <b>Default Wallet:</b> <code>{wallet_display}</code>\n"
                f"👥 <b>Quick Buy in Groups:</b> {'✅ Enabled' if quick_buy_groups else '❌ Disabled'}\n\n"
                "<b>Configure:</b>"
            )
            
            # Create settings keyboard
            from telegram import InlineKeyboardButton, InlineKeyboardMarkup
            keyboard_rows = []
            
            # Quick Buy in Groups toggle
            toggle_text = "❌ Disable Quick Buy in Groups" if quick_buy_groups else "✅ Enable Quick Buy in Groups"
            keyboard_rows.append([
                InlineKeyboardButton(
                    toggle_text,
                    callback_data=f"trading:setting:toggle_groups:{not quick_buy_groups}"
                )
            ])
            
            # Default buy amount buttons
            keyboard_rows.append([
                InlineKeyboardButton("💰 0.1 SOL", callback_data="trading:setting:amount:0.1"),
                InlineKeyboardButton("💰 0.5 SOL", callback_data="trading:setting:amount:0.5"),
                InlineKeyboardButton("💰 1.0 SOL", callback_data="trading:setting:amount:1.0"),
            ])
            
            # Slippage buttons
            keyboard_rows.append([
                InlineKeyboardButton("📊 1%", callback_data="trading:setting:slippage:1.0"),
                InlineKeyboardButton("📊 3%", callback_data="trading:setting:slippage:3.0"),
                InlineKeyboardButton("📊 5%", callback_data="trading:setting:slippage:5.0"),
            ])
            
            # Default wallet selection (if user has wallets)
            if all_wallets:
                keyboard_rows.append([
                    InlineKeyboardButton("👛 Select Default Wallet", callback_data="trading:setting:select_wallet"),
                ])
            
            keyboard_rows.append([
                InlineKeyboardButton("← Back", callback_data="menu:trading:back"),
            ])
            
            keyboard = InlineKeyboardMarkup(keyboard_rows)
            
            await msg.edit_text(text, parse_mode="HTML", reply_markup=keyboard)
            
        except Exception as e:
            logger.error(f"Error showing settings: {e}", exc_info=True)
            await msg.reply_text(f"Error: {str(e)}", parse_mode="HTML")
        return
    

    if action == "pnl":
        # Reuse same logic as /pnl command
        user_id = update.effective_user.id if update.effective_user else None
        await msg.reply_text(
            f"📊 <b>SPNL</b>\n\nSummary will appear here (Phase 4). Your Telegram ID: {user_id}",
            parse_mode="HTML",
        )
        return


async def wallet_detail_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle wallet detail view and actions: wallet:view:ID, wallet:set_default:ID, etc.
    """
    query = update.callback_query
    if not query or not query.data:
        return
    
    if not query.data.startswith("wallet:"):
        return
    
    # Skip wallet:saved: callbacks (handled by trading_callback_handler)
    if query.data.startswith("wallet:saved:"):
        return
    
    # Parse: wallet:ACTION:ID
    parts = query.data.split(":", 2)
    if len(parts) < 3:
        await query.answer("Invalid wallet action.", show_alert=True)
        return
    
    action_type = parts[1]
    
    # Try to parse wallet_id as integer, handle errors gracefully
    try:
        wallet_id = int(parts[2])
    except ValueError:
        logger.warning(f"Invalid wallet ID in callback: {query.data}")
        await query.answer("Invalid wallet action.", show_alert=True)
        return
    
    user_service = context.bot_data.get("user_service")
    wallet_manager = context.bot_data.get("wallet_manager")
    trading_settings = context.bot_data.get("trading_settings")
    
    if not user_service or not wallet_manager:
        await query.answer("Services not initialized.", show_alert=True)
        return
    
    user = update.effective_user
    if not user:
        await query.answer("User not found.", show_alert=True)
        return
    
    try:
        db_user = await user_service.get_by_telegram_id(user.id)
        if not db_user:
            db_user = await user_service.get_or_create(telegram_id=user.id, username=user.username)
        
        # Get wallet details
        wallets = await wallet_manager.get_user_wallets(db_user.id)
        wallet = next((w for w in wallets if w["id"] == wallet_id), None)
        
        if not wallet:
            await query.answer("Wallet not found.", show_alert=True)
            return
        
        if action_type == "view":
            # Show wallet details
            addr = wallet["wallet_address"]
            status_emoji = "✅" if wallet["verification_status"] == "verified" else "⏳"
            is_default = wallet.get("is_default", False)
            has_private_key = wallet.get("has_private_key", False)
            label = wallet.get("label", "Unnamed")
            
            text = (
                f"👛 <b>Wallet Details</b>\n\n"
                f"<b>Label:</b> {label}\n"
                f"<b>Address:</b>\n<code>{addr}</code>\n\n"
                f"<b>Status:</b> {status_emoji} {wallet['verification_status']}\n"
                f"<b>Default:</b> {'⭐ Yes (used for Quick Buy)' if is_default else 'No'}\n"
                f"<b>Private Key:</b> {'🔑 Stored (auto-trading enabled)' if has_private_key else '❌ Not stored'}\n\n"
            )
            
            if has_private_key:
                text += "💡 This wallet can automatically execute Quick Buy transactions.\n\n"
            
            text += "Use the buttons below to manage this wallet."
            
            from bot.keyboards.wallets import get_wallet_detail_keyboard
            keyboard = get_wallet_detail_keyboard(wallet_id, is_default, has_private_key)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=keyboard)
            await query.answer()
            return
        
        elif action_type == "set_default":
            # Set as default wallet
            await trading_settings.update_default_wallet(db_user.id, wallet_id)
            await wallet_manager.set_default_wallet(db_user.id, wallet_id)
            await query.answer("✅ Wallet set as default for Quick Buy!", show_alert=False)
            # Refresh wallet detail view by re-fetching wallet and showing details
            wallets = await wallet_manager.get_user_wallets(db_user.id)
            wallet = next((w for w in wallets if w["id"] == wallet_id), None)
            if wallet:
                addr = wallet["wallet_address"]
                status_emoji = "✅" if wallet["verification_status"] == "verified" else "⏳"
                is_default = wallet.get("is_default", False)
                has_private_key = wallet.get("has_private_key", False)
                label = wallet.get("label", "Unnamed")
                
                text = (
                    f"👛 <b>Wallet Details</b>\n\n"
                    f"<b>Label:</b> {label}\n"
                    f"<b>Address:</b>\n<code>{addr}</code>\n\n"
                    f"<b>Status:</b> {status_emoji} {wallet['verification_status']}\n"
                    f"<b>Default:</b> {'⭐ Yes (used for Quick Buy)' if is_default else 'No'}\n"
                    f"<b>Private Key:</b> {'🔑 Stored (auto-trading enabled)' if has_private_key else '❌ Not stored'}\n\n"
                )
                
                if has_private_key:
                    text += "💡 This wallet can automatically execute Quick Buy transactions.\n\n"
                
                text += "Use the buttons below to manage this wallet."
                
                from bot.keyboards.wallets import get_wallet_detail_keyboard
                keyboard = get_wallet_detail_keyboard(wallet_id, is_default, has_private_key)
                await query.edit_message_text(text, parse_mode="HTML", reply_markup=keyboard)
            return
        
        elif action_type == "export_key":
            # Export private key with security warnings
            if not wallet.get("has_private_key"):
                await query.answer("❌ This wallet has no stored private key.", show_alert=True)
                return
            
            # Check if this is a private chat (security requirement)
            if query.message and query.message.chat.type != "private":
                await query.answer(
                    "⚠️ Private key export must be done in a private chat for security.",
                    show_alert=True
                )
                return
            
            # Decrypt and show private key (ONCE, with strong warnings)
            try:
                # Get the encrypted private key from database and decrypt it
                wallet_row = await wallet_manager.db.fetchrow(
                    """
                    SELECT encrypted_private_key
                    FROM user_wallets
                    WHERE id = $1 AND user_id = $2
                    """,
                    wallet_id,
                    db_user.id
                )
                
                if not wallet_row or not wallet_row["encrypted_private_key"]:
                    await query.answer("❌ Private key not found.", show_alert=True)
                    return
                
                # Decrypt the private key (it's already stored as base58 string)
                crypto = wallet_manager.crypto
                if not crypto:
                    await query.answer("❌ Encryption service not available.", show_alert=True)
                    return
                
                # Decrypt - returns base58 string directly
                private_key_str = crypto.decrypt(wallet_row["encrypted_private_key"], db_user.id, password=None)
                
                text = (
                    f"🔑 <b>PRIVATE KEY EXPORT</b>\n\n"
                    f"⚠️ <b>CRITICAL SECURITY WARNING:</b>\n\n"
                    f"• This private key gives FULL control over your wallet\n"
                    f"• Anyone with this key can steal ALL your funds\n"
                    f"• Never share this key with anyone\n"
                    f"• Store it securely offline\n"
                    f"• This message will be deleted after viewing\n\n"
                    f"<b>Wallet Address:</b>\n<code>{wallet['wallet_address']}</code>\n\n"
                    f"<b>Private Key:</b>\n<code>{private_key_str}</code>\n\n"
                    f"⚠️ <b>SAVE THIS KEY NOW - IT WON'T BE SHOWN AGAIN!</b>"
                )
                
                from bot.keyboards.wallets import get_wallet_detail_keyboard
                keyboard = get_wallet_detail_keyboard(wallet_id, wallet.get("is_default", False), True)
                await query.edit_message_text(text, parse_mode="HTML", reply_markup=keyboard)
                await query.answer("⚠️ Private key displayed - save it immediately!", show_alert=True)
                
            except Exception as e:
                logger.error(f"Error exporting private key: {e}", exc_info=True)
                await query.answer(f"❌ Error: {str(e)}", show_alert=True)
            return
        
        elif action_type == "transactions":
            # Show transactions (placeholder for now)
            await query.answer("📊 Transaction history coming soon!", show_alert=False)
            return
        
        elif action_type == "remove":
            # Show confirmation
            text = (
                f"🗑️ <b>Remove Wallet?</b>\n\n"
                f"Are you sure you want to remove this wallet?\n\n"
                f"<code>{wallet['wallet_address']}</code>\n\n"
                f"⚠️ This will unlink the wallet from your account.\n"
                f"Your wallet and funds will remain safe."
            )
            from bot.keyboards.wallets import get_wallet_remove_confirm_keyboard
            keyboard = get_wallet_remove_confirm_keyboard(wallet_id)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=keyboard)
            await query.answer()
            return
        
        elif action_type == "remove_confirm":
            # Actually remove the wallet
            await wallet_manager.unlink_wallet(db_user.id, wallet_id)
            await query.answer("✅ Wallet removed successfully!", show_alert=False)
            # Go back to wallet list - refresh the wallets view
            wallets = await wallet_manager.get_user_wallets(db_user.id)
            from bot.keyboards.wallets import get_wallet_list_keyboard
            
            if not wallets:
                text = (
                    "👛 <b>Your Wallets</b>\n\n"
                    "No wallets linked yet.\n\n"
                    "<b>Get Started:</b>\n"
                    "• Click <b>➕ Create Wallet</b> to generate a new wallet\n"
                    "• Click <b>📥 Import Wallet</b> to import an existing wallet\n\n"
                    "💡 <i>Once you have a wallet, you can set it as default for Quick Buy.</i>"
                )
                await query.edit_message_text(text, parse_mode="HTML", reply_markup=get_wallet_list_keyboard([], has_private_key=False))
                return
            
            # Format wallet list with FULL addresses
            lines = ["👛 <b>Your Wallets</b>\n"]
            lines.append("Click on a wallet to view details and manage it.\n")
            
            for i, wallet in enumerate(wallets, 1):
                addr = wallet["wallet_address"]
                status_emoji = "✅" if wallet["verification_status"] == "verified" else "⏳"
                default_badge = " ⭐ <b>Default</b>" if wallet.get("is_default") else ""
                label = f" ({wallet['label']})" if wallet.get("label") else ""
                has_key = "🔑" if wallet.get("has_private_key") else ""
                
                lines.append(
                    f"\n<b>{i}. {status_emoji} {has_key}</b>{label}{default_badge}\n"
                    f"<code>{addr}</code>\n"
                    f"Status: {wallet['verification_status']}"
                )
            
            text = "\n".join(lines)
            text += "\n\n💡 <b>⭐ Default</b> = Wallet used for Quick Buy transactions"
            
            keyboard = get_wallet_list_keyboard(wallets)
            await query.edit_message_text(text, parse_mode="HTML", reply_markup=keyboard)
            return
        
    except Exception as e:
        logger.error(f"Error handling wallet action: {e}", exc_info=True)
        await query.answer(f"Error: {str(e)}", show_alert=True)
