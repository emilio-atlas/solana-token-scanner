"""
Card layout constants.

Contains all coordinates, colors, and template paths for scan cards.
Template is 1280x720 pixels.
"""

from pathlib import Path

# ═══════════════════════════════════════════════════════════════════════════════
# PATHS
# ═══════════════════════════════════════════════════════════════════════════════

BASE_DIR = Path(__file__).parent.parent.parent / "public"
FONTS_DIR = BASE_DIR / "fonts"

# Template paths (by score level)
TEMPLATES = {
    "green": BASE_DIR / "greentemplate.png",   # Score >= 60
    "yellow": BASE_DIR / "yellowtemplate.png", # Score 40-59
    "red": BASE_DIR / "redtemplate.png",       # Score < 40
}

# Fallback to green if others don't exist
DEFAULT_TEMPLATE = "green"


# ═══════════════════════════════════════════════════════════════════════════════
# COLORS
# ═══════════════════════════════════════════════════════════════════════════════

COLORS = {
    "green": {
        "primary": "#00ff41",
        "secondary": "#00cc33",
        "text": "#ffffff",
        "success": "#00ff41",
        "danger": "#ff003c",
        "warning": "#ffcc00",
    },
    "yellow": {
        "primary": "#ffcc00",
        "secondary": "#cc9900",
        "text": "#ffffff",
        "success": "#00ff41",
        "danger": "#ff003c",
        "warning": "#ffcc00",
    },
    "red": {
        "primary": "#ff003c",
        "secondary": "#cc0030",
        "text": "#ffffff",
        "success": "#00ff41",
        "danger": "#ff003c",
        "warning": "#ffcc00",
    },
}


# ═══════════════════════════════════════════════════════════════════════════════
# COORDINATES (Based on template layout)
# Template is 1280x720 pixels
# Measured using coordinate finder tool - EXACT positions
# ═══════════════════════════════════════════════════════════════════════════════

# Template dimensions
TEMPLATE_WIDTH = 1280
TEMPLATE_HEIGHT = 720

# Token logo (circle on the left of header)
TOKEN_LOGO_BOX = {
    "x": 48,
    "y": 30,
    "size": 50,  # Circle diameter
}

# Token name/ticker header (after logo)
HEADER_NAME_BOX = {
    "x": 110,  # Shifted right to make room for logo
    "y": 36,
    "width": 350,
    "height": 44,
}

# Token contract address header (top-right header area)
HEADER_CA_BOX = {
    "x": 581,
    "y": 50,
    "width": 552,
    "height": 29,
}

# Score box (TOP-LEFT panel - for the big score number)
SCORE_BOX = {
    "x": 97,
    "y": 155,  # Raised slightly higher
    "width": 325,
    "height": 149,
}

# Checklist box (BOTTOM-LEFT panel - for checkmarks and info)
CHECKLIST_BOX = {
    "x": 77,
    "y": 390,
    "width": 365,
    "height": 184,
}

# Chart/Info box (RIGHT panel - large with hexagon pattern)
CHART_BOX = {
    "x": 534,
    "y": 125,
    "width": 639,
    "height": 441,
}

# Footer bar (bottom - for tagline)
FOOTER_BOX = {
    "x": 48,
    "y": 640,
    "width": 600,
    "height": 30,
}


# ═══════════════════════════════════════════════════════════════════════════════
# CHART STYLE
# ═══════════════════════════════════════════════════════════════════════════════

CHART_STYLE = {
    "background": "#0a0a0a",
    "grid": "#1a1a2e",
    "candle_up": "#00ff88",
    "candle_down": "#ff4466",
    "wick_up": "#00cc66",
    "wick_down": "#cc3355",
    "volume_up": "#00ff8833",
    "volume_down": "#ff446633",
    "text": "#888888",
    "axis": "#333333",
}
