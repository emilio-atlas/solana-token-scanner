"""
Message formatters for Telegram.
"""

from bot.formatters.scan import (
    format_scan_result,
    format_holders_detail,
    format_market_detail,
    format_security_detail,
    format_social_detail,
)
from bot.formatters.message_formatter import (
    force_full_width,
    force_full_width_caption,
    full_width_divider,
    full_width_divider_caption,
    code_html,
    code_bold_html,
    code_markdown_v2,
    escape_html_attr,
    MOBILE_DATA_DIVIDER,
)

__all__ = [
    "format_scan_result",
    "format_holders_detail",
    "format_market_detail",
    "format_security_detail",
    "format_social_detail",
    "force_full_width",
    "force_full_width_caption",
    "full_width_divider",
    "full_width_divider_caption",
    "code_html",
    "code_bold_html",
    "code_markdown_v2",
    "escape_html_attr",
    "MOBILE_DATA_DIVIDER",
]
