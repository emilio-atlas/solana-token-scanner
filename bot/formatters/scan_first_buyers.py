"""
First 10 Buyers detail formatter — same style as Holders: block headers, ├└ tree, one line per metric.
"""

from app.core.constants import get_chain_symbol
from app.models.responses import ScanResponse
from bot.formatters.message_formatter import force_full_width, code_bold_html, code_html, escape_html_attr
from bot.formatters.scan_helpers import format_age, get_solscan_url
from bot.formatters.scan_layout import SEP_VERTICAL

v = SEP_VERTICAL

# After this age (hours), first-buyer sells are less critical (same as scan_risk)
AGE_OK_HOURS = 6


def _code(val: str | None) -> str:
    return code_html(val) if val is not None else "<code>—</code>"


def format_first_buyers_detail(result: ScanResponse, show_all_first_buyers: bool = False) -> str:
    """
    First 10 Buyers: header → name/age → code(addr) → [ RETENTION ] → [ BUYER LIST ] → [ DISTRIBUTION ] → legend.
    Same structure as Holders; no redundant Held/Added/Partial/Sold at top (only in distribution at bottom).
    """
    o = result.overview
    total_supply = float(o.total_supply) if o and o.total_supply else None
    buyers = result.first_buyers or []

    addr = (getattr(result, "address", None) or "").strip()
    symbol = (o.symbol or "???").upper()[:12]
    name = (o.name or "?").strip()
    age_sec = getattr(result, "token_age_seconds", None)
    age_str = format_age(age_sec)
    age_display = f"{age_str} old" if age_str and age_str != "?" else "—"

    lines = [
        f"🎯 <b>FIRST 10 BUYERS:</b> ${code_bold_html(symbol)}",
        f"{name} ({code_bold_html('$' + symbol)})  {age_display}",
        _code(addr),
        "",
    ]

    if not buyers:
        lines.append("<i>No first buyer data available.</i>")
        return force_full_width("\n".join(lines))

    all_first_20 = buyers[:20]
    top_n = 20 if show_all_first_buyers else 10
    display_buyers = all_first_20[:top_n]

    sum_init = 0.0
    sum_curr = 0.0
    held = 0
    added = 0
    partial = 0
    sold = 0
    n_block0 = 0
    n_fresh = 0
    for b in all_first_20:
        init_val = getattr(b, "initial_percentage", None)
        if init_val is not None:
            sum_init += float(init_val)
        elif total_supply and b.amount_tokens:
            sum_init += float(b.amount_tokens) / total_supply * 100
        sum_curr += float(b.current_percentage or 0)
        if b.status == "hold":
            held += 1
        elif b.status == "add":
            added += 1
        elif b.status == "partial":
            partial += 1
        else:
            sold += 1
        if b.is_block_zero:
            n_block0 += 1
        if b.is_fresh_wallet:
            n_fresh += 1

    init_pct = sum_init
    curr_pct = sum_curr
    retention = (curr_pct / init_pct * 100) if init_pct > 0 else 0
    age_ok = age_sec is not None and age_sec >= AGE_OK_HOURS * 3600
    if retention >= 50:
        ret_status = "🟢 HEALTHY"
    elif retention >= 20:
        ret_status = "🟡 MODERATE"
    elif retention >= 5:
        ret_status = "🟠 WEAK"
    else:
        ret_status = "🟡 LATE SELLS" if age_ok else "🔴 SOLD"
    diamond_pct = ((held + added) / len(all_first_20) * 100) if all_first_20 else 0
    if age_ok:
        score = min(100, int((retention * 0.3) + (diamond_pct * 0.7)))
    else:
        score = min(100, int((retention * 0.5) + (diamond_pct * 0.5)))

    # Single block: retention + score (no duplicate risk block)
    lines.append("[ 🛡 <b>RETENTION</b> ]")
    lines.append("<i>First 20 buyers: how much they kept vs sold</i>")
    lines.append(f"├ <b>Supply held:</b> <b>{init_pct:.2f}%</b> at buy → <b>{curr_pct:.2f}%</b> now")
    lines.append(f"├ <b>Still holding:</b> <b>{retention:.0f}%</b> kept {ret_status}")
    lines.append(f"├ <b>Score:</b> <b>{score}</b>/100")
    creator_note = " (incl. creator)" if result.snipers and getattr(result.snipers, "creator_is_block_zero", False) else ""
    lines.append(f"├ <b>Bought at launch:</b> <b>{n_block0}</b> of first 20{creator_note}")
    lines.append(f"└ <b>New wallets:</b> <b>{n_fresh}</b> of first 20")
    lines.append("")

    # [ 📋 BUYER LIST ] — compact one-line per buyer (fits phone screen)
    # Format: 🌕0.2%→0.2%┃$58┃◎0.07┃[P/L +$X]┃ addr. $ = buy size; P/L = realized profit when available (wallet-level).
    # Only first 10 buyers get status from _update_first_buyer_statuses; infer from current/initial % for the rest so we never show ❓.
    market = result.market
    price = float(market.price_usd) if market and market.price_usd else 0
    status_map = {"hold": "🌕", "add": "🌖", "partial": "🌗", "exit": "🌑"}
    status_aliases = {"sold": "exit", "holding": "hold", "part": "partial", "partial_sell": "partial", "added": "add", "unknown": None}
    chain_sym = get_chain_symbol(getattr(result, "chain", "solana") or "solana")

    def _status_emoji(buyer) -> str:
        raw = (getattr(buyer, "status", None) or "").strip().lower()
        key = status_aliases.get(raw, raw) if raw else None
        if key and key in status_map:
            return status_map[key]
        # Infer from current_percentage vs initial: avoid ❓ so all clients render a moon
        init_pct_val = getattr(buyer, "initial_percentage", None)
        curr_pct = float(buyer.current_percentage or 0)
        if init_pct_val is not None:
            init_pct = float(init_pct_val)
        elif total_supply and buyer.amount_tokens:
            init_pct = float(buyer.amount_tokens) / total_supply * 100
        else:
            init_pct = curr_pct
        if curr_pct <= 0:
            return status_map["exit"]
        if init_pct > 0 and curr_pct >= init_pct * 0.99:
            return status_map["hold"] if curr_pct <= init_pct * 1.01 else status_map["add"]
        return status_map["partial"]

    lines.append("[ 📋 <b>BUYER LIST</b> ]")
    for buyer in display_buyers:
        status = _status_emoji(buyer)
        badges = ""
        if buyer.is_block_zero:
            badges += "🎯"
        if buyer.is_fresh_wallet:
            badges += "🆕"
        if getattr(buyer, "is_smart_money", False):
            badges += "💎"

        init_pct_val = getattr(buyer, "initial_percentage", None)
        if init_pct_val is not None:
            ip = float(init_pct_val)
        elif total_supply and buyer.amount_tokens:
            ip = float(buyer.amount_tokens) / total_supply * 100
        else:
            ip = float(buyer.current_percentage or 0)
        cp = float(buyer.current_percentage or 0)

        if buyer.status == "exit":
            pct_str = f"{ip:.2f}%→0%"
        else:
            pct_str = f"{ip:.2f}%→{cp:.2f}%"

        usd_val = float(buyer.amount_usd or 0) if getattr(buyer, "amount_usd", None) is not None else (float(buyer.amount_tokens or 0) * price if total_supply else 0)
        if usd_val >= 1_000_000:
            usd_str = f"${usd_val/1_000_000:.1f}M"
        elif usd_val >= 1_000:
            usd_str = f"${usd_val/1_000:.1f}K"
        else:
            usd_str = f"${usd_val:.0f}"
        sol_val = float(buyer.amount_sol) if getattr(buyer, "amount_sol", None) is not None else None
        sol_str = f"◎{sol_val:.2f}" if sol_val is not None else "◎—"

        # Per-token PnL (Birdeye list_wallet): sold amount + realized profit when available
        sold_usd = getattr(buyer, "pnl_sold_usd", None)
        pnl_usd = getattr(buyer, "pnl_realized_usd", None)
        extra = []
        if sold_usd is not None and sold_usd != 0:
            if sold_usd >= 1_000_000:
                extra.append(f"Sold ${sold_usd/1_000_000:.1f}M")
            elif sold_usd >= 1_000:
                extra.append(f"Sold ${sold_usd/1_000:.1f}K")
            else:
                extra.append(f"Sold ${sold_usd:.0f}")
        if pnl_usd is not None and pnl_usd != 0:
            sign = "+" if pnl_usd > 0 else ""
            if abs(pnl_usd) >= 1_000_000:
                extra.append(f"P/L {sign}${pnl_usd/1_000_000:.1f}M")
            elif abs(pnl_usd) >= 1_000:
                extra.append(f"P/L {sign}${pnl_usd/1_000:.1f}K")
            else:
                extra.append(f"P/L {sign}${pnl_usd:.0f}")
        pnl_sold_str = v.join(extra) if extra else ""

        addr_short = f"{buyer.address[:4]}...{buyer.address[-4:]}"
        link = get_solscan_url(buyer.address)
        addr_link = f'<a href="{escape_html_attr(link)}">{addr_short}</a>'
        parts = [status + pct_str, usd_str, sol_str]
        if pnl_sold_str:
            parts.append(pnl_sold_str)
        parts.append(" " + addr_link + badges)
        line = v.join(parts)
        lines.append(line)

    lines.append("<i>(Click wallet for Solscan. $ = buy size. Sold/P/L = per-token when available.)</i>")
    if show_all_first_buyers and len(buyers) > 20:
        lines.append(f"<i>+{len(buyers) - 20} more</i>")
    lines.append("")

    # [ 🌕 DISTRIBUTION ] — one line per status (Held, Added, Partial, Sold)
    lines.append("[ 🌕 <b>DISTRIBUTION</b> ]")
    lines.append(f"├ 🌕 Held {v} <b>{held}</b>")
    lines.append(f"├ 🌖 Added {v} <b>{added}</b>")
    lines.append(f"├ 🌗 Partial {v} <b>{partial}</b>")
    lines.append(f"└ 🌑 Sold {v} <b>{sold}</b>")

    if result.snipers:
        snp = result.snipers
        level_emoji = {"LOW": "🟢", "MEDIUM": "🟡", "HIGH": "🔴", "CRITICAL": "🚨"}.get(snp.insider_level, "❓")
        lines.append("")
        lines.append(f"[ 🛡 <b>INSIDER RISK</b> ]")
        lines.append(f"└ {level_emoji} <b>{snp.insider_level}</b>")

    lines.append("")
    lines.append("🎯 Bought at launch · 🆕 New wallet · 💎 Smart Money")

    return force_full_width("\n".join(lines))
