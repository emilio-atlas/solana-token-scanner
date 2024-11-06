"""
Main menu and submenu keyboards.

Organized so sections are easy to add or extend:
  • start:*       — Welcome buttons (scan, wallet, trending, trading, settings, menu)
  • menu:trading:* — Trading submenu (wallets, add wallet, settings, SPNL, back)
  • menu:trending:* — (future) e.g. chain picker, filters
  • menu:settings:* — (future) group/user settings submenu

To add a new section: add a button with callback_data="start:mysection", handle start:mysection
in start.py by sending a message with reply_markup=get_my_keyboard(), then add a handler for
pattern="^menu:mysection:" and register it in bot/main.py before the generic callback handler.
"""

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo


def get_start_keyboard(
    trading_enabled: bool = False,
    webapp_wallets_url: str | None = None,
    webapp_automate_url: str | None = None,
    webapp_trade_url: str | None = None,
    webapp_deploy_url: str | None = None,
    webapp_api_url: str | None = None,
    webapp_docs_url: str | None = None,
    is_private_chat: bool = True,
) -> InlineKeyboardMarkup:
    """
    Inline keyboard for /start welcome message.
    WebApp buttons only work in private chats; use url= in groups to avoid Button_type_invalid.
    Organized layout:
    - Row 1: [Scan token][Analyze wallet]
    - Web App section (rows of 2): [WALLETS][AUTOMATE], [TRADE][DEPLOY], [API][DOCS]
    - Telegram section: [Trending][Trading] (if enabled) or [Trending][Settings], then [Settings] (if trading enabled), [Menu]
    """
    rows = [
        [
            InlineKeyboardButton("🔍 Scan token", callback_data="start:scan"),
            InlineKeyboardButton("👛 Analyze wallet", callback_data="start:wallet"),
        ],
    ]
    
    # Web app links - WebApp only in private chats; URL in groups (Telegram rejects WebApp in groups)
    def _webapp_btn(text: str, url: str) -> InlineKeyboardButton:
        if is_private_chat:
            return InlineKeyboardButton(text, web_app=WebAppInfo(url=url))
        return InlineKeyboardButton(text, url=url)
    
    webapp_buttons = []
    if webapp_wallets_url:
        webapp_buttons.append(_webapp_btn("WALLETS", webapp_wallets_url))
    if webapp_automate_url:
        webapp_buttons.append(_webapp_btn("AUTOMATE", webapp_automate_url))
    if webapp_trade_url:
        webapp_buttons.append(_webapp_btn("TRADE", webapp_trade_url))
    if webapp_deploy_url:
        webapp_buttons.append(_webapp_btn("DEPLOY", webapp_deploy_url))
    if webapp_api_url:
        webapp_buttons.append(_webapp_btn("API", webapp_api_url))
    if webapp_docs_url:
        webapp_buttons.append(_webapp_btn("DOCS", webapp_docs_url))
    
    # Add web app buttons in rows of 2 for proper alignment
    if webapp_buttons:
        for i in range(0, len(webapp_buttons), 2):
            row = webapp_buttons[i:i+2]
            rows.append(row)
    
    # Telegram commands section
    if trading_enabled:
        rows.append([
            InlineKeyboardButton("📈 Trending", callback_data="start:trending"),
            InlineKeyboardButton("⚡ Trading", callback_data="start:trading"),
        ])
        rows.append([InlineKeyboardButton("⚙️ Settings", callback_data="start:settings")])
    else:
        rows.append([
            InlineKeyboardButton("📈 Trending", callback_data="start:trending"),
            InlineKeyboardButton("⚙️ Settings", callback_data="start:settings"),
        ])
    rows.append([InlineKeyboardButton("📋 Menu", callback_data="start:menu")])
    return InlineKeyboardMarkup(rows)


def get_trading_menu_keyboard(
    webapp_url: str | None = None,
    show_refresh: bool = False,
    is_private_chat: bool = True,
) -> InlineKeyboardMarkup:
    """
    Trading submenu: wallets, create/import wallet, settings, SPNL.
    Shows both Telegram commands and optional web app link.
    WebApp button only in private chats; use url= in groups.
    
    Args:
        webapp_url: Optional web app URL
        show_refresh: If True, adds a refresh button at the top
        is_private_chat: If False, web app link uses url= (groups don't support WebApp)
    """
    rows = []
    
    # Refresh button (if requested)
    if show_refresh:
        rows.append([
            InlineKeyboardButton("🔄 Refresh Balances", callback_data="menu:trading:refresh"),
        ])
    
    # Wallet creation options (Telegram commands)
    rows.append([
        InlineKeyboardButton("➕ Create Wallet", callback_data="menu:trading:create"),
        InlineKeyboardButton("📥 Import Wallet", callback_data="menu:trading:import"),
    ])
    
    # Optional web app link - WebApp only in private chats
    if webapp_url:
        url = webapp_url.rstrip("/") + "/"
        if is_private_chat:
            rows.append([InlineKeyboardButton("🌐 Open Web Terminal", web_app=WebAppInfo(url=url))])
        else:
            rows.append([InlineKeyboardButton("🌐 Open Web Terminal", url=url)])
    
    # Other options
    rows.append([
        InlineKeyboardButton("👛 Your wallets", callback_data="menu:trading:wallets"),
        InlineKeyboardButton("⚙️ Settings", callback_data="menu:trading:settings"),
    ])
    rows.append([
        InlineKeyboardButton("📊 SPNL", callback_data="menu:trading:pnl"),
    ])
    rows.append([InlineKeyboardButton("← Back", callback_data="menu:trading:back")])
    return InlineKeyboardMarkup(rows)
