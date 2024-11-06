"""
Photo caption formatters for scan results and loading state.
"""

import logging

from app.models.responses import ScanResponse
from bot.formatters.message_formatter import (
    force_full_width_caption,
    truncate_caption_safe,
    TELEGRAM_CAPTION_LIMIT,
    MOBILE_DATA_DIVIDER,
    code_bold_html,
    code_html,
    escape_html_attr,
)


def _chain_display(chain: str | None) -> str:
    """Display chain in header, e.g. solana -> SOL."""
    if not chain:
        return "?"
    c = (chain or "").strip().lower()
    if c in ("solana", "sol"):
        return "SOL"
    if c in ("ethereum", "eth"):
        return "ETH"
    return (chain or "?").upper()[:4]
from bot.formatters.scan_helpers import format_age, format_number, format_price
from bot.formatters.scan_layout import (
    SEP_VERTICAL,
    kero_score_emoji,
    bonding_bar,
)

logger = logging.getLogger(__name__)


def _format_unique_wallets_and_holders_line(market, holder_count_display: str, placeholder: bool) -> str:
    """Format holders line with 1m and 5m stats: Holders [count] | 1m: [change]🔴/🟢 | 5m: [change]🔴/🟢."""
    if not market:
        return ""
    
    parts = []
    
    # Always add holders count (even if no changes available)
    if not placeholder and holder_count_display:
        parts.append(f"Holders {holder_count_display}")
    elif placeholder:
        parts.append("Holders Scanning...")
    
    # Get holder count changes (not wallet changes)
    hc_1m_change = getattr(market, "holder_count_1m_change_percent", None)
    hc_5m_change = getattr(market, "holder_count_5m_change_percent", None)
    
    logger.info(f"[Formatter] Holder changes: 1m={hc_1m_change} (type={type(hc_1m_change)}), 5m={hc_5m_change} (type={type(hc_5m_change)}), count={holder_count_display}")
    
    # Add 1m holder change if available (including 0)
    if hc_1m_change is not None:
        try:
            # Handle Decimal objects
            if hasattr(hc_1m_change, '__float__'):
                change_val = float(hc_1m_change)
            else:
                change_val = float(hc_1m_change)
            
            # Show even if 0 (user wants to see the stats)
            emoji = "🟢" if change_val >= 0 else "🔴"
            sign = "+" if change_val >= 0 else ""
            change_int = round(change_val)
            parts.append(f"1m: {sign}{change_int}{emoji}")
            logger.info(f"[Formatter] Added 1m change: {sign}{change_int}{emoji}")
        except (ValueError, TypeError) as e:
            logger.warning(f"[Formatter] Failed to format 1m change: {e}, value={hc_1m_change}")
    
    # Add 5m holder change if available (including 0)
    if hc_5m_change is not None:
        try:
            # Handle Decimal objects
            if hasattr(hc_5m_change, '__float__'):
                change_val = float(hc_5m_change)
            else:
                change_val = float(hc_5m_change)
            
            # Show even if 0 (user wants to see the stats)
            emoji = "🟢" if change_val >= 0 else "🔴"
            sign = "+" if change_val >= 0 else ""
            change_int = round(change_val)
            parts.append(f"5m: {sign}{change_int}{emoji}")
            logger.info(f"[Formatter] Added 5m change: {sign}{change_int}{emoji}")
        except (ValueError, TypeError) as e:
            logger.warning(f"[Formatter] Failed to format 5m change: {e}, value={hc_5m_change}")
    
    # Always return at least "Holders [count]" even if no changes
    if len(parts) > 0:
        separator = " | "
        result = separator.join(parts)
        logger.info(f"[Formatter] Generated holders line: {result}")
        return result
    
    logger.info("[Formatter] No holder data available, returning empty string")
    return ""


def _format_holders_line(market, holder_count_display: str, placeholder: bool) -> str:
    """Format holders line: Holders [count] | 1m: [change]🔴/🟢 | 5m: [change]🔴/🟢 (only show 5m if available)."""
    if not market:
        return ""
    
    # Start with holder count
    parts = [f"Holders {holder_count_display}"]
    
    # 1 minute change
    hc_1m_change = getattr(market, "holder_count_1m_change_percent", None)
    if hc_1m_change is not None:
        try:
            change_val = float(hc_1m_change)
            emoji = "🟢" if change_val >= 0 else "🔴"
            sign = "+" if change_val >= 0 else ""
            change_int = round(change_val)
            parts.append(f"1m: {sign}{change_int}{emoji}")
        except (ValueError, TypeError):
            pass
    
    # 5 minute change (only if available - don't add if not)
    hc_5m_change = getattr(market, "holder_count_5m_change_percent", None)
    if hc_5m_change is not None:
        try:
            change_val = float(hc_5m_change)
            emoji = "🟢" if change_val >= 0 else "🔴"
            sign = "+" if change_val >= 0 else ""
            change_int = round(change_val)
            parts.append(f"5m: {sign}{change_int}{emoji}")
        except (ValueError, TypeError):
            pass
    
    # Always return the line (at minimum "Holders [count]")
    separator = " | "
    return separator.join(parts)


def format_scan_photo_caption(result: ScanResponse, max_length: int = 1024) -> str:
    """
    Format scan result: KERO INTEL header (no standalone Score block), then tree layout.
    Header → address → 📈 Chart (├└) → 🛡️ Detector (├└) → 🌐 Social.
    Never raises: on any error returns a structured fallback.
    """
    try:
        o = result.overview
        m = result.market
        if not o or not m:
            return _fallback_scan_caption(result, max_length)

        v = SEP_VERTICAL
        d = MOBILE_DATA_DIVIDER

        def code(val: str) -> str:
            return code_html(val) if val is not None else "<code>—</code>"

        symbol = (o.symbol or "???").upper()[:12]
        age_str = format_age(result.token_age_seconds)
        age_display = f"{age_str} old" if age_str else "—"
        chain_str = _chain_display(getattr(result, "chain", None))
        addr = (getattr(result, "address", None) or "").strip()

        # Bond progress (Pump): BOND [▰▰▰▰▱▱▱▱▱▱] 40% or [▰…] 🔥 100% when bonded
        meme_info = getattr(result, "meme_info", None)
        bond_pct = float(meme_info.progress_percent) if meme_info and meme_info.progress_percent is not None else None
        bond_bar = bonding_bar(bond_pct, 10)
        bond_str = f"{int(bond_pct)}%" if bond_pct is not None else "—"
        bonded = bond_pct is not None and bond_pct >= 99.9
        bond_display = ("🔥 " if bonded else "") + (code_bold_html(bond_str) if bond_str else code_bold_html("—"))

        # Market
        mc_value = m.market_cap or m.fully_diluted_valuation
        mc_str = format_number(mc_value) if mc_value else "$0"
        vol_str = format_number(m.volume_24h) if m.volume_24h else "$0"
        pct_1h = float(m.price_change_1h) if m.price_change_1h is not None else None
        if pct_1h is not None:
            emoji_1h = "🟢" if pct_1h >= 0 else "🔴"
            sign = "+" if pct_1h >= 0 else ""
            price_1h_str = f"{emoji_1h} {sign}{pct_1h:.0f}%"
        else:
            price_1h_str = "◐"
        buy_24h = int(m.buy_24h or 0)
        sell_24h = int(m.sell_24h or 0)
        total_bs = buy_24h + sell_24h
        pct_buys = f"{int((buy_24h / total_bs) * 100)}%" if total_bs else "—"
        # ATH from price_history
        ph = getattr(result, "price_history", None)
        ath_mc = ph.ath_mc if ph and getattr(ph, "ath_mc", None) is not None else None
        from_ath = ph.from_ath_percentage if ph and getattr(ph, "from_ath_percentage", None) is not None else None
        ath_str = format_number(ath_mc) if ath_mc else "—"
        if from_ath is not None:
            emoji_ath = "🟢" if float(from_ath) >= 0 else "🔴"
            sign_ath = "+" if float(from_ath) >= 0 else ""
            from_ath_str = f"{emoji_ath} {sign_ath}{float(from_ath):.0f}%"
        else:
            from_ath_str = "—"

        # Detector: Insider, Snipers, Bundled, Dev, Top10 (placeholders when quick_scan / lazy load)
        quick_scan = getattr(result, "quick_scan", False)
        placeholder = code_bold_html("Scanning...") if quick_scan else None
        insider_emoji = "⚪"
        insider_label = "—"
        sniper_pct_initial = 0.0
        sniper_pct_current = 0.0
        sniper_count = 0
        left_pct = "—"
        if placeholder:
            insider_label = "Scanning..."
            left_pct = "Scanning..."
        elif result.snipers:
            lvl = (result.snipers.insider_level or "").upper()
            insider_emoji = {"LOW": "🟢", "MEDIUM": "🟡", "HIGH": "🔴", "CRITICAL": "🚨"}.get(lvl, "⚪")
            insider_label = lvl if lvl else "—"
            sniper_pct_initial = float(result.snipers.block_zero_percentage or 0)
            sniper_pct_current = float(getattr(result.snipers, "left_percentage", 0) or 0)
            sniper_count = int(getattr(result.snipers, "block_zero_count", 0) or 0)
            left_val = getattr(result.snipers, "left_percentage", None)
            # Format insiders: show initial → current if both available
            if sniper_pct_initial > 0 and left_val is not None:
                left_pct = f"{sniper_pct_initial:.1f}%→{sniper_pct_current:.1f}%"
            elif left_val is not None:
                left_pct = f"{sniper_pct_current:.1f}%"
            else:
                left_pct = "—"
        bundled_count = 0 if placeholder else (getattr(result.snipers, "bundled_wallets", 0) or 0)
        bundled_current = None if placeholder else getattr(result.snipers, "bundled_percentage", None)
        bundled_initial = None if placeholder else getattr(result.snipers, "bundled_initial_percentage", None)
        if placeholder:
            bundled_pct = "Scanning..."
        elif bundled_initial is not None and bundled_current is not None:
            bundled_pct = f"{float(bundled_initial):.1f}%→{float(bundled_current):.1f}%"
        elif bundled_current is not None:
            bundled_pct = f"{float(bundled_current):.1f}%"
        else:
            bundled_pct = "0.0%"
        # Dev holdings formatting: ⧉ initial% → current% + SOL balance
        dev_display = "Scanning..." if placeholder else "—"
        if not placeholder and result.dev:
            current_pct = float(result.dev.token_percentage or 0)
            initial_pct = float(result.dev.initial_percentage) if result.dev.initial_percentage is not None else None
            
            sol_balance_str = "—"
            if result.dev.sol_balance is not None:
                sol_val = float(result.dev.sol_balance)
                if sol_val > 0:
                    sol_balance_str = f"{int(round(sol_val))} ◎"
            
            if initial_pct is not None:
                # Show initial → current with arrow indicating direction
                if current_pct < initial_pct:
                    arrow = "↓"  # Sold (decreased)
                elif current_pct > initial_pct:
                    arrow = "↑"  # Bought more (increased)
                else:
                    arrow = "→"  # Same
                dev_display = f"⧉ {code_bold_html(f'{initial_pct:.0f}%')} {arrow} {code_bold_html(f'{current_pct:.0f}%')} + {sol_balance_str}"
            elif current_pct > 0:
                dev_display = f"⧉ {code_bold_html(f'{current_pct:.0f}%')} + {sol_balance_str}"
            else:
                dev_display = f"⧉ {code_bold_html('0%')} + {sol_balance_str}"
        top10_pct = "Scanning..." if placeholder else "—"
        if not placeholder and result.security:
            top10_val = getattr(result.security, "top_10_holder_percentage", None)
            if top10_val is not None:
                top10_pct = f"{float(top10_val):.1f}%"

        # Social: only show icons that have a URL; if none, show NONE
        social = result.social
        def _link_part(url: str, label: str) -> str:
            # Use only the label as clickable text - Telegram renders links better this way
            return f'<a href="{escape_html_attr(url)}">{label}</a>'

        def _has_url(url: str | None) -> bool:
            return bool(url and (url.startswith("http://") or url.startswith("https://")))

        x_url = getattr(social, "twitter", None) if social else None
        tg_url = getattr(social, "telegram", None) if social else None
        web_url = getattr(social, "website", None) if social else None
        tg_members = getattr(social, "telegram_members", None) if social else None

        parts = []
        if _has_url(x_url):
            parts.append(_link_part(x_url, "𝕏"))
        if _has_url(tg_url):
            label = f"💬 ({tg_members})" if tg_members is not None and tg_members >= 0 else "💬"
            parts.append(_link_part(tg_url, label))
        if _has_url(web_url):
            parts.append(_link_part(web_url, "🌐"))

        links_display = "❌ None" if not parts else f" {v} ".join(parts)
        pulse_str = "Coming Soon"

        # Dead token detection: no buys in 5m, MC at launch level (3.5k-4k), < 5 holders
        is_dead = False
        if not placeholder and m:
            buy_5m = getattr(m, "buy_5m", None)
            mc_value = m.market_cap or m.fully_diluted_valuation
            holder_count_val = None
            if result.overview and result.overview.holder_count is not None:
                holder_count_val = result.overview.holder_count
            elif result.holders:
                holder_count_val = len(result.holders)
            
            # Check dead token conditions
            if buy_5m is not None and buy_5m == 0:  # No buys in last 5m
                if mc_value is not None:
                    mc_float = float(mc_value)
                    # Market cap between 3.5k-4k (back to launch level)
                    if 3500 <= mc_float <= 4000:
                        # Less than 5 holders
                        if holder_count_val is not None and holder_count_val < 5:
                            is_dead = True

        # Risk verdict line (once, after header) - dynamic based on actual data
        if placeholder:
            risk_verdict = f"{code_bold_html('Scanning...')}"
        elif is_dead:
            # If token is dead, just show DEAD
            risk_verdict = f"💀 {code_bold_html('DEAD')}"
        else:
            # Build dynamic risk description based on actual data
            risk_parts = []
            
            # Add insider level if available
            if insider_label and insider_label != "—":
                risk_parts.append(f"{insider_emoji} {code_bold_html(insider_label)}")
            
            # Add sniper info if significant (use initial percentage for risk verdict)
            if sniper_pct_initial > 0:
                risk_parts.append(f"{sniper_pct_initial:.1f}% snipers")
            
            # Add bundled wallets if significant
            if bundled_count > 0 and bundled_current is not None:
                bundled_val = float(bundled_current)
                if bundled_val > 0.5:  # Only show if > 0.5%
                    risk_parts.append(f"{bundled_val:.1f}% bundled")
            
            # Add dev holdings if significant
            if result.dev:
                dev_pct = float(result.dev.token_percentage or 0)
                if dev_pct > 1.0:  # Only show if dev holds > 1%
                    risk_parts.append(f"{dev_pct:.0f}% dev")
            
            if risk_parts:
                risk_verdict = " | ".join(risk_parts)
            else:
                # Fallback if no significant risks detected
                risk_verdict = f"{insider_emoji} {code_bold_html(insider_label)}" if insider_label and insider_label != "—" else f"{insider_emoji} {code_bold_html('LOW')}"

        # Holder count: prefer total count from API, fallback to list length or unique wallets 24h
        holder_count = ""
        if placeholder:
            holder_count = code_bold_html("Scanning...")
        else:
            # First try to get total holder count from overview (from Birdeye API)
            total_count = getattr(result.overview, "holder_count", None) if result.overview else None
            if total_count is not None:
                holder_count = code_bold_html(str(total_count))
            elif result.holders:
                # Fallback to list length (limited to top N holders)
                holder_count = code_bold_html(str(len(result.holders)))
            else:
                # Last resort: unique wallets in 24h
                uw = getattr(m, "unique_wallets_24h", None)
                holder_count = code_bold_html(str(uw)) if uw is not None else "—"

        # Bundles display - show launch → current percentage comparison
        if placeholder:
            bundles_display = "Scanning..."
        elif bundled_initial is not None and bundled_current is not None:
            initial_val = float(bundled_initial)
            current_val = float(bundled_current)
            # Determine arrow direction
            if current_val < initial_val:
                arrow = "↓"  # Decreased
            elif current_val > initial_val:
                arrow = "↑"  # Increased
            else:
                arrow = "→"  # Same
            bundles_display = f"{initial_val:.1f}% {arrow} {current_val:.1f}%"
        elif bundled_current is not None:
            bundles_display = f"{float(bundled_current):.1f}%"
        elif bundled_count > 0:
            bundles_display = "0.0%"  # Fallback if percentage not available
        else:
            bundles_display = "None"

        lines = [
            f"🛡 <b>KERO INTEL × ${code_bold_html(symbol)} ({chain_str})</b>",
            code_html(addr) if addr else "<code>—</code>",
            f"⏱️ Age: {code_bold_html(age_display)} | Bond {bond_display}",
            f"⚠️ <b>Kero Verdict:</b> {risk_verdict}",
            "",
            "─ <b>MARKET</b> ─",
            f"MC {code_bold_html(mc_str)} | 1h {price_1h_str}",
            f"ATH {code_bold_html(ath_str)} ({from_ath_str})",
            f"Vol {code_bold_html(vol_str)} | Buys {code_bold_html(pct_buys)} ({code_bold_html(str(buy_24h))}/{code_bold_html(str(sell_24h))})",
        ]
        
        # Add combined unique wallets and holders line
        wallets_holders_line = _format_unique_wallets_and_holders_line(m, holder_count, placeholder)
        if wallets_holders_line:
            lines.append(wallets_holders_line)
        
        lines.extend([
            "",
            "─ <b>RISK</b> ─",
            f"Snipes ◈ " + (code_bold_html(left_pct) if not placeholder else code_bold_html("Scanning...")),
            f"Top10 {code_bold_html(top10_pct)}",
            f"Dev {dev_display}",
            f"Dev ≡ {code_bold_html(bundles_display)}",
            "",
            "─ <b>LINKS</b> ─",
            f"{links_display}",
        ])
        caption = "\n".join(lines)
        # Reserve space for Braille padding added by force_full_width_caption; no footer suffix
        caption = truncate_caption_safe(
            caption,
            max_total=TELEGRAM_CAPTION_LIMIT,
            reserve=38,
            suffix="",
        )
        return force_full_width_caption(caption)
    except Exception as e:
        logger.warning("Scan caption format failed, using fallback: %s", e, exc_info=True)
        return _fallback_scan_caption(result, max_length)


def _fallback_scan_caption(result: ScanResponse, max_length: int = 1024) -> str:
    """Structured fallback when format_scan_photo_caption fails — compressed KERO INTEL layout."""
    try:
        o = getattr(result, "overview", None)
        symbol = (getattr(o, "symbol", None) or "???").upper()[:12] if o else "?"
        addr = (getattr(result, "address", None) or "").strip()
        age_str = format_age(getattr(result, "token_age_seconds", None))
        age_display = f"{age_str} old" if age_str else "—"
        chain_str = _chain_display(getattr(result, "chain", None))
        ph = code_bold_html("—")
        age_ph = code_bold_html(age_display) if age_display != "—" else ph
        lines = [
            f"🛡 <b>KERO INTEL × ${code_bold_html(symbol)} ({chain_str})</b>",
            code_html(addr) if addr else "<code>—</code>",
            f"⏱️ Age: {age_ph} | Bond {ph}",
            f"⚠️ <b>Kero Verdict:</b> {ph}",
            "",
            "─ <b>MARKET</b> ─",
            f"MC {ph} | 1h {ph}",
            f"ATH {ph} ({ph})",
            f"Vol {ph} | Buys {ph} ({ph}/{ph}) | Holders {ph}",
            "",
            "─ <b>RISK</b> ─",
            f"Snipes ◈ {ph}",
            f"Top10 {ph}",
            f"Dev ⧉ {ph}",
            f"Dev ≡ {ph}",
            "",
            "─ <b>LINKS</b> ─",
            f"❌ None",
        ]
        caption = "\n".join(lines)
        caption = truncate_caption_safe(
            caption,
            max_total=TELEGRAM_CAPTION_LIMIT,
            reserve=38,
            suffix="",
        )
        return force_full_width_caption(caption)
    except Exception as e:
        logger.warning("Fallback caption failed: %s", e)
        addr = (getattr(result, "address", None) or "?")[:44]
        return f"👥 Scan result\n{code_html(addr)}\n\n<i>Tap buttons for details • @KeroScanner</i>"


LOADING_PLACEHOLDER = "◐"

# Animated ASCII for loading: braille spinner (cycles every frame)
SPINNER_FRAMES = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]


def _spinner_char(spinner_index: int = 0) -> str:
    """Current frame of loading spinner."""
    return SPINNER_FRAMES[spinner_index % len(SPINNER_FRAMES)]


def format_loading_photo_caption(
    chain: str,
    address: str,
    step: str = "Scanning...",
    *,
    name: str | None = None,
    symbol: str | None = None,
    age_str: str | None = None,
    mc_str: str | None = None,
    price_1h_str: str | None = None,
    vol_str: str | None = None,
    bond_str: str | None = None,
    buy_24h: str | None = None,
    sell_24h: str | None = None,
    pct_buys: str | None = None,
    spinner_index: int = 0,
    max_length: int = 1024,
) -> str:
    """
    Loading caption: same compressed layout as final scan card.
    Optional market fields (mc_str, price_1h_str, vol_str, bond_str, etc.) fill in as we get them.
    Address is in <code> so it stays scannable/copyable while loading.
    """
    addr = (address or "").strip()
    spin = _spinner_char(spinner_index)
    chain_str = _chain_display(chain) if chain else "SOL"
    title_symbol = (symbol or spin).upper()[:12] if symbol else spin
    age = (age_str or spin).strip() if (age_str or spin) else spin

    ph = code_bold_html(spin)
    age_display = code_bold_html(age) if age_str else ph
    bond_display = (code_bold_html(bond_str) if bond_str else ph)
    mc_display = (code_bold_html(mc_str) if mc_str else ph)
    vol_display = (code_bold_html(vol_str) if vol_str else ph)
    buy_display = (code_bold_html(buy_24h) if buy_24h else ph)
    sell_display = (code_bold_html(sell_24h) if sell_24h else ph)
    pct_display = (code_bold_html(pct_buys) if pct_buys else ph)
    # Scannable address: always in <code> for copy/QR
    addr_code = code_html(addr) if addr else ph

    lines = [
        f"🛡 <b>KERO INTEL × ${code_bold_html(title_symbol)} ({chain_str})</b>",
        addr_code,
        f"⏱️ Age: {age_display} | Bond {bond_display}",
        f"⚠️ <b>Kero Verdict:</b> {ph}",
        "",
        "─ <b>MARKET</b> ─",
        f"MC {mc_display} | 1h {price_1h_str or ph}",
        f"ATH {ph} ({ph})",
        f"Vol {vol_display} | Buys {pct_display} ({buy_display}/{sell_display}) | Holders {ph}",
        "",
        "─ <b>RISK</b> ─",
        f"Snipes ◈ {ph}",
        f"Top10 {ph}",
        f"Dev ⧉ {ph}",
        f"Dev ≡ {ph}",
        "",
        "─ <b>LINKS</b> ─",
        f"❌ None",
        "",
        f"<i>{spin} {step}</i>",
    ]
    caption = "\n".join(lines)
    caption = truncate_caption_safe(caption, max_total=TELEGRAM_CAPTION_LIMIT)
    return force_full_width_caption(caption)
