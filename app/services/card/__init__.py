"""
Card generation modules.

Split into:
- layout.py: Coordinates, colors, template paths
- chart.py: Chart rendering logic
- drawing.py: Drawing helper utilities
"""

from app.services.card.layout import (
    TEMPLATES,
    COLORS,
    TEMPLATE_WIDTH,
    TEMPLATE_HEIGHT,
    TOKEN_LOGO_BOX,
    HEADER_NAME_BOX,
    HEADER_CA_BOX,
    SCORE_BOX,
    CHECKLIST_BOX,
    CHART_BOX,
    FOOTER_BOX,
    BASE_DIR,
    FONTS_DIR,
    DEFAULT_TEMPLATE,
)

__all__ = [
    "TEMPLATES",
    "COLORS",
    "TEMPLATE_WIDTH",
    "TEMPLATE_HEIGHT",
    "TOKEN_LOGO_BOX",
    "HEADER_NAME_BOX",
    "HEADER_CA_BOX",
    "SCORE_BOX",
    "CHECKLIST_BOX",
    "CHART_BOX",
    "FOOTER_BOX",
    "BASE_DIR",
    "FONTS_DIR",
    "DEFAULT_TEMPLATE",
]
