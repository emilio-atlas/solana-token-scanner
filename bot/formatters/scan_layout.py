"""
Shared layout for scan cards — section order, bars, grades, separators.

All formatters (caption, result, detail) follow docs/SCAN_CARD_STRUCTURE.md.
Use these constants and helpers for consistent visual identity.
"""

from decimal import Decimal

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION ANCHORS (order: KeroScore → Hero → Security HUD → Bonding → Pulse → Socials → Actions)
# ═══════════════════════════════════════════════════════════════════════════════

ANCHOR_KEROSCORE = "🛡️"
ANCHOR_HERO = "👤"
ANCHOR_SECURITY = "🛡️"
ANCHOR_MARKET = "📊"
ANCHOR_PULSE = "🔥"
ANCHOR_SOCIALS = "🔗"
ANCHOR_HOLDERS = "👥"
ANCHOR_SNIPERS = "🔫"

# Legacy alias
ANCHOR_VSCORE = ANCHOR_KEROSCORE

# Light separators (use between logical groups)
SEP_DOTTED = "┈"
SEP_VERTICAL = "┃"
SEP_TREE_BRANCH = "├"
SEP_TREE_END = "└"

# Block chars for progress bars
BLOCK_FILLED = "■"
BLOCK_EMPTY = "□"
# KeroScore bar (▰ filled, ▱ empty) — also used for Bonding bar
KEROSCORE_FILLED = "▰"
KEROSCORE_EMPTY = "▱"


def kero_score_bar(score: Decimal | float | None, width: int = 10) -> str:
    """
    KeroScore bar: [▰▰▰▰▰▰▰▰▱▱]. More filled = better (0–100).
    """
    if score is None:
        return KEROSCORE_EMPTY * width
    s = float(score)
    filled = int((s / 100) * width)
    filled = max(0, min(width, filled))
    return KEROSCORE_FILLED * filled + KEROSCORE_EMPTY * (width - filled)


def kero_score_label(score: float) -> str:
    """KeroScore label: SAFE / CAUTION / HIGH RISK."""
    if score >= 70:
        return "SAFE"
    if score >= 40:
        return "CAUTION"
    return "HIGH RISK"


def kero_score_emoji(score: float) -> str:
    """KeroScore status emoji: 🟢 SAFE, 🟡 CAUTION, 🔴 HIGH RISK."""
    if score >= 70:
        return "🟢"
    if score >= 40:
        return "🟡"
    return "🔴"


def risk_bar(score: Decimal | float | None, width: int = 10) -> str:
    """
    Alias for kero_score_bar (legacy). Progressive bar 0–100. More filled = better.
    """
    return kero_score_bar(score, width)


def bonding_bar(percent: float | None, width: int = 10) -> str:
    """
    Bonding curve progress bar. e.g. [▰▰▰▰▱▱▱▱▱▱] 40%
    percent 0–100; ▰ filled, ▱ empty. Display "Bonding: [bar] 40%" or "… 🔥 100%" when bonded.
    """
    if percent is None:
        return KEROSCORE_EMPTY * width
    p = max(0, min(100, float(percent)))
    filled = int((p / 100) * width)
    filled = max(0, min(width, filled))
    return KEROSCORE_FILLED * filled + KEROSCORE_EMPTY * (width - filled)


def bond_block_bar(percent: float | None, width: int = 10) -> str:
    """
    Bonding progress with block chars for KERO INTEL: [■■■■■□□□□□]
    percent 0–100; ■ filled, □ empty.
    """
    if percent is None:
        return BLOCK_EMPTY * width
    p = max(0, min(100, float(percent)))
    filled = int((p / 100) * width)
    filled = max(0, min(width, filled))
    return BLOCK_FILLED * filled + BLOCK_EMPTY * (width - filled)


def risk_level(score: float) -> str:
    """Legacy: LOW / MODERATE / etc. Prefer kero_score_label for KeroScore."""
    if score >= 70:
        return "LOW"
    if score >= 50:
        return "MODERATE"
    if score >= 30:
        return "ELEVATED"
    if score >= 15:
        return "HIGH"
    return "CRITICAL"


def grade_letter(score: float | None) -> str:
    """
    Categorical grade for Security/Market/Holders (optional small box).
    S/M/H: A+, A, B+, B, B-, C, D, F.
    """
    if score is None:
        return "—"
    s = float(score)
    if s >= 95:
        return "A+"
    if s >= 90:
        return "A"
    if s >= 85:
        return "B+"
    if s >= 80:
        return "B"
    if s >= 70:
        return "B-"
    if s >= 60:
        return "C"
    if s >= 50:
        return "D"
    return "F"


def timeframe_bracket(label: str, value: str) -> str:
    """High-impact timeframe: ⟦ 1m: +12% ⟧"""
    return f"⟦ {label}: {value} ⟧"
