"""
Trending tokens formatter.

Formats trending token lists for display in Telegram.
"""

from app.models.kol import TrendingToken
from bot.formatters.message_formatter import force_full_width, full_width_divider


def format_trending_list(chain: str, trending: list[TrendingToken]) -> str:
    """
    Format trending tokens list for a chain.
    
    Args:
        chain: Blockchain name
        trending: List of TrendingToken models
        
    Returns:
        Formatted HTML text
    """
    div = full_width_divider()
    lines = [
        f"🔥 <b>Trending on {chain.capitalize()}</b>",
        div,
    ]
    
    if not trending:
        lines.append("<i>No trending tokens yet.</i>")
        return force_full_width("\n".join(lines))
    
    # Header
    lines.append(f"📊 Top {len(trending)} tokens by scan velocity")
    lines.append(div)
    
    # List tokens
    for token in trending:
        rank_emoji = _get_rank_emoji(token.rank)
        trend_emoji = _get_trend_emoji(token.trend_direction)
        
        # Token name/symbol
        name = token.token_name or "Unknown"
        symbol = f"${token.token_symbol}" if token.token_symbol else ""
        token_display = f"{name} {symbol}".strip()
        
        # Metrics
        scans_str = f"{token.scans_1h} scans/h"
        users_str = f"{token.unique_users_1h} users" if token.unique_users_1h > 0 else ""
        
        # Address short
        addr_short = f"{token.token_address[:6]}...{token.token_address[-4:]}"
        
        # Build line
        line_parts = [
            f"{rank_emoji} <b>#{token.rank}</b>",
            trend_emoji,
            f"<code>{token_display}</code>",
        ]
        
        if users_str:
            line_parts.append(f"👥{token.unique_users_1h}")
        
        line_parts.append(f"📊{token.scans_1h}/h")
        line_parts.append(f"<code>{addr_short}</code>")
        
        lines.append(" ".join(line_parts))
    
    lines.append(div)
    lines.append("<i>💡 Trending is based on scan velocity and unique users</i>")
    lines.append("<i>📈 Rising | ➡️ Stable | 📉 Falling</i>")
    
    return force_full_width("\n".join(lines))


def _get_rank_emoji(rank: int | None) -> str:
    """Get emoji for rank position."""
    if rank is None:
        return "🔹"
    
    if rank == 1:
        return "🥇"
    elif rank == 2:
        return "🥈"
    elif rank == 3:
        return "🥉"
    elif rank <= 10:
        return "⭐"
    else:
        return "🔹"


def _get_trend_emoji(direction: str) -> str:
    """Get emoji for trend direction."""
    direction_map = {
        "rising": "📈",
        "stable": "➡️",
        "falling": "📉",
    }
    return direction_map.get(direction, "➡️")
