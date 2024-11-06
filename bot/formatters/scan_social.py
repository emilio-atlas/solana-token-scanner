"""
Social detail formatter for scan results (verification focus).
"""

from app.models.responses import ScanResponse
from bot.formatters.message_formatter import force_full_width
from bot.formatters.scan_helpers import truncate_url
from bot.formatters.scan_risk import get_risk_assessment_lines


def format_social_detail(result: ScanResponse) -> str:
    """Format detailed social analysis - verification focus."""
    social = result.social
    o = result.overview

    addr = (getattr(result, "address", None) or "").strip()
    lines = [
        "🌐 <b>SOCIAL PRESENCE</b>",
        f"{o.name} (<b>${o.symbol}</b>)",
        f"<code>{addr}</code>" if addr else "",
        "",
    ]

    risk_lines = get_risk_assessment_lines(result, "social")
    if risk_lines:
        lines.extend(risk_lines)
        lines.append("")

    if not social:
        lines.append("<i>No social data available for this token.</i>")
        lines.append("")
        lines.append("🔴 <b>Score:</b> <code>0/4</code>")
        lines.append("<i>No verified socials - HIGH RISK</i>")
        return force_full_width("\n".join(lines))

    score = 0
    total = 4
    lines.append("<b>Channels</b>")

    if social.website:
        lines.append(f"├ ✅ <b>Website:</b> <a href=\"{social.website}\">{truncate_url(social.website)}</a>")
        score += 1
    else:
        lines.append("├ ❌ <b>Website:</b> <i>Not found</i>")

    if social.twitter:
        tw_url = social.twitter if social.twitter.startswith("http") else f"https://x.com/{social.twitter.replace('@', '')}"
        handle = social.twitter.replace("@", "").split("/")[-1]
        lines.append(f"├ ✅ <b>𝕏 Twitter:</b> <a href=\"{tw_url}\">@{handle}</a>")
        score += 1
    else:
        lines.append("├ ❌ <b>𝕏 Twitter:</b> <i>Not found</i>")

    if social.telegram:
        lines.append(f"├ ✅ <b>Telegram:</b> <a href=\"{social.telegram}\">Join Group</a>")
        score += 1
    else:
        lines.append("├ ❌ <b>Telegram:</b> <i>Not found</i>")

    if social.discord:
        lines.append(f"└ ✅ <b>Discord:</b> <a href=\"{social.discord}\">Join Server</a>")
        score += 1
    else:
        lines.append("└ ❌ <b>Discord:</b> <i>Not found</i>")

    lines.append("")
    score_bar = "█" * score + "░" * (total - score)
    lines.append(f"<b>Score:</b> {score_bar} <code>{score}/{total}</code>")

    if score == 4:
        lines.append("🟢 <b>STRONG</b> - Full social presence")
    elif score == 3:
        lines.append("🟢 <b>GOOD</b> - Most channels available")
    elif score == 2:
        lines.append("🟡 <b>MODERATE</b> - Partial presence")
    elif score == 1:
        lines.append("🟠 <b>WEAK</b> - Minimal presence")
    else:
        lines.append("🔴 <b>NONE</b> - No verified socials")

    lines.append("")
    lines.append("<i>💡 Tip: Click links above to verify legitimacy</i>")

    return force_full_width("\n".join(lines))
