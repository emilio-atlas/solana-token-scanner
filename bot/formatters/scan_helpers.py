"""
Shared helpers for scan formatters: numbers, prices, age, score bars, URLs.
"""

from decimal import Decimal


# Subscript digits for 0.0_n price format (zeros count "on the bottom")
SUBSCRIPT = "₀₁₂₃₄₅₆₇₈₉"


def format_number(value: Decimal | float | None, prefix: str = "$") -> str:
    """Format number with appropriate suffix."""
    if value is None:
        return "N/A"
    num = float(value)
    if num >= 1_000_000_000:
        return f"{prefix}{num / 1_000_000_000:.2f}B"
    elif num >= 1_000_000:
        return f"{prefix}{num / 1_000_000:.2f}M"
    elif num >= 1_000:
        return f"{prefix}{num / 1_000:.2f}K"
    elif num >= 1:
        return f"{prefix}{num:.2f}"
    else:
        return f"{prefix}{num:.6f}"


def format_price(value: Decimal | float | None) -> str:
    """Format price; for very small values use 0.0_n (subscript = number of zeros after decimal)."""
    if value is None:
        return "N/A"
    num = float(value)
    if num >= 1:
        return f"${num:,.4f}"
    elif num >= 0.01:
        return f"${num:.6f}"
    elif num >= 0.0001:
        return f"${num:.8f}"
    elif num <= 0 or num >= 1e-12:
        s = f"{num:.16f}"
        after_dot = s.split(".")[1]
        zeros = 0
        for c in after_dot:
            if c == "0":
                zeros += 1
            else:
                break
        sub = "".join(SUBSCRIPT[int(d)] for d in str(zeros))
        significant = after_dot[zeros : zeros + 4].rstrip("0") or "0"
        return f"$0.0{sub}{significant}"
    return "$0"


def format_age(seconds: int | None) -> str:
    """Format age in human readable format."""
    if seconds is None:
        return "?"
    if seconds < 60:
        return f"{seconds}s"
    elif seconds < 3600:
        return f"{seconds // 60}m"
    elif seconds < 86400:
        return f"{seconds // 3600}h"
    else:
        return f"{seconds // 86400}d"


def score_bar(score: Decimal | float | None, width: int = 10) -> str:
    """Create a visual score bar."""
    if score is None:
        return "░" * width
    s = float(score)
    filled = int((s / 100) * width)
    empty = width - filled
    return "█" * filled + "░" * empty


def risk_emoji(score: int) -> str:
    """Get risk emoji based on score."""
    if score >= 70:
        return "🟢"
    elif score >= 40:
        return "🟡"
    else:
        return "🔴"


def get_birdeye_url(chain: str, address: str) -> str:
    """Get Birdeye URL for the token."""
    return f"https://birdeye.so/token/{address}?chain={chain}"


def get_dexscreener_url(chain: str, address: str) -> str:
    """Get DexScreener URL."""
    return f"https://dexscreener.com/{chain}/{address}"


def get_pump_url(address: str) -> str:
    """Get Pump.fun URL."""
    return f"https://pump.fun/{address}"


def get_solscan_url(address: str) -> str:
    """Get Solscan URL for a wallet address."""
    return f"https://solscan.io/account/{address}"


def truncate_url(url: str, max_len: int = 25) -> str:
    """Truncate URL for display."""
    display = url.replace("https://", "").replace("http://", "").replace("www.", "")
    if len(display) > max_len:
        return display[: max_len - 3] + "..."
    return display
