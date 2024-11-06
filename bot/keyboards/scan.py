"""
Keyboard layouts for scan results.
Ultimate PumpFun Scanner style with embedded Web Apps.

Callback data is limited to 64 bytes by Telegram; use short action codes
so "action:chain:address" fits (e.g. fb:solana:ADDRESS = 2+1+6+1+44 = 54).
"""

from typing import Optional, TYPE_CHECKING
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from app.core.constants import (
    BIRDEYE_BONDING_SOURCE_KEYWORDS,
    BIRDEYE_BONDING_SOURCE_VALUES,
)

# Short action codes for callback_data (must stay under 64 bytes total)
# Main: Chart, Forensics, Bubble + Terminal, Settings. Forensics opens submenu: Holders, Sniper, Socials, Security.
ACTION_TO_CB = {
    "market": "m",
    "chart": "m",
    "security": "sec",
    "forensics": "for",
    "holders_early": "he",
    "holders": "h",
    "holders_show_all": "h_all",
    "first_buyers": "fb",
    "first_buyers_show_all": "fb_all",
    "social": "soc",
    "back": "b",
    "back_forensics": "b_for",
    "refresh": "r",
    "update_chart": "uc",
    "settings": "cfg",
    "soon1": "s1",
    "soon2": "s2",
    "group_buy": "gbuy",  # Group buy demo message
    "quick_buy": "qbuy",  # Quick buy demo message
}

if TYPE_CHECKING:
    from app.models.responses import ScanResponse

def _is_bonding_curve(result: "ScanResponse") -> bool:
    """True if token is from a bonding curve (Birdeye API source). Security tab hidden."""
    meme = getattr(result, "meme_info", None)
    if not meme:
        return False
    raw = (getattr(meme, "source", None) or "").strip().lower()
    if not raw:
        return False
    # Exact API designations from Birdeye docs (pump_dot_fun, pump_amm, meteora_dynamic_bonding_curve, bonkswap)
    if raw in BIRDEYE_BONDING_SOURCE_VALUES:
        return True
    # Fallback: source not in docs table (e.g. BAGS.FM) — match by keyword
    return any(kw in raw for kw in BIRDEYE_BONDING_SOURCE_KEYWORDS)


def extract_concerns(result: "ScanResponse") -> dict:
    """
    Extract concern indicators from scan result.
    
    Returns dict with True for areas that have concerns (show ! on button).
    """
    concerns = {
        "market": False,
        "security": False,
        "holders": False,
        "snipers": False,
    }
    
    # Market concerns: low liquidity (<$10K) or very negative price action
    if result.market:
        liq = float(result.market.liquidity_usd or 0)
        if liq < 10000 and liq > 0:
            concerns["market"] = True
    
    # Security concerns: any major red flags
    if result.security:
        sec = result.security
        # Check critical security flags
        if getattr(sec, 'mint_authority_enabled', False):
            concerns["security"] = True
        if getattr(sec, 'freeze_authority_enabled', False):
            concerns["security"] = True
        if getattr(sec, 'is_honeypot', False):
            concerns["security"] = True
        if getattr(sec, 'has_hidden_owner', False):
            concerns["security"] = True
    
    # Holder concerns: high concentration (top 10 > 25% = red flag)
    if result.security and result.security.top_10_holder_percentage is not None:
        top10 = float(result.security.top_10_holder_percentage)
        if top10 > 25:
            concerns["holders"] = True
    
    # Sniper concerns: block 0 snipers or bundled wallets (from SniperAnalysis)
    if result.snipers:
        snp = result.snipers
        if float(snp.block_zero_percentage or 0) > 15:
            concerns["snipers"] = True
        if float(snp.bundled_percentage or 0) > 20:
            concerns["snipers"] = True
    
    return concerns


# ═══════════════════════════════════════════════════════════════════════════════
# URL GENERATORS
# ═══════════════════════════════════════════════════════════════════════════════


def _get_bubble_map_url(chain: str, address: str) -> str:
    """Generate BubbleMaps URL for the token."""
    # Chain mapping for BubbleMaps
    chain_mapping = {
        'solana': 'solana',
        'sol': 'solana',
        'ethereum': 'eth',
        'eth': 'eth',
        'base': 'base',
        'bsc': 'bsc',
        'bnb': 'bsc',
        'polygon': 'polygon',
        'matic': 'polygon',
        'arbitrum': 'arbitrum',
        'arb': 'arbitrum',
        'avalanche': 'avalanche',
        'avax': 'avalanche',
        'optimism': 'optimism',
        'fantom': 'fantom',
        'tron': 'tron',
        'trx': 'tron',
    }
    
    bubble_chain = chain_mapping.get(chain.lower(), 'eth')
    return f"https://v2.bubblemaps.io/map?address={address}&chain={bubble_chain}&partnerId=regular"


def _get_insightx_url(chain: str, address: str) -> str:
    """Generate InsightX Network bubblemaps URL for the token."""
    # InsightX uses chain IDs, not names
    chain_id_mapping = {
        'ethereum': '1',
        'eth': '1',
        'bsc': '56',
        'bnb': '56',
        'polygon': '137',
        'matic': '137',
        'arbitrum': '42161',
        'arb': '42161',
        'optimism': '10',
        'avalanche': '43114',
        'avax': '43114',
        'base': '8453',
        'fantom': '250',
        'cronos': '25',
        'gnosis': '100',
        'celo': '42220',
        # Solana uses different format
        'solana': 'solana',
        'sol': 'solana',
    }
    
    chain_id = chain_id_mapping.get(chain.lower(), '1')
    
    # InsightX format: /bubblemaps/{chainId}/{address}
    return f"https://app.insightx.network/bubblemaps/{chain_id}/{address}"


def _get_dexscreener_url(chain: str, address: str) -> str:
    """Generate DexScreener URL."""
    # Chain mapping for DexScreener
    chain_mapping = {
        'solana': 'solana',
        'sol': 'solana',
        'ethereum': 'ethereum',
        'eth': 'ethereum',
        'base': 'base',
        'bsc': 'bsc',
        'bnb': 'bsc',
        'polygon': 'polygon',
        'matic': 'polygon',
        'arbitrum': 'arbitrum',
        'arb': 'arbitrum',
        'avalanche': 'avalanche',
        'avax': 'avalanche',
        'optimism': 'optimism',
        'fantom': 'fantom',
    }
    
    dex_chain = chain_mapping.get(chain.lower(), chain.lower())
    return f"https://dexscreener.com/{dex_chain}/{address}"


def _get_swap_url(chain: str, address: str) -> str:
    """Get swap URL for the token."""
    swap_urls = {
        "solana": f"https://jup.ag/swap/SOL-{address}",
        "sol": f"https://jup.ag/swap/SOL-{address}",
        "ethereum": f"https://app.uniswap.org/swap?outputCurrency={address}",
        "eth": f"https://app.uniswap.org/swap?outputCurrency={address}",
        "base": f"https://app.uniswap.org/swap?chain=base&outputCurrency={address}",
        "arbitrum": f"https://app.uniswap.org/swap?chain=arbitrum&outputCurrency={address}",
        "bsc": f"https://pancakeswap.finance/swap?outputCurrency={address}",
        "polygon": f"https://quickswap.exchange/#/swap?outputCurrency={address}",
        "avalanche": f"https://traderjoexyz.com/avalanche/trade?outputCurrency={address}",
        "optimism": f"https://app.uniswap.org/swap?chain=optimism&outputCurrency={address}",
    }
    
    return swap_urls.get(chain.lower(), f"https://dexscreener.com/{chain}/{address}")


def _get_trading_webapp_url(address: str, action: str = "buy", amount: float | None = None) -> str | None:
    """Get Trading WebApp URL if configured.
    
    Args:
        address: Token address
        action: Action type (buy/sell) - currently unused, kept for compatibility
        amount: Optional amount in SOL (for Quick Buy) - currently unused, kept for compatibility
    
    Returns:
        URL in format: {base_url}/tokens/{address}
        This matches the web app route structure: /tokens/:tokenAddress
    """
    import logging
    from app.config import get_settings
    
    logger = logging.getLogger(__name__)
    
    try:
        settings = get_settings()
        base_url = settings.trading_webapp_url
        
        logger.info(f"[TradingWebApp] TRADING_WEBAPP_URL = {base_url}")
        logger.info(f"[TradingWebApp] trading_enabled = {getattr(settings, 'trading_enabled', False)}")
        
        if not base_url:
            logger.warning("[TradingWebApp] TRADING_WEBAPP_URL is not set! Buttons will fall back to Jupiter.")
            return None
        
        # Ensure URL doesn't have trailing slash
        base_url = base_url.rstrip('/')
        
        # Build URL using route format: /tokens/{address}
        # This matches the React Router route: /tokens/:tokenAddress
        full_url = f"{base_url}/tokens/{address}"
        logger.info(f"[TradingWebApp] Generated URL: {full_url}")
        return full_url
    except Exception as e:
        logger.error(f"[TradingWebApp] Error getting webapp URL: {e}", exc_info=True)
        return None


def _get_pump_url(address: str) -> str:
    """Get Pump.fun URL."""
    return f"https://pump.fun/{address}"


def _get_birdeye_url(chain: str, address: str) -> str:
    """Get Birdeye URL."""
    return f"https://birdeye.so/token/{address}?chain={chain}"


# ═══════════════════════════════════════════════════════════════════════════════
# BUTTON HELPERS
# ═══════════════════════════════════════════════════════════════════════════════


def _create_webapp_or_url_button(
    text: str, 
    url: str, 
    is_private_chat: bool = True
) -> InlineKeyboardButton:
    """
    Create a button that uses WebApp for private chats or URL for groups.
    
    WebApp embeds the page directly in Telegram (only works in private chats).
    URL opens in browser (works everywhere).
    """
    if is_private_chat:
        return InlineKeyboardButton(text, web_app=WebAppInfo(url=url))
    else:
        return InlineKeyboardButton(text, url=url)


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN KEYBOARDS
# ═══════════════════════════════════════════════════════════════════════════════


def _get_gmgn_url(chain: str, address: str) -> str:
    """Get GMGN URL."""
    chain_map = {'solana': 'sol', 'sol': 'sol', 'ethereum': 'eth', 'eth': 'eth'}
    gmgn_chain = chain_map.get(chain.lower(), 'sol')
    return f"https://gmgn.ai/sol/token/{address}"


def _nav_section_for_view(current_view: str) -> str | None:
    """Return which nav section this view belongs to (for excluding from nav row)."""
    if current_view in ("market",):
        return "market"
    if current_view in ("security",):
        return "security"
    if current_view in ("holders_early",):
        return "holders_early"
    if current_view in ("holders", "holders_show_all"):
        return "holders"
    if current_view in ("first_buyers", "first_buyers_show_all"):
        return "first_buyers"
    if current_view in ("social",):
        return "social"
    return None


def _build_main_keyboard_rows(
    chain: str,
    address: str,
    chat_type: str = "private",
    trading_enabled: bool = False,
) -> list:
    """Main scan card: [Forensics][Bubble][Chart], optional [Buy 0.1][Buy 0.5], then KERO TERMINAL BETA."""
    import logging
    logger = logging.getLogger(__name__)
    
    def cb(action: str) -> str:
        code = ACTION_TO_CB.get(action, action)
        return f"{code}:{chain}:{address}"

    is_private = chat_type == "private"
    bubble_url = _get_bubble_map_url(chain, address)
    chart_url = _get_trading_webapp_url(address, "buy")  # Chart links to webapp token page
    terminal_url = _get_trading_webapp_url(address, "buy")
    
    logger.info(f"[Keyboard] Building buttons - trading_enabled={trading_enabled}, terminal_url={terminal_url}, is_private={is_private}")

    rows = []
    # Row 1: Forensics (callback) + Bubble
    rows.append([
        InlineKeyboardButton("🔍 Forensics", callback_data=cb("forensics")),
        _create_webapp_or_url_button("🫧 Bubble", bubble_url, is_private),
    ])
    
    # Row 2: QUICK BUY (sends demo message) + CHART + KERO TERMINAL
    # Chart button uses WebApp (private chats) or URL (groups)
    chart_button_url = chart_url or bubble_url  # Fallback to bubble if webapp not configured
    chart_button = _create_webapp_or_url_button("📊 Chart", chart_button_url, is_private)
    
    if trading_enabled:
        # Quick Buy sends demo message (same behavior in private and groups)
        if is_private:
            # Private chats: show QUICK BUY (demo message) + CHART + KERO TERMINAL
            quick_buy_button = InlineKeyboardButton("⚡ QUICK BUY", callback_data=cb("quick_buy"))
            if terminal_url:
                terminal_button = InlineKeyboardButton("⚡ KERO TERMINAL", web_app=WebAppInfo(url=terminal_url))
            else:
                # Fallback to Jupiter if webapp URL not configured
                logger.warning(f"[Keyboard] TRADING_WEBAPP_URL not set, falling back to Jupiter for token {address}")
                swap_url = _get_swap_url(chain, address)
                terminal_button = InlineKeyboardButton("⚡ KERO TERMINAL", url=swap_url)
            rows.append([quick_buy_button, chart_button, terminal_button])
        else:
            # Groups: show GROUP BUY button (sends demo message) + CHART + KERO TERMINAL
            group_buy_button = InlineKeyboardButton("⚡ GROUP BUY", callback_data=cb("group_buy"))
            if terminal_url:
                terminal_button = _create_webapp_or_url_button("⚡ KERO TERMINAL", terminal_url, is_private)
            else:
                swap_url = _get_swap_url(chain, address)
                terminal_button = InlineKeyboardButton("⚡ KERO TERMINAL", url=swap_url)
            rows.append([group_buy_button, chart_button, terminal_button])
    else:
        # No trading - show CHART + KERO TERMINAL
        if terminal_url:
            terminal_button = _create_webapp_or_url_button("⚡ KERO TERMINAL", terminal_url, is_private)
        else:
            # Fallback to Jupiter if webapp URL not configured
            logger.warning(f"[Keyboard] TRADING_WEBAPP_URL not set, falling back to Jupiter for terminal")
            swap_url = _get_swap_url(chain, address)
            terminal_button = InlineKeyboardButton("⚡ KERO TERMINAL", url=swap_url)
        rows.append([chart_button, terminal_button])
    return rows


def _build_forensics_menu_rows(chain: str, address: str, hide_security: bool = False) -> list:
    """Forensics submenu: [Chart][Holders][Sniper][Socials][Security?], [← Back]."""
    def cb(action: str) -> str:
        code = ACTION_TO_CB.get(action, action)
        return f"{code}:{chain}:{address}"

    row1 = [
        InlineKeyboardButton("📈 Chart", callback_data=cb("market")),
        InlineKeyboardButton("👥 Holders", callback_data=cb("holders")),
        InlineKeyboardButton("🎯 Sniper", callback_data=cb("first_buyers")),
        InlineKeyboardButton("🌐 Socials", callback_data=cb("social")),
    ]
    if not hide_security:
        row1.append(InlineKeyboardButton("🛡️ Security", callback_data=cb("security")))
    return [row1, [InlineKeyboardButton("← Back", callback_data=cb("back"))]]


def _build_detail_keyboard_base_rows(chain: str, address: str) -> list:
    """Detail view: [← Back][Rescan] with Back = back to forensics menu."""
    def cb(action: str) -> str:
        code = ACTION_TO_CB.get(action, action)
        return f"{code}:{chain}:{address}"
    return [[
        InlineKeyboardButton("← Back", callback_data=cb("back_forensics")),
        InlineKeyboardButton("🔄 Rescan", callback_data=cb("refresh")),
    ]]


def _build_scan_keyboard_rows(
    chain: str,
    address: str,
    chat_type: str = "private",
    social: dict | None = None,
    concerns: dict | None = None,
    hide_security: bool = False,
    current_view: str | None = None,
    rescan_label: bool = False,
) -> list:
    """
    Build keyboard: one nav row (Chart, Security?, TOP, SNIPES, Social, Bubble) then External, Terminal, Back/Refresh.
    When current_view is set, the active section is EXCLUDED from the nav row (it appears in the top row of get_detail_keyboard).
    """
    def cb(action: str) -> str:
        code = ACTION_TO_CB.get(action, action)
        return f"{code}:{chain}:{address}"

    is_private = chat_type == "private"
    concerns = concerns or {}
    bubble_url = _get_bubble_map_url(chain, address)
    gmgn_url = _get_gmgn_url(chain, address)
    dexs_url = _get_dexscreener_url(chain, address)
    axiom_url = f"https://axiom.trade/t/{address}"
    terminal_url = _get_trading_webapp_url(address, "buy")
    exclude = _nav_section_for_view(current_view or "")

    rows = []
    # One nav row: [📈 Chart] [🛡️ Security?] [👥 Holders & Early] [🌐 Social] [🫧 Bubble] — exclude current section
    nav_buttons = []
    if exclude != "market":
        nav_buttons.append(InlineKeyboardButton("📈 Chart", callback_data=cb("market")))
    if not hide_security and exclude != "security":
        nav_buttons.append(InlineKeyboardButton("🛡️ Security", callback_data=cb("security")))
    if exclude != "holders_early":
        nav_buttons.append(InlineKeyboardButton("👥 Holders & Early", callback_data=cb("holders_early")))
    if exclude != "social":
        nav_buttons.append(InlineKeyboardButton("🌐 Social", callback_data=cb("social")))
    nav_buttons.append(_create_webapp_or_url_button("🫧", bubble_url, is_private))
    rows.append(nav_buttons)

    rows.append([
        InlineKeyboardButton("🦎 GMGN", url=gmgn_url),
        InlineKeyboardButton("🦅 DexS", url=dexs_url),
        InlineKeyboardButton("🧠 Axiom", url=axiom_url),
    ])
    # Hero – KERO SCANNER TERMINAL (full-width)
    if terminal_url and is_private:
        rows.append([
            InlineKeyboardButton(
                "⚡ KERO SCANNER TERMINAL",
                web_app=WebAppInfo(url=terminal_url),
            ),
        ])
    else:
        swap_url = _get_swap_url(chain, address)
        rows.append([
            InlineKeyboardButton("⚡ KERO SCANNER TERMINAL", url=swap_url),
        ])
    # Utility – Back, Refresh (or Rescan on detail view)
    refresh_label = "🔄 Rescan" if rescan_label else "🔄 Refresh"
    rows.append([
        InlineKeyboardButton("← Back", callback_data=cb("back")),
        InlineKeyboardButton(refresh_label, callback_data=cb("refresh")),
    ])
    return rows


def get_scan_keyboard(
    chain: str,
    address: str,
    chat_type: str = "private",
    social: dict | None = None,
    concerns: dict | None = None,
    result: "ScanResponse | None" = None,
    current_view: str | None = None,
    trading_enabled: bool = False,
) -> InlineKeyboardMarkup:
    """
    Main scan card: [Chart][Forensics][Bubble], optional [Buy 0.1][Buy 0.5], [KERO TERMINAL BETA].
    When current_view="forensics", returns forensics submenu: Holders, Sniper, Socials, Security, Back.
    """
    if current_view == "forensics":
        # Security shown for all tokens (including bonding curve)
        rows = _build_forensics_menu_rows(chain, address, hide_security=False)
        return InlineKeyboardMarkup(rows)
    rows = _build_main_keyboard_rows(chain, address, chat_type, trading_enabled=trading_enabled)
    return InlineKeyboardMarkup(rows)


def get_detail_keyboard(
    chain: str,
    address: str,
    current_view: str,
    chat_type: str = "private",
    active_tf: str = "1m",
    social: dict | None = None,
    concerns: dict | None = None,
    result: "ScanResponse | None" = None,
) -> InlineKeyboardMarkup:
    """
    Detail view: Back + Rescan. Chart only: optional timeframe row (● 1m, ○ 15m, ○ 1h, ○ 1d).
    """
    MARK_SEL = "\u25cf"
    MARK_OFF = "\u25cb"

    def cb(action: str) -> str:
        code = ACTION_TO_CB.get(action, action)
        return f"{code}:{chain}:{address}"

    optional_rows = []
    if current_view == "market":
        # Chart: timeframe row (● 1m, ○ 15m, ○ 1h, ○ 1d)
        timeframes = ["1m", "15m", "1h", "1d"]
        tf_buttons = []
        for tf in timeframes:
            mark = MARK_SEL if tf == active_tf else MARK_OFF
            tf_buttons.append(
                InlineKeyboardButton(f"{mark} {tf}", callback_data=f"chart:{chain}:{address}:{tf}")
            )
        optional_rows.append(tf_buttons)

    base_rows = _build_detail_keyboard_base_rows(chain, address)
    return InlineKeyboardMarkup(optional_rows + base_rows)


def get_group_keyboard(
    chain: str, address: str, result: "ScanResponse | None" = None
) -> InlineKeyboardMarkup:
    """Same main layout as private: [Chart][Forensics][Bubble], [Terminal][Settings]."""
    rows = _build_main_keyboard_rows(chain, address, chat_type="group")
    return InlineKeyboardMarkup(rows)


def get_token_card_keyboard(chain: str, address: str) -> InlineKeyboardMarkup:
    """Compact keyboard for /card: Birdeye and DexScreener links."""
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("📊 Birdeye", url=_get_birdeye_url(chain, address)),
            InlineKeyboardButton("📈 DexScreener", url=_get_dexscreener_url(chain, address)),
        ],
    ])
