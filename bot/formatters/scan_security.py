"""
Security detail formatter — contract-based only (EVM focus).
Holder/sniper/dev info lives in Holders tab. Bonding curve tokens (pump, bonk, bags.fm) → Safe.
"""

from app.core.constants import (
    BIRDEYE_BONDING_SOURCE_KEYWORDS,
    BIRDEYE_BONDING_SOURCE_VALUES,
)
from app.models.responses import ScanResponse
from bot.formatters.message_formatter import force_full_width, code_bold_html, code_html
from bot.formatters.scan_risk import get_risk_assessment_lines


def _is_bonding_curve(result: ScanResponse) -> bool:
    """True if token is from a bonding curve (Birdeye API source). Safe = no Security tab needed."""
    meme = getattr(result, "meme_info", None)
    if not meme:
        return False
    raw = (getattr(meme, "source", None) or "").strip().lower()
    if not raw:
        return False
    if raw in BIRDEYE_BONDING_SOURCE_VALUES:
        return True
    return any(kw in raw for kw in BIRDEYE_BONDING_SOURCE_KEYWORDS)


def format_security_detail(result: ScanResponse) -> str:
    """Security = contract authorities only. Bonding curve tokens → Safe on all aspects."""
    sec = result.security
    o = result.overview
    addr = (getattr(result, "address", None) or "").strip()
    symbol = (o.symbol or "???").upper()[:12]

    lines = [
        "🛡️ <b>SECURITY:</b> " + code_bold_html(symbol),
        code_html(addr) if addr else "<code>—</code>",
        "",
    ]

    risk_lines = get_risk_assessment_lines(result, "security")
    if risk_lines:
        lines.extend(risk_lines)
        lines.append("")

    if _is_bonding_curve(result):
        lines.extend([
            "🟢 <b>Safe</b> (bonding curve token)",
            "├ <b>Mint:</b> " + code_bold_html("Safe"),
            "├ <b>Freeze:</b> " + code_bold_html("Safe"),
            "└ <b>Metadata:</b> " + code_bold_html("Safe"),
        ])
    else:
        # Contract-based only (EVM-style: mint/freeze/metadata/transfer fee)
        lines.append("<b>Contract</b>")
        if sec.is_mint_revoked is True:
            lines.append("├ <b>Mint:</b> ✅ " + code_bold_html("Revoked"))
        elif sec.is_mint_revoked is False:
            lines.append("├ <b>Mint:</b> ❌ " + code_bold_html("ACTIVE") + " ⚠️")
        else:
            lines.append("├ <b>Mint:</b> " + code_bold_html("Unknown"))

        if sec.is_freeze_revoked is True:
            lines.append("├ <b>Freeze:</b> ✅ " + code_bold_html("Revoked"))
        elif sec.is_freeze_revoked is False:
            lines.append("├ <b>Freeze:</b> ❌ " + code_bold_html("ACTIVE") + " ⚠️")
        else:
            lines.append("├ <b>Freeze:</b> " + code_bold_html("Unknown"))

        has_tf = getattr(sec, "has_transfer_fee", None) is not None
        prefix_meta = "├ " if has_tf else "└ "
        if sec.is_mutable is False:
            lines.append(prefix_meta + "<b>Metadata:</b> ✅ " + code_bold_html("Immutable"))
        elif sec.is_mutable is True:
            lines.append(prefix_meta + "<b>Metadata:</b> 🟡 " + code_bold_html("Mutable"))
        else:
            lines.append(prefix_meta + "<b>Metadata:</b> " + code_bold_html("Unknown"))

        if has_tf:
            if sec.has_transfer_fee:
                lines.append("└ <b>Transfer fee:</b> 🟡 " + code_bold_html("Yes"))
            else:
                lines.append("└ <b>Transfer fee:</b> ✅ " + code_bold_html("No"))

    return force_full_width("\n".join(lines))
