"""
Start and help command handlers.

Includes initial /start menu with inline buttons (Scanner, Trending, Trading, Settings).
Menu keyboards live in bot.keyboards.menu for easy extension.
"""

import logging

from telegram import Update
from telegram.ext import ContextTypes

from app.services.user import UserService
from bot.keyboards.menu import get_start_keyboard, get_trading_menu_keyboard


logger = logging.getLogger(__name__)


async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle /start and /help commands.
    
    - Registers new users
    - Sends welcome message with action buttons
    - Handles /start setup deep link for wallet setup
    """
    if not update.effective_user or not update.message:
        return
    
    user_service: UserService = context.bot_data["user_service"]
    
    # Get or create user
    user = await user_service.get_or_create(
        telegram_id=update.effective_user.id,
        username=update.effective_user.username,
    )
    
    # Check for deep link (e.g., /start setup)
    args = context.args
    if args and args[0] == "setup":
        # User came from "Set Up Wallet" button - show trading menu
        settings = context.bot_data.get("settings")
        webapp_url = getattr(settings, "trading_webapp_url", None) if settings else None
        
        from bot.keyboards.menu import get_trading_menu_keyboard
        
        setup_text = (
            "👋 <b>Welcome!</b>\n\n"
            "Set up your wallet to use Quick Buy on scan cards.\n\n"
            "<b>Get Started:</b>\n"
            "• <b>➕ Create / Import Wallet</b> — Create new or import existing\n"
            "• Or use <code>/linkwallet &lt;address&gt;</code> to link an existing wallet\n\n"
            "Once set up, configure your default wallet and buy amount in Settings."
        )
        
        is_private = update.effective_chat and update.effective_chat.type == "private"
        await update.message.reply_text(
            setup_text,
            parse_mode="HTML",
            reply_markup=get_trading_menu_keyboard(webapp_url=webapp_url, is_private_chat=is_private),
        )
        return
    
    # Build welcome message (organized sections)
    settings = context.bot_data.get("settings")
    trading_enabled = getattr(settings, "trading_enabled", False) if settings else False
    
    # Get web app URLs from settings
    webapp_wallets_url = getattr(settings, "webapp_wallets_url", None) if settings else None
    webapp_automate_url = getattr(settings, "webapp_automate_url", None) if settings else None
    webapp_trade_url = getattr(settings, "webapp_trade_url", None) if settings else None
    webapp_deploy_url = getattr(settings, "webapp_deploy_url", None) if settings else None
    webapp_api_url = getattr(settings, "webapp_api_url", None) if settings else None
    webapp_docs_url = getattr(settings, "webapp_docs_url", None) if settings else None
    
    welcome_text = """
<b>🛡️ KeroSystems Scanner</b>
Real-time intel. Deploy with confidence.

<b>Quick actions</b>
• <b>Scan token</b> — Paste a contract address or use /scan
• <b>Analyze wallet</b> — Paste a wallet address or use /wallet
• <b>Trending</b> — See hot tokens by chain
    """.strip()
    if trading_enabled:
        welcome_text += "\n• <b>Trading</b> — Wallets, quick buy, SPNL"
    welcome_text += """
    
<b>Supported chains</b>
Solana · Ethereum · Base · Arbitrum · BSC · more

<b>What you get</b>
Holder &amp; whale analysis · Market data · Security checks · Smart scoring · First-buyer &amp; sniper insight

Tap a button below or paste an address to begin.
    """.strip()

    is_private = update.effective_chat and update.effective_chat.type == "private"
    await update.message.reply_text(
        welcome_text,
        parse_mode="HTML",
        reply_markup=get_start_keyboard(
            trading_enabled=trading_enabled,
            webapp_wallets_url=webapp_wallets_url,
            webapp_automate_url=webapp_automate_url,
            webapp_trade_url=webapp_trade_url,
            webapp_deploy_url=webapp_deploy_url,
            webapp_api_url=webapp_api_url,
            webapp_docs_url=webapp_docs_url,
            is_private_chat=is_private,
        ),
    )
    
    logger.info(f"User {update.effective_user.id} started bot")


def get_menu_text(trading_enabled: bool = False) -> str:
    """Menu text; include Trading section when enabled."""
    base = """
<b>📋 Kero Scanner — Menu</b>

<b>Commands</b>
/scan &lt;address&gt; — Scan a token
/wallet &lt;address&gt; — Analyze a wallet (PnL, holdings)
/trending [chain] — Trending tokens by chain
    """.strip()
    if trading_enabled:
        base += "\n/pnl — SPNL summary (trading)"
    base += """

<b>Quick start</b>
Paste a token or wallet address; the bot auto-detects.

<b>Features</b>
• Token: holders, whales, market, security, first buyers
• Wallet: PnL, holdings, activity
• Trending: hot tokens per chain
    """.strip()
    if trading_enabled:
        base += "\n• Trading: wallets, quick buy on scan cards, SPNL"
    base += """

<b>Chains</b>
Solana · Ethereum · Base · Arbitrum · BSC · more

<b>Other</b>
/start · /help · /menu · /settings (in groups)

👇 <b>Tap a button below</b> to get started.
    """.strip()
    return base


async def menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle /menu command - shows available commands and the main menu buttons.
    Same keyboard as /start so users always have tap-to-action.
    """
    if not update.effective_user or not update.message:
        return
    
    # Check for deep link args
    args = context.args
    
    settings = context.bot_data.get("settings")
    trading_enabled = getattr(settings, "trading_enabled", False) if settings else False
    
    # Get web app URLs from settings
    webapp_wallets_url = getattr(settings, "webapp_wallets_url", None) if settings else None
    webapp_automate_url = getattr(settings, "webapp_automate_url", None) if settings else None
    webapp_trade_url = getattr(settings, "webapp_trade_url", None) if settings else None
    webapp_deploy_url = getattr(settings, "webapp_deploy_url", None) if settings else None
    webapp_api_url = getattr(settings, "webapp_api_url", None) if settings else None
    webapp_docs_url = getattr(settings, "webapp_docs_url", None) if settings else None
    
    is_private = update.effective_chat and update.effective_chat.type == "private"
    await update.message.reply_text(
        get_menu_text(trading_enabled=trading_enabled),
        parse_mode="HTML",
        reply_markup=get_start_keyboard(
            trading_enabled=trading_enabled,
            webapp_wallets_url=webapp_wallets_url,
            webapp_automate_url=webapp_automate_url,
            webapp_trade_url=webapp_trade_url,
            webapp_deploy_url=webapp_deploy_url,
            webapp_api_url=webapp_api_url,
            webapp_docs_url=webapp_docs_url,
            is_private_chat=is_private,
        ),
    )


async def start_menu_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle button presses on the /start welcome message.
    Callback data: start:scan, start:wallet, start:trending, start:settings, start:menu
    Also handles refresh for trading page.
    """
    query = update.callback_query
    if not query or not query.data:
        return
    
    # Handle refresh from trading menu
    if query.data == "menu:trading:refresh":
        query.data = "start:trading"
        # Continue to handle as start:trading below
    
    if not query.data.startswith("start:"):
        return
    
    await query.answer()
    
    action = query.data.replace("start:", "", 1)
    msg = query.message
    if not msg:
        return
    
    if action == "scan":
        await msg.reply_text(
            "🔍 <b>Scan a token</b>\n\n"
            "Paste a <b>token contract address</b> (or wallet address) and I'll scan it.\n\n"
            "Or use: <code>/scan &lt;address&gt;</code>",
            parse_mode="HTML",
        )
    elif action == "wallet":
        await msg.reply_text(
            "👛 <b>Analyze a wallet</b>\n\n"
            "Paste a <b>wallet address</b> and I'll show PnL, holdings, and activity.\n\n"
            "Or use: <code>/wallet &lt;address&gt;</code>",
            parse_mode="HTML",
        )
    elif action == "trending":
        trending_service = context.bot_data.get("trending_service")
        if not trending_service:
            await msg.reply_text("❌ Trending service not available.")
            return
        available_chains = await trending_service.get_all_chains()
        if not available_chains:
            await msg.reply_text(
                "📊 <b>Trending Tokens</b>\n\n"
                "No trending tokens yet. Scan some tokens to see them here!",
                parse_mode="HTML",
            )
            return
        chain = available_chains[0]  # Default to first (usually solana)
        trending = await trending_service.get_trending(chain=chain, limit=20)
        from bot.formatters.trending import format_trending_list
        from bot.handlers.trending import _get_trending_keyboard
        text = format_trending_list(chain, trending) if trending else (
            f"📊 <b>Trending on {chain.capitalize()}</b>\n\nNo trending tokens yet."
        )
        keyboard = _get_trending_keyboard(chain, available_chains)
        await msg.reply_text(
            text,
            parse_mode="HTML",
            reply_markup=keyboard,
            disable_web_page_preview=True,
        )
    elif action == "trading":
        settings = context.bot_data.get("settings")
        webapp_url = getattr(settings, "trading_webapp_url", None) if settings else None
        is_private = msg.chat and msg.chat.type == "private"
        
        # Check if this is a refresh (edit existing message) or new message
        is_refresh = query.data == "start:trading" and msg.text and "⚡ Trading" in msg.text
        
        # Get user wallets with SOL balances
        user_service = context.bot_data.get("user_service")
        wallet_manager = context.bot_data.get("wallet_manager")
        
        if not user_service or not wallet_manager:
            text = (
                "⚡ <b>Trading</b>\n\n"
                "Trading services not initialized. Please contact support."
            )
            if is_refresh:
                await msg.edit_text(text, parse_mode="HTML", reply_markup=get_trading_menu_keyboard(webapp_url=webapp_url, show_refresh=True, is_private_chat=is_private))
            else:
                await msg.reply_text(text, parse_mode="HTML", reply_markup=get_trading_menu_keyboard(webapp_url=webapp_url, show_refresh=True, is_private_chat=is_private))
            return
        
        try:
            user = update.effective_user
            if not user:
                await msg.reply_text("User not found.", parse_mode="HTML")
                return
            
            db_user = await user_service.get_by_telegram_id(user.id)
            if not db_user:
                db_user = await user_service.get_or_create(telegram_id=user.id, username=user.username)
            
            wallets = await wallet_manager.get_user_wallets(db_user.id)
            
            if not wallets:
                text = (
                    "⚡ <b>Trading Setup</b>\n\n"
                    "Set up your wallet to use Quick Buy on scan cards!\n\n"
                    "<b>Get Started:</b>\n"
                    "• Click <b>➕ Create Wallet</b> to generate a new wallet\n"
                    "• Click <b>📥 Import Wallet</b> to import an existing wallet\n\n"
                    "Once set up, configure your default wallet and buy amount in Settings."
                )
                await msg.reply_text(text, parse_mode="HTML", reply_markup=get_trading_menu_keyboard(webapp_url=webapp_url, is_private_chat=is_private))
                return
            
            # Fetch SOL balances for all wallets (with better error handling)
            from app.services.solana_balance import SolanaBalanceService
            rpc_url = None
            if settings and hasattr(settings, "helius_api_key") and settings.helius_api_key:
                rpc_url = f"https://mainnet.helius-rpc.com/?api-key={settings.helius_api_key}"
            
            balance_service = SolanaBalanceService(rpc_url=rpc_url)
            
            # Filter out invalid wallet addresses before fetching
            valid_wallets = []
            invalid_wallets = []
            for wallet in wallets:
                addr = wallet["wallet_address"]
                # Basic validation - Solana addresses should be 32-44 chars base58
                if addr and 32 <= len(addr) <= 44:
                    valid_wallets.append(wallet)
                else:
                    invalid_wallets.append(wallet)
                    logger.warning(f"Skipping invalid wallet address format: {addr[:8]}... (length: {len(addr) if addr else 0})")
            
            wallet_addresses = [w["wallet_address"] for w in valid_wallets]
            
            # Show loading message first
            if wallet_addresses:
                await query.answer("Fetching balances...", show_alert=False)
                balances = await balance_service.get_multiple_balances(wallet_addresses)
            else:
                balances = {}
            
            # Mark invalid wallets as None
            for wallet in invalid_wallets:
                balances[wallet["wallet_address"]] = None
            
            # Build wallet list with balances
            lines = ["⚡ <b>Trading</b>\n"]
            lines.append("<b>Your Wallets:</b>\n")
            
            total_sol = 0.0
            for wallet in wallets:
                addr = wallet["wallet_address"]
                balance = balances.get(addr)
                
                status_emoji = "✅" if wallet["verification_status"] == "verified" else "⏳"
                default_badge = " ⭐ <b>Default</b>" if wallet.get("is_default") else ""
                label = f" ({wallet['label']})" if wallet.get("label") else ""
                has_key = "🔑" if wallet.get("has_private_key") else ""
                
                # Check if wallet address is invalid format
                is_invalid_format = not addr or len(addr) < 32 or len(addr) > 44
                
                if is_invalid_format:
                    balance_str = "⚠️ Invalid address format"
                elif balance is not None:
                    sol_balance = balance
                    total_sol += sol_balance
                    balance_str = f"{sol_balance:.4f} SOL"
                else:
                    balance_str = "❌ Error fetching"
                
                lines.append(
                    f"\n<b>{status_emoji} {has_key}</b>{label}{default_badge}\n"
                    f"<code>{addr}</code>\n"
                    f"Balance: <b>{balance_str}</b>"
                )
                
                # Add note for invalid wallets
                if is_invalid_format:
                    lines.append("  <i>⚠️ This wallet address format is invalid. Consider removing it.</i>")
            
            lines.append(f"\n<b>Total Balance: {total_sol:.4f} SOL</b>\n")
            lines.append("\n<b>Quick Actions:</b>")
            lines.append("• <b>👛 Your wallets</b> — Manage wallets")
            lines.append("• <b>⚙️ Settings</b> — Configure Quick Buy")
            lines.append("• <b>📊 SPNL</b> — View profit/loss")
            
            text = "\n".join(lines)
            
            try:
                if is_refresh:
                    await msg.edit_text(
                        text,
                        parse_mode="HTML",
                        reply_markup=get_trading_menu_keyboard(webapp_url=webapp_url, show_refresh=True, is_private_chat=is_private),
                    )
                else:
                    await msg.reply_text(
                        text,
                        parse_mode="HTML",
                        reply_markup=get_trading_menu_keyboard(webapp_url=webapp_url, show_refresh=True, is_private_chat=is_private),
                    )
            except Exception as e:
                # If edit fails (message too different), send new message
                logger.warning(f"Failed to edit message, sending new: {e}")
                await msg.reply_text(
                    text,
                    parse_mode="HTML",
                    reply_markup=get_trading_menu_keyboard(webapp_url=webapp_url, show_refresh=True, is_private_chat=is_private),
                )
            
        except Exception as e:
            logger.error(f"Error displaying trading menu: {e}", exc_info=True)
            text = (
                "⚡ <b>Trading</b>\n\n"
                "Manage wallets, Quick Buy settings, and track your PnL.\n\n"
                "• <b>➕ Create / Import Wallet</b> — Add more wallets\n"
                "• <b>👛 Your wallets</b> — List and select default\n"
                "• <b>⚙️ Settings</b> — Configure Quick Buy (amount, wallet)\n"
                "• <b>📊 SPNL</b> — View your profit/loss"
            )
            await msg.reply_text(text, parse_mode="HTML", reply_markup=get_trading_menu_keyboard(webapp_url=webapp_url, is_private_chat=is_private))
    elif action == "settings":
        # If trading is enabled, show Trading Settings instead of group settings
        trading_enabled = getattr(context.bot_data.get("settings"), "trading_enabled", False)
        if trading_enabled:
            # Redirect to Trading Settings by calling the trading menu handler
            query.data = "menu:trading:settings"
            from bot.handlers.trading import trading_menu_callback_handler
            await trading_menu_callback_handler(update, context)
            return
        else:
            await msg.reply_text(
                "⚙️ <b>Settings</b>\n\n"
                "Settings apply to <b>groups</b>. Add the bot to a group and use /settings there "
                "to toggle auto-scan, quick scan, trending alerts, and more.",
                parse_mode="HTML",
            )
    elif action == "menu":
        settings = context.bot_data.get("settings")
        trading_enabled = getattr(settings, "trading_enabled", False) if settings else False
        is_private = msg.chat and msg.chat.type == "private"
        
        # Get web app URLs from settings
        webapp_wallets_url = getattr(settings, "webapp_wallets_url", None) if settings else None
        webapp_automate_url = getattr(settings, "webapp_automate_url", None) if settings else None
        webapp_trade_url = getattr(settings, "webapp_trade_url", None) if settings else None
        webapp_deploy_url = getattr(settings, "webapp_deploy_url", None) if settings else None
        webapp_api_url = getattr(settings, "webapp_api_url", None) if settings else None
        webapp_docs_url = getattr(settings, "webapp_docs_url", None) if settings else None
        
        await msg.reply_text(
            get_menu_text(trading_enabled=trading_enabled),
            parse_mode="HTML",
            reply_markup=get_start_keyboard(
                trading_enabled=trading_enabled,
                webapp_wallets_url=webapp_wallets_url,
                webapp_automate_url=webapp_automate_url,
                webapp_trade_url=webapp_trade_url,
                webapp_deploy_url=webapp_deploy_url,
                webapp_api_url=webapp_api_url,
                webapp_docs_url=webapp_docs_url,
                is_private_chat=is_private,
            ),
        )
