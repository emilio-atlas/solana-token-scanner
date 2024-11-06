"""
Chart (market) detail formatter — KERO CHART style: compact header, ─ MARKET ─, ─ PERFORMANCE ─.
"""

from app.models.responses import ScanResponse
from bot.formatters.message_formatter import force_full_width, code_html
from bot.formatters.scan_helpers import format_age, format_number, format_price


def _code(val: str | None) -> str:
    return code_html(val) if val is not None else "<code>—</code>"


def _escape_html(s: str) -> str:
    if not s:
        return ""
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def format_market_detail(result: ScanResponse) -> str:
    """
    Chart view: KERO CHART — $SYMBOL (CHAIN), Age, address, then ─ MARKET ─ and ─ PERFORMANCE ─
    in compact one-line format.
    """
    m = result.market
    o = result.overview
    addr = (getattr(result, "address", None) or "").strip()
    symbol = (o.symbol or "???").upper()[:12]
    age_sec = getattr(result, "token_age_seconds", None)
    age_str = format_age(age_sec)
    age_display = f"{age_str} old" if age_str and age_str != "?" else "—"
    chain = getattr(result, "chain", None) or ""
    chain_display = chain.upper()[:3] if chain else ""  # SOL, ETH, etc.

    price_str = format_price(m.price_usd)
    pct_1h = float(m.price_change_1h) if m.price_change_1h is not None else None
    pct_24h = float(m.price_change_24h) if m.price_change_24h is not None else None
    if pct_1h is not None:
        e1 = "🟢" if pct_1h >= 0 else "🔴"
        s1 = "+" if pct_1h >= 0 else ""
        price_1h_str = f"{e1} {s1}{pct_1h:.1f}%"
    else:
        price_1h_str = "—"
    if pct_24h is not None:
        e24 = "🟢" if pct_24h >= 0 else "🔴"
        s24 = "+" if pct_24h >= 0 else ""
        price_24h_str = f"{e24} {s24}{pct_24h:.1f}%"
    else:
        price_24h_str = "—"

    mc_value = m.market_cap or m.fully_diluted_valuation
    mc_str = format_number(mc_value) if mc_value else "$0"
    fdv_str = format_number(m.fully_diluted_valuation) if m.fully_diluted_valuation else "—"
    liq_val = m.liquidity_usd
    liq_str = format_number(liq_val) if liq_val else "—"
    liq_emoji = "🟢" if (liq_val is not None and float(liq_val) > 0) else ""
    vol_str = format_number(m.volume_24h) if m.volume_24h else "$0"
    buy_24h = int(m.buy_24h or 0)
    sell_24h = int(m.sell_24h or 0)
    total_bs = buy_24h + sell_24h
    pct_buys = f"{int((buy_24h / total_bs) * 100)}%" if total_bs else "—"
    buy_emoji = "🟢" if total_bs and (buy_24h / total_bs) > 0.55 else "🔴" if total_bs and (buy_24h / total_bs) < 0.45 else "🟡"
    holders_count = getattr(o, "holder_count", None) or getattr(result, "holder_count", None)
    holders_str = f"{holders_count:,}" if holders_count is not None else "—"

    ph = getattr(result, "price_history", None)
    launch_str = format_number(ph.launch_mc) if ph and ph.launch_mc else "—"
    ath_str = format_number(ph.ath_mc) if ph and ph.ath_mc else "—"
    mult = float(ph.current_multiplier) if ph and ph.current_multiplier is not None else None
    from_ath = float(ph.from_ath_percentage) if ph and ph.from_ath_percentage is not None else None
    mult_str = f"{mult:.1f}x" if mult is not None else "—"
    mult_emoji = "🚀" if mult is not None and mult >= 2 else "📈" if mult is not None and mult >= 1 else "📉"
    from_ath_emoji = "🟢" if from_ath is not None and from_ath >= 0 else "🔴"
    from_ath_suffix = f" ({from_ath_emoji} {from_ath:+.0f}%)" if from_ath is not None else ""

    # Header: 📈 KERO CHART — $OPENAI (SOL)
    chain_part = f" ({chain_display})" if chain_display else ""
    symbol_safe = _escape_html(symbol)
    lines = [
        f"📈 <b>KERO CHART — ${symbol_safe}{chain_part}</b>",
        f"⏱️ <b>Age:</b> {age_display}",
        _code(addr),
        "",
    ]

    # ─ MARKET ─
    lines.append("<b>─ MARKET ─</b>")
    lines.append(f"<b>Price:</b> {price_str} | <b>1h:</b> {price_1h_str} | <b>24h:</b> {price_24h_str}")
    liq_part = f" {liq_emoji} {liq_str}" if liq_emoji else liq_str
    lines.append(f"<b>MC:</b> {mc_str} | <b>FDV:</b> {fdv_str} | <b>Liq:</b> {liq_part}")
    if ath_str != "—":
        lines.append(f"<b>ATH:</b> {ath_str}{from_ath_suffix}")
    lines.append(f"<b>Vol:</b> {vol_str} | <b>Buys:</b> {pct_buys} ({buy_24h}/{sell_24h}) | ")
    lines.append(f"<b>Holders:</b> {holders_str}")
    lines.append("")

    # ─ PERFORMANCE ─
    lines.append("<b>─ PERFORMANCE ─</b>")
    lines.append(f"<b>Launch:</b> {launch_str} | <b>Mult:</b> {mult_emoji} {mult_str}")

    return force_full_width("\n".join(lines))
