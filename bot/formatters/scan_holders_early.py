"""
Fused Holders & Early Buyers view — one overview with HOLDER RISK, EARLY BUYER RETENTION, TOP HOLDERS (5), DISTRIBUTION.
When opened, sub-buttons SNIPERS and TOP HOLDERS lead to the detailed views.
"""

from app.core.constants import get_chain_symbol
from app.models.responses import ScanResponse
from bot.formatters.message_formatter import force_full_width, code_html
from bot.formatters.scan_helpers import format_age

# Reuse tier/LP logic from scan_holders (duplicated to avoid circular import)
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


def _top10_risk_label(pct: float) -> tuple[str, str]:
    """Return (risk_label, emoji) for Top 10 % concentration."""
    if pct <= 15:
        return "HEALTHY", "🟢"
    if pct <= 22:
        return "MODERATE", "🟡"
    if pct <= 30:
        return "CONCENTRATED", "🟠"
    return "HIGH", "🔴"


def _escape_html(s: str) -> str:
    if not s:
        return ""
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def format_holders_early_detail(result: ScanResponse) -> str:
    """
    Fused view: 👥 HOLDERS & EARLY BUYERS — $SYMBOL (CHAIN), then
    ─ HOLDER RISK ─, ─ EARLY BUYER RETENTION ─, ─ TOP HOLDERS ─ (5), ─ DISTRIBUTION ─, footer.
    """
    o = result.overview
    sec = result.security
    market = result.market
    price = float(market.price_usd) if market and market.price_usd else 0
    addr = (getattr(result, "address", None) or "").strip()
    symbol = (o.symbol or "???").upper()[:12]
    chain = getattr(result, "chain", None) or ""
    chain_display = chain.upper()[:3] if chain else ""
    chain_part = f" ({chain_display})" if chain_display else ""
    age_sec = getattr(result, "token_age_seconds", None)
    age_str = format_age(age_sec)
    age_display = f"{age_str} old" if age_str and age_str != "?" else "—"
    symbol_safe = _escape_html(symbol)

    lines = [
        f"👥 <b>HOLDERS & EARLY BUYERS — ${symbol_safe}{chain_part}</b>",
        f"⏱️ Age: {age_display}",
        _code(addr),
        "",
    ]

    # ─ HOLDER RISK ─
    lines.append("<b>─ HOLDER RISK ─</b>")
    top10 = float(sec.top_10_holder_percentage) if sec and sec.top_10_holder_percentage is not None else None
    holder_score = None
    if getattr(result, "scores", None) and result.scores.holder_score is not None:
        holder_score = int(float(result.scores.holder_score))
    if top10 is not None:
        risk_label, risk_emoji = _top10_risk_label(top10)
        lines.append(f"Top 10: {risk_emoji} {top10:.1f}% ({risk_label})")
    if holder_score is not None:
        lines.append(f"Holder score: {holder_score}/100")
    if top10 is None and holder_score is None:
        lines.append("—")
    lines.append("")

    # ─ EARLY BUYER RETENTION ─
    lines.append("<b>─ EARLY BUYER RETENTION ─</b>")
    buyers = result.first_buyers or []
    total_supply = float(o.total_supply) if o and o.total_supply else None
    all_first_20 = buyers[:20]
    sum_init = sum_curr = 0.0
    held = added = partial = sold = 0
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
    retention = (sum_curr / sum_init * 100) if sum_init > 0 else 0
    age_ok = age_sec is not None and age_sec >= 6 * 3600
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
        ret_score = min(100, int((retention * 0.3) + (diamond_pct * 0.7)))
    else:
        ret_score = min(100, int((retention * 0.5) + (diamond_pct * 0.5)))

    if all_first_20:
        lines.append(f"First 20 supply: {sum_init:.2f}% → {sum_curr:.2f}%")
        lines.append(f"Still holding: {retention:.0f}% {ret_status}")
        lines.append(f"Retention score: {ret_score}/100")
    else:
        lines.append("—")
    insider_level = None
    if result.snipers and getattr(result.snipers, "insider_level", None):
        insider_level = result.snipers.insider_level
        level_emoji = {"LOW": "🟢", "MEDIUM": "🟡", "HIGH": "🔴", "CRITICAL": "🚨"}.get(insider_level, "🟡")
        lines.append(f"Insider risk: {level_emoji} {insider_level}")
    else:
        lines.append("Insider risk: —")
    lines.append("")

    # ─ TOP HOLDERS ─ (5 lines, compact: tier pct | $val chain_sym addr_short)
    lines.append("<b>─ TOP HOLDERS ─</b>")
    chain_sym = get_chain_symbol(chain or "solana")
    filtered = []
    dolphin_count = fish_count = shrimp_count = 0
    if result.holders:
        filtered = [h for h in result.holders if not _is_lp_address((h.address or "").strip(), float(h.percentage or 0))]
        display_holders = filtered[:5]
        for h in display_holders:
            pct = float(h.percentage or 0)
            bal = float(h.balance or 0)
            usd_val = bal * price
            if usd_val >= 1_000_000:
                usd_str = f"${usd_val/1_000_000:.1f}M"
            elif usd_val >= 1_000:
                usd_str = f"${usd_val/1_000:.1f}K"
            else:
                usd_str = f"${usd_val:.0f}"
            addr_str = (h.address or "").strip()
            addr_short = f"{addr_str[:4]}...{addr_str[-4:]}" if len(addr_str) >= 8 else addr_str
            tier = _tier_emoji(h, price)
            lines.append(f"{tier} {pct:.1f}% | {usd_str} {chain_sym} {addr_short}")
        for h in filtered:
            sol = float(h.sol_balance) if getattr(h, "sol_balance", None) is not None else None
            if sol is not None:
                if sol >= 100:
                    dolphin_count += 1
                elif sol >= 10:
                    fish_count += 1
                else:
                    shrimp_count += 1
            else:
                bal = float(h.balance) if h.balance else 0
                uv = bal * price
                if uv >= 25000:
                    dolphin_count += 1
                elif uv >= 5000:
                    fish_count += 1
                else:
                    shrimp_count += 1
    else:
        lines.append("<i>No holder data.</i>")
    lines.append("")

    # ─ DISTRIBUTION ─ (Held/Partial/Sold + Dolphin/Shrimp)
    lines.append("<b>─ DISTRIBUTION ─</b>")
    lines.append(f"🌕 Held {held} | 🌗 Partial {partial} | 🌑 Sold {sold}")
    lines.append(f"🐬 Dolphin {dolphin_count} | 🦐 Shrimp {shrimp_count}")
    lines.append("")
    lines.append("🎯 Bought at launch · 🆕 Fresh · 💎 Smart Money")
    lines.append("<i>(Expand to view full buyer & wallet breakdown)</i>")

    return force_full_width("\n".join(lines))
