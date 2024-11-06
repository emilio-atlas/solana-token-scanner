"""
Main text formatter for scan results (GMGN-inspired tree style).
"""

from app.models.responses import ScanResponse
from bot.formatters.message_formatter import full_width_divider, force_full_width
from bot.formatters.scan_helpers import (
    format_age,
    format_number,
    score_bar,
    risk_emoji,
    get_pump_url,
    get_dexscreener_url,
    get_birdeye_url,
)


def format_scan_result(result: ScanResponse) -> str:
    """
    Format complete scan result - GMGN-inspired tree style.
    Uses ASCII tree arrows: ├ └ for organized sections.
    """
    o = result.overview
    m = result.market
    s = result.scores
    sec = result.security

    pump_url = get_pump_url(result.address)
    dex_url = get_dexscreener_url(result.chain, result.address)
    birdeye_url = get_birdeye_url(result.chain, result.address)
    bubble_url = f"https://app.bubblemaps.io/{result.chain}/{result.address}"

    lines = []

    div = full_width_divider()
    lines.append(f"🔥 <b>{o.name}</b> (${o.symbol})")
    lines.append(f"<code>{result.address}</code>")
    lines.append(div)

    age_str = format_age(result.token_age_seconds)
    mc_value = m.market_cap or m.fully_diluted_valuation
    mc_str = format_number(mc_value)
    liq_str = format_number(m.liquidity_usd)
    vol_str = format_number(m.volume_24h)

    lines.append("📐 <b>Info</b>")
    lines.append(f"├ Create: <code>{age_str}</code>")
    lines.append(f"├ MC: <code>{mc_str}</code>")
    lines.append(f"├ Liq: <code>{liq_str}</code> | Vol: <code>{vol_str}</code>")

    flags = []
    if sec.is_mint_revoked is True:
        flags.append("NoMint ✅")
    elif sec.is_mint_revoked is False:
        flags.append("Mint ❌")
    if sec.is_freeze_revoked is True:
        flags.append("NoFreeze ✅")
    elif sec.is_freeze_revoked is False:
        flags.append("Freeze ❌")
    if sec.is_mutable is False:
        flags.append("Immutable ✅")
    lines.append(f"└ {' '.join(flags)}")
    lines.append("")

    if result.dev:
        dev = result.dev
        dev_pct = float(dev.token_percentage)
        warning_str = ""
        if result.health and result.health.is_dead:
            warning_str = " 💀 DEAD"
        if result.dev.sold_all:
            warning_str = " ⚠️ SOLD"
        lines.append(f"😎 <b>Dev</b>{warning_str}")
        if dev.sold_all or dev_pct == 0:
            lines.append("├ Dev balance: ✅ <code>0%</code>")
        elif dev_pct < 1:
            lines.append(f"├ Dev balance: ✅ <code>{dev_pct:.2f}%</code>")
        elif dev_pct < 5:
            lines.append(f"├ Dev balance: 🟡 <code>{dev_pct:.1f}%</code>")
        else:
            lines.append(f"├ Dev balance: 🔴 <code>{dev_pct:.1f}%</code>")
        if result.dev_history and result.dev_history.total_tokens > 0:
            dh = result.dev_history
            lines.append(f"└ <code>{dh.total_tokens}</code> tokens (<code>{dh.alive_count}</code> alive)")
        else:
            top10_pct = float(sec.top_10_holder_percentage or 0)
            lines.append(f"└ Top10 holding: <code>{top10_pct:.1f}%</code>")
    lines.append("")

    if result.holders:
        lines.append("💰 <b>Top10 Holding</b>")
        holders_display = []
        start_idx = 0
        first_pct = float(result.holders[0].percentage) if result.holders else 0
        if first_pct > 50:
            lines.append(f"├ 💧 LP/Bonding: <code>{first_pct:.1f}%</code>")
            start_idx = 1
        for h in result.holders[start_idx:10]:
            pct = float(h.percentage) if h.percentage else 0
            holders_display.append(f"{pct:.1f}")
        if holders_display:
            lines.append(f"<code>{' | '.join(holders_display)}</code>")
    lines.append("")

    if result.first_buyers_summary:
        fb = result.first_buyers_summary
        if fb.total_analyzed > 0:
            curr_pct = float(fb.current_holding_pct)
            init_pct = float(fb.initial_holding_pct) if fb.initial_holding_pct else 0
            lines.append(f"🎯 <b>First {fb.total_analyzed} buyers</b>")
            lines.append(f"├ Current/Initial: <code>{curr_pct:.2f}%</code> / <code>{init_pct:.2f}%</code>")
            parts = []
            if result.snipers and result.snipers.block_zero_count > 0:
                creator_note = ", incl. creator" if getattr(result.snipers, "creator_is_block_zero", False) else ""
                parts.append(f"🎯 Sniper({result.snipers.block_zero_count}{creator_note})")
            if fb.still_holding > 0:
                parts.append(f"🌕 Hold({fb.still_holding})")
            if fb.added_more > 0:
                parts.append(f"🌖 Add({fb.added_more})")
            if fb.partially_sold > 0:
                parts.append(f"🌗 Part({fb.partially_sold})")
            if fb.fully_exited > 0:
                parts.append(f"🌑 Out({fb.fully_exited})")
            lines.append(f"└ {' '.join(parts)}")
    lines.append("")

    score = float(s.overall_score)
    bar = score_bar(score)
    emoji = risk_emoji(int(score))
    if score >= 70:
        level = "LOW"
    elif score >= 50:
        level = "MODERATE"
    elif score >= 30:
        level = "ELEVATED"
    else:
        level = "HIGH"
    lines.append(f"🛡️ RISK: <code>{bar}</code> <code>{score:.0f}</code>/100 {emoji} {level}")
    dev_emoji = risk_emoji(int(s.dev_score)) if s.dev_score else "😐"
    snp_emoji = risk_emoji(int(s.sniper_score)) if s.sniper_score else "😐"
    hld_emoji = risk_emoji(int(s.holder_score)) if s.holder_score else "😐"
    lines.append(f"<code>Dev:{s.dev_score or 0:.0f}{dev_emoji} | Snp:{s.sniper_score or 0:.0f}{snp_emoji} | Hld:{s.holder_score or 0:.0f}{hld_emoji}</code>")
    lines.append("")

    social_parts = []
    if result.social:
        if result.social.twitter:
            social_parts.append(f'<a href="{result.social.twitter}">Twitter</a>✅')
        else:
            social_parts.append("Twitter❌")
        if result.social.telegram:
            social_parts.append(f'<a href="{result.social.telegram}">Telegram</a>✅')
        else:
            social_parts.append("Telegram❌")
        if result.social.website:
            social_parts.append(f'<a href="{result.social.website}">Website</a>✅')
        else:
            social_parts.append("Website❌")
    if social_parts:
        lines.append(f"🔗 {' '.join(social_parts)}")
    else:
        lines.append("🔗 NONE")
    lines.append(f'└ <a href="{birdeye_url}">Chart</a> | <a href="{dex_url}">DEX</a> | <a href="{bubble_url}">Bubble</a>')

    if result.cached:
        lines.append("")
        lines.append("<i>⚡ cached</i>")

    return force_full_width("\n".join(lines))
