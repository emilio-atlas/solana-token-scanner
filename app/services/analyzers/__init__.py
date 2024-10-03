"""
Analysis modules for token scanning.

Split from scan.py for better organization:
- holder.py: Holder concentration and LP exclusion
- first_buyers.py: First buyer status tracking
- sniper.py: Sniper and insider detection
"""

from app.services.analyzers.holder import (
    calculate_top_10_excluding_lp,
    LP_ADDRESSES,
    LP_PATTERNS,
)
from app.services.analyzers.sniper import (
    calculate_insider_score,
    build_sniper_analysis,
)

__all__ = [
    "calculate_top_10_excluding_lp",
    "LP_ADDRESSES",
    "LP_PATTERNS",
    "calculate_insider_score",
    "build_sniper_analysis",
]
