"""
Holders detail formatter — same style as Chart/Security: header → code(addr) → blocks with ├└, ┃.
"""

from app.core.constants import get_chain_symbol
from app.models.responses import ScanResponse
from bot.formatters.message_formatter import force_full_width, code_bold_html, code_html, escape_html_attr
from bot.formatters.scan_helpers import format_age, format_number, get_solscan_url
from bot.formatters.scan_layout import SEP_VERTICAL
from bot.formatters.scan_risk import get_risk_assessment_lines

v = SEP_VERTICAL

LP_PATTERNS = ["5Q544", "675kP", "7Yttt", "Ce6TQ", "6EF8r", "39azU", "whirL", "LBUZk"]


def _code(val: str | None) -> str:
    return code_html(val) if val is not None else "<code>—</code>"


def _is_lp_address(addr: str, pct: float) -> bool:
    if pct > 40:
        return True
    return any((addr or "").startswith(p) for p in LP_PATTERNS)


def _tier_emoji(h, price: float) -> str:
    sol = float(h.sol_balance) if getattr(h, "sol_balance", None) is not None else None
    if sol is not None:
        if sol >= 500:
            return "🐋"
        if sol >= 250:
            return "🦈"
        if sol >= 100:
            return "🐬"
        if sol >= 10:
            return "🐟"
        return "🦐"
    bal = float(h.balance) if h.balance else 0
    uv = bal * price
    if uv >= 100000:
        return "🐋"
    if uv >= 50000:
        return "🦈"
    if uv >= 25000:
        return "🐬"
    if uv >= 5000:
        return "🐟"
    return "🦐"


def format_holders_detail(result: ScanResponse, show_all_holders: bool = False) -> str:
    """
    Holders view: HOLDERS header → Risk Assessment → Top Holders (tree) → Distribution → legend.
    Same styling as Chart/Security: code_bold_html, ┃, ├└.
    """
    o = result.overview
    sec = result.security
    market = result.market
    price = float(market.price_usd) if market and market.price_usd else 0
    addr = (getattr(result, "address", None) or "").strip()
    symbol = (o.symbol or "???").upper()[:12]
    name = (o.name or "?").strip()
    age_sec = getattr(result, "token_age_seconds", None)
    age_str = format_age(age_sec)
    age_display = f"{age_str} old" if age_str and age_str != "?" else "—"

    first_buyer_map = {}
    if result.first_buyers:
        for fb in result.first_buyers:
            first_buyer_map[fb.address] = fb

    lines = [
        "👥 <b>HOLDERS</b>",
        f"{name} ({code_bold_html('$' + symbol)})  {age_display}",
        _code(addr),
        "",
    ]

    risk_lines = get_risk_assessment_lines(result, "holders")
    if risk_lines:
        lines.extend(risk_lines)
        lines.append("")

    # [ 📊 TOP HOLDERS ]
    if result.holders:
        filtered = [h for h in result.holders if not _is_lp_address((h.address or "").strip(), float(h.percentage or 0))]
        whale_count = shark_count = dolphin_count = fish_count = shrimp_count = 0
        for h in filtered:
            sol = float(h.sol_balance) if getattr(h, "sol_balance", None) is not None else None
            if sol is not None:
                if sol >= 500:
                    whale_count += 1
                elif sol >= 250:
                    shark_count += 1
                elif sol >= 100:
                    dolphin_count += 1
                elif sol >= 10:
                    fish_count += 1
                else:
                    shrimp_count += 1
            else:
                bal = float(h.balance) if h.balance else 0
                uv = bal * price
                if uv >= 100000:
                    whale_count += 1
                elif uv >= 50000:
                    shark_count += 1
                elif uv >= 25000:
                    dolphin_count += 1
                elif uv >= 5000:
                    fish_count += 1
                else:
                    shrimp_count += 1

        top_n = 20 if show_all_holders else 10
        display_holders = filtered[:top_n]

        chain_sym = get_chain_symbol(getattr(result, "chain", "solana") or "solana")
        lines.append("[ 📊 <b>TOP HOLDERS</b> ]")
        for i, h in enumerate(display_holders):
            prefix = "└" if i == len(display_holders) - 1 else "├"
            addr_str = (h.address or "").strip()
            addr_short = f"{addr_str[:4]}...{addr_str[-4:]}" if len(addr_str) >= 8 else addr_str
            pct = float(h.percentage or 0)
            bal = float(h.balance or 0)
            usd_val = bal * price
            if usd_val >= 1_000_000:
                usd_str = f"${usd_val/1_000_000:.1f}M"
            elif usd_val >= 1_000:
                usd_str = f"${usd_val/1_000:.1f}K"
            else:
                usd_str = f"${usd_val:.0f}"
            sol_bal = float(h.sol_balance) if getattr(h, "sol_balance", None) is not None else None
            if sol_bal is not None:
                sol_str = f"◎{sol_bal:.2f} {chain_sym}"
            else:
                sol_str = "◎—"
            tier = _tier_emoji(h, price)
            link = get_solscan_url(addr_str)
            addr_link = f'<a href="{escape_html_attr(link)}">{addr_short}</a>'
            line = f"{prefix} {tier} <b>{pct:.1f}%</b> {v} <b>{usd_str}</b> {v} <b>{sol_str}</b> {v} {addr_link}"
            lines.append(line)
        lines.append("<i>(Click wallet to view on Solscan)</i>")
        lines.append("")

        # [ 📈 DISTRIBUTION ] — one line per tier (SOL balance bands)
        lines.append("[ 📈 <b>DISTRIBUTION</b> ]")
        dolphin_and_fish = dolphin_count + fish_count
        lines.append(f"├ 🐋 Whale 500+ SOL {v} <b>{whale_count}</b>")
        lines.append(f"├ 🦈 Shark 250+ SOL {v} <b>{shark_count}</b>")
        lines.append(f"├ 🐬 Dolphin 100+ SOL {v} <b>{dolphin_and_fish}</b>")
        lines.append(f"└ 🦐 Shrimp &lt;100 SOL {v} <b>{shrimp_count}</b>")
    else:
        lines.append("<i>No holder data available.</i>")

    lines.append("")
    lines.append("🎯 Sniper · 🆕 Fresh · 💎 Smart Money")

    return force_full_width("\n".join(lines))
