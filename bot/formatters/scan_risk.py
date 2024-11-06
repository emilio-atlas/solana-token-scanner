"""
Shared Risk Assessment block for all detail sections.

Returns [ 🛡 RISK ASSESSMENT ] lines per section. Heuristics and thresholds
can be changed here (or later from DB) without touching formatters.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.responses import ScanResponse


# Heuristic thresholds — change here or load from DB later
RISK_TOP10_HEALTHY = 15
RISK_TOP10_MODERATE = 22
RISK_TOP10_CONCENTRATED = 30
RISK_RETENTION_HEALTHY = 50
RISK_RETENTION_MODERATE = 20
RISK_RETENTION_WEAK = 5
RISK_SCORE_SAFE = 70
RISK_SCORE_CAUTION = 40
# After this age (seconds), first-buyer sells are treated as less critical (late sells OK)
FIRST_BUYERS_AGE_OK_HOURS = 6


def _top10_risk_label(pct: float) -> tuple[str, str]:
    """Return (risk_label, emoji) for Top 10 % concentration."""
    if pct <= RISK_TOP10_HEALTHY:
        return "HEALTHY", "🟢"
    if pct <= RISK_TOP10_MODERATE:
        return "MODERATE", "🟡"
    if pct <= RISK_TOP10_CONCENTRATED:
        return "CONCENTRATED", "🟠"
    return "HIGH RISK", "🔴"


def _score_risk_emoji(score: float) -> str:
    """Return emoji for score 0-100 (higher = safer)."""
    if score >= RISK_SCORE_SAFE:
        return "🟢"
    if score >= RISK_SCORE_CAUTION:
        return "🟡"
    return "🔴"


def get_risk_assessment_lines(result: "ScanResponse", section: str) -> list[str]:
    """
    Return [ 🛡 RISK ASSESSMENT ] block lines for the given section.
    section: "holders" | "chart" | "first_buyers" | "security" | "social"
    Returns list of lines (including header); empty list if no data so caller can skip block.
    """
    from app.models.responses import ScanResponse

    lines = ["[ 🛡 <b>RISK ASSESSMENT</b> ]"]
    scores = getattr(result, "scores", None)
    sec = getattr(result, "security", None)

    if section == "holders":
        top10 = float(sec.top_10_holder_percentage) if sec and sec.top_10_holder_percentage is not None else None
        score_val = float(scores.holder_score) if scores and scores.holder_score is not None else None
        if top10 is not None:
            risk_label, risk_emoji = _top10_risk_label(top10)
            lines.append(f"├ <b>Top 10:</b> {risk_emoji} <b>{top10:.1f}%</b> ({risk_label})")
        if score_val is not None:
            lines.append(f"└ <b>Score:</b> <b>{int(score_val)}/100</b>")
        if len(lines) == 1:
            return []
        return lines

    if section == "chart":
        score_val = float(scores.market_score) if scores and scores.market_score is not None else None
        m = getattr(result, "market", None)
        liq = float(m.liquidity_usd) if m and m.liquidity_usd is not None else None
        if score_val is not None:
            emoji = _score_risk_emoji(score_val)
            lines.append(f"├ <b>Score:</b> {emoji} <b>{int(score_val)}/100</b>")
        if liq is not None:
            if liq < 10_000 and liq > 0:
                lines.append(f"└ <b>Liq:</b> 🔴 <b>${liq/1_000:.1f}K</b> (LOW)")
            else:
                lines.append(f"└ <b>Liq:</b> 🟢 <b>${liq/1_000:.1f}K</b>" if liq >= 1_000 else f"└ <b>Liq:</b> <b>${liq:.0f}</b>")
        else:
            if score_val is None:
                return []
            lines.append(f"└ <b>Liq:</b> —")
        return lines

    if section == "first_buyers":
        buyers = getattr(result, "first_buyers", None) or []
        all_first_20 = buyers[:20]
        total_supply = float(result.overview.total_supply) if result.overview and result.overview.total_supply else None
        age_sec = getattr(result, "token_age_seconds", None)
        age_ok = (age_sec is not None and age_sec >= FIRST_BUYERS_AGE_OK_HOURS * 3600)
        sum_init = 0.0
        sum_curr = 0.0
        held = added = 0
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
        retention = (sum_curr / sum_init * 100) if sum_init > 0 else 0
        diamond_pct = ((held + added) / len(all_first_20) * 100) if all_first_20 else 0
        if age_ok:
            # After ~6h, weight retention less — late sells are usually OK
            score_val = min(100, int((retention * 0.3) + (diamond_pct * 0.7)))
        else:
            score_val = min(100, int((retention * 0.5) + (diamond_pct * 0.5)))
        if retention >= RISK_RETENTION_HEALTHY:
            ret_status = "🟢 HEALTHY"
        elif retention >= RISK_RETENTION_MODERATE:
            ret_status = "🟡 MODERATE"
        elif retention >= RISK_RETENTION_WEAK:
            ret_status = "🟠 WEAK"
        else:
            ret_status = "🟡 LATE SELLS" if age_ok else "🔴 SOLD"
        lines.append(f"├ <b>Retention:</b> <b>{retention:.0f}%</b> kept {ret_status}")
        lines.append(f"└ <b>Score:</b> <b>{score_val}</b>/100")
        return lines

    if section == "security":
        score_val = float(scores.security_score) if scores and scores.security_score is not None else None
        if score_val is not None:
            emoji = _score_risk_emoji(score_val)
            lines.append(f"├ <b>Score:</b> {emoji} <b>{int(score_val)}/100</b>")
        if sec:
            mint_ok = sec.is_mint_revoked is True
            freeze_ok = sec.is_freeze_revoked is True
            contract_risk = "🟢 Safe" if (mint_ok and freeze_ok) else "🔴 Mint/Freeze active"
            lines.append(f"└ <b>Contract:</b> {contract_risk}")
        elif score_val is None:
            return []
        return lines

    if section == "social":
        score_val = float(scores.social_score) if scores and scores.social_score is not None else None
        social = getattr(result, "social", None)
        has_any = bool(social and (social.twitter or social.telegram or social.website))
        if score_val is not None:
            emoji = _score_risk_emoji(score_val)
            lines.append(f"├ <b>Score:</b> {emoji} <b>{int(score_val)}/100</b>")
        lines.append(f"└ <b>Links:</b> {'🟢 Present' if has_any else '🔴 NONE'}")
        return lines

    return []
