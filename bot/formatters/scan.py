"""
Scan formatters — public API.

Re-exports all scan formatting functions from focused submodules.
Import from here for backward compatibility: `from bot.formatters.scan import format_scan_result, ...`
"""

from bot.formatters.scan_caption import (
    format_scan_photo_caption,
    format_loading_photo_caption,
    LOADING_PLACEHOLDER,
)
from bot.formatters.scan_result import format_scan_result
from bot.formatters.scan_helpers import format_age
from bot.formatters.scan_holders import format_holders_detail
from bot.formatters.scan_market import format_market_detail
from bot.formatters.scan_security import format_security_detail
from bot.formatters.scan_social import format_social_detail
from bot.formatters.scan_first_buyers import format_first_buyers_detail

__all__ = [
    "format_age",
    "format_scan_photo_caption",
    "format_loading_photo_caption",
    "LOADING_PLACEHOLDER",
    "format_scan_result",
    "format_holders_detail",
    "format_market_detail",
    "format_security_detail",
    "format_social_detail",
    "format_first_buyers_detail",
]
