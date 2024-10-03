"""
Dynamic Scan Card Generator.

Generates visual scan cards with:
- Score display (top-left)
- Risk checklist (bottom-left)  
- Price chart (right panel)

Uses template images based on score level (green/yellow/red).
"""

import io
import logging
import random
import requests
from pathlib import Path
from typing import Optional
from decimal import Decimal

from PIL import Image, ImageDraw, ImageFont

from app.models.responses import ScanResponse

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════════════
# PATHS
# ═══════════════════════════════════════════════════════════════════════════════

BASE_DIR = Path(__file__).parent.parent / "public"
FONTS_DIR = BASE_DIR / "fonts"
SCANCARD_DIR = BASE_DIR / "scancard"

# Score-based card templates and characters
# RED: score 0–60  → redcard-main.png + lobster-red.png
# ORANGE: score 61–80 → orangecard-main.png + lobster-orange.png
# GREEN: score 81–100 → greencard-main.png + lobstergreen.png
SCORE_TIERS = {
    "red": {
        "template": SCANCARD_DIR / "redcard-main.png",
        "character": SCANCARD_DIR / "lobster-red.png",
    },
    "orange": {
        "template": SCANCARD_DIR / "orangecard-main.png",
        "character": SCANCARD_DIR / "lobster-orange.png",
    },
    "green": {
        "template": SCANCARD_DIR / "greencard-main.png",
        "character": SCANCARD_DIR / "lobstergreen.png",
    },
}

# Fallback / legacy
KERO_TEMPLATE = BASE_DIR / "kerogreen1.png"
TEMPLATES = {
    "green": BASE_DIR / "greentemplate.png",
    "yellow": BASE_DIR / "yellowtemplate.png",
    "red": BASE_DIR / "redtemplate.png",
}
DEFAULT_TEMPLATE = "green"


# ═══════════════════════════════════════════════════════════════════════════════
# COLORS
# ═══════════════════════════════════════════════════════════════════════════════

# Color schemes per tier — fonts stay same; colors match vibe (green safe, orange caution, red danger)
# score_glow: list of hex colors for score number glow (dark to light)
COLORS = {
    "green": {
        "primary": "#00ff41",
        "secondary": "#00cc33",
        "text": "#ffffff",
        "success": "#00ff41",
        "danger": "#ff003c",
        "warning": "#ffcc00",
        "score_glow": ["#001a0d", "#002211", "#003322", "#004433", "#005544"],
    },
    "orange": {
        "primary": "#ff9900",
        "secondary": "#cc7a00",
        "text": "#ffffff",
        "success": "#00ff41",
        "danger": "#ff003c",
        "warning": "#ffcc00",
        "score_glow": ["#331a00", "#442200", "#553300", "#664400", "#775500"],
    },
    "yellow": {
        "primary": "#ffcc00",
        "secondary": "#cc9900",
        "text": "#ffffff",
        "success": "#00ff41",
        "danger": "#ff003c",
        "warning": "#ffcc00",
        "score_glow": ["#332200", "#443300", "#554400", "#665500", "#776600"],
    },
    "red": {
        "primary": "#ff003c",
        "secondary": "#cc0030",
        "text": "#ffffff",
        "success": "#00ff41",
        "danger": "#ff003c",
        "warning": "#ffcc00",
        "score_glow": ["#330008", "#440010", "#550018", "#660020", "#770028"],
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
    "y": 36,  # Slightly lower for better vertical alignment with symbol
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


class ScanCardGenerator:
    """Generates dynamic scan cards from templates."""
    
    def __init__(self):
        """Initialize the generator with fonts."""
        self.fonts_loaded = False
        self.font_score = None
        self.font_title = None
        self.font_text = None
        self.font_small = None
        
        self._load_fonts()
    
    def _load_fonts(self) -> None:
        """Load fonts for text rendering."""
        try:
            # Try to load custom fonts
            orbitron_path = FONTS_DIR / "Orbitron-Bold.ttf"
            roboto_bold_path = FONTS_DIR / "Roboto-Bold.ttf"
            roboto_mono_path = FONTS_DIR / "RobotoMono-Regular.ttf"
            
            # ═══════════════════════════════════════════════════════════════
            # FONT SIZES - Scaled for 1280x720 template
            # ═══════════════════════════════════════════════════════════════
            
            # SCORE: Digital font (Technology-Bold) 1.7x bigger; regular font for "/" (Digital has no slash)
            digital_bold_path = FONTS_DIR / "Digital" / "Technology-Bold.ttf"
            score_main_size = int(120 * 1.7)   # 204
            score_sub_size = int(48 * 1.7)     # 81 for "100"
            if digital_bold_path.exists():
                self.font_score = ImageFont.truetype(str(digital_bold_path), score_main_size)
                self.font_score_sub = ImageFont.truetype(str(digital_bold_path), score_sub_size)
            elif orbitron_path.exists():
                self.font_score = ImageFont.truetype(str(orbitron_path), score_main_size)
                self.font_score_sub = ImageFont.truetype(str(orbitron_path), score_sub_size)
            else:
                self.font_score = ImageFont.truetype("arial.ttf", score_main_size)
                self.font_score_sub = ImageFont.truetype("arial.ttf", score_sub_size)
            # "/" in regular font (Digital doesn't have slash)
            if roboto_bold_path.exists():
                self.font_score_slash = ImageFont.truetype(str(roboto_bold_path), score_sub_size)
            else:
                self.font_score_slash = ImageFont.truetype("arial.ttf", score_sub_size)
            
            # TOKEN NAME/TICKER: name normal, ticker LARGE in top bar
            if roboto_bold_path.exists():
                self.font_token_name = ImageFont.truetype(str(roboto_bold_path), 36)
                self.font_token_ticker = ImageFont.truetype(str(roboto_bold_path), 28)
                self.font_token_ticker_large = ImageFont.truetype(str(roboto_bold_path), 56)
                self.font_title = ImageFont.truetype(str(roboto_bold_path), 24)
            else:
                self.font_token_name = ImageFont.truetype("arial.ttf", 36)
                self.font_token_ticker = ImageFont.truetype("arial.ttf", 28)
                self.font_token_ticker_large = ImageFont.truetype("arial.ttf", 56)
                self.font_title = ImageFont.truetype("arial.ttf", 24)
            
            # CA: Smaller to fit under name/ticker
            if roboto_mono_path.exists():
                self.font_ca = ImageFont.truetype(str(roboto_mono_path), 14)
                self.font_ca_small = ImageFont.truetype(str(roboto_mono_path), 12)
            else:
                self.font_ca = ImageFont.truetype("arial.ttf", 14)
                self.font_ca_small = ImageFont.truetype("arial.ttf", 12)
            
            # Price changes: Bigger and bolder (50% larger than before)
            if roboto_bold_path.exists():
                self.font_price_changes = ImageFont.truetype(str(roboto_bold_path), 22)
                self.font_price_label = ImageFont.truetype(str(roboto_bold_path), 18)
            else:
                self.font_price_changes = ImageFont.truetype("arial.ttf", 22)
                self.font_price_label = ImageFont.truetype("arial.ttf", 18)
            
            # INFO PANEL: 1.3x bigger → 16 * 1.3 = 21px
            if roboto_mono_path.exists():
                self.font_info = ImageFont.truetype(str(roboto_mono_path), 22)
                self.font_info_small = ImageFont.truetype(str(roboto_mono_path), 18)
                self.font_checklist = ImageFont.truetype(str(roboto_mono_path), 20)
                self.font_footer = ImageFont.truetype(str(roboto_mono_path), 16)
            else:
                self.font_info = ImageFont.truetype("arial.ttf", 22)
                self.font_info_small = ImageFont.truetype("arial.ttf", 18)
                self.font_checklist = ImageFont.truetype("arial.ttf", 20)
                self.font_footer = ImageFont.truetype("arial.ttf", 16)
            
            # Checklist values: BOLD for emphasis
            if roboto_bold_path.exists():
                self.font_checklist_value = ImageFont.truetype(str(roboto_bold_path), 20)
            else:
                self.font_checklist_value = ImageFont.truetype("arial.ttf", 20)
            
            # Keep legacy names for compatibility
            self.font_header = self.font_token_name
            self.font_text = self.font_info
            self.font_small = self.font_info_small
            
            self.fonts_loaded = True
            logger.info("Fonts loaded successfully (scaled sizes)")
            
        except Exception as e:
            logger.warning(f"Font loading failed, using defaults: {e}")
            # Use PIL's default font
            default = ImageFont.load_default()
            self.font_score = default
            self.font_score_sub = default
            self.font_score_slash = default
            self.font_token_name = default
            self.font_token_ticker = default
            self.font_token_ticker_large = default
            self.font_ca = default
            self.font_ca_small = default
            self.font_price_changes = default
            self.font_price_label = default
            self.font_title = default
            self.font_info = default
            self.font_info_small = default
            self.font_checklist = default
            self.font_checklist_value = default
            self.font_footer = default
            self.font_header = default
            self.font_text = default
            self.font_small = default
    
    def _score_tier(self, score: float) -> str:
        """Return tier name: red (0–60), orange (61–80), green (81–100)."""
        if score <= 60:
            return "red"
        if score <= 80:
            return "orange"
        return "green"

    def _get_template(self, score: float) -> tuple[Image.Image, str]:
        """
        Get the scan card template by score.
        RED: 0–60 → redcard-main + lobster-red
        ORANGE: 61–80 → orangecard-main + lobster-orange
        GREEN: 81–100 → greencard-main + lobstergreen
        Returns:
            (Image, color_scheme_name)
        """
        tier = self._score_tier(score)
        tier_config = SCORE_TIERS.get(tier, SCORE_TIERS["green"])
        template_path = tier_config["template"]
        if not template_path.exists():
            template_path = KERO_TEMPLATE
        if not template_path.exists():
            template_path = TEMPLATES.get(DEFAULT_TEMPLATE) or TEMPLATES.get("green")
        if not template_path or not template_path.exists():
            raise FileNotFoundError(f"No template found for tier {tier} at {tier_config['template']}")
        img = Image.open(template_path).convert("RGBA")
        if img.size != (TEMPLATE_WIDTH, TEMPLATE_HEIGHT):
            img = img.resize((TEMPLATE_WIDTH, TEMPLATE_HEIGHT), Image.Resampling.LANCZOS)
        return img, tier
    
    def _draw_text_glow(
        self,
        draw: ImageDraw.Draw,
        pos: tuple,
        text: str,
        font,
        color: str,
        glow_color: str = "#003322",
        glow_radius: int = 3,
    ) -> None:
        """Draw text with a glowing effect for better visibility."""
        x, y = pos
        
        # Draw glow layers (darker to lighter, outward to inward)
        for offset in range(glow_radius, 0, -1):
            alpha = glow_color
            # Draw in 8 directions for smooth glow
            for dx, dy in [(-1,-1), (0,-1), (1,-1), (-1,0), (1,0), (-1,1), (0,1), (1,1)]:
                draw.text((x + dx * offset, y + dy * offset), text, font=font, fill=alpha)
        
        # Draw main text on top
        draw.text((x, y), text, font=font, fill=color)
    
    def _fetch_token_logo(self, logo_url: str) -> Image.Image | None:
        """Fetch and resize token logo from URL."""
        if not logo_url:
            return None
        
        try:
            response = requests.get(logo_url, timeout=3)
            if response.status_code == 200:
                logo_img = Image.open(io.BytesIO(response.content))
                # Resize to circle size
                logo_size = TOKEN_LOGO_BOX["size"]
                logo_img = logo_img.resize((logo_size, logo_size), Image.Resampling.LANCZOS)
                # Convert to RGBA if needed
                if logo_img.mode != "RGBA":
                    logo_img = logo_img.convert("RGBA")
                return logo_img
        except Exception as e:
            logger.debug(f"Failed to fetch token logo: {e}")
        
        return None
    
    def _draw_circle_mask(self, img: Image.Image) -> Image.Image:
        """Apply circular mask to image."""
        size = img.size[0]
        mask = Image.new("L", (size, size), 0)
        mask_draw = ImageDraw.Draw(mask)
        mask_draw.ellipse((0, 0, size-1, size-1), fill=255)
        
        result = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        result.paste(img, (0, 0), mask)
        return result
    
    def _draw_social_icon(
        self, 
        draw: ImageDraw.Draw, 
        x: int, 
        y: int, 
        icon_type: str,
        has_link: bool,
    ) -> int:
        """Draw a proper social icon (X, Globe, Telegram). Returns width drawn."""
        size = 18
        
        # Colors: Bright cyan/green if has link, dim gray if not
        if has_link:
            icon_color = "#00ffcc"
            bg_color = "#0a2a2a"
        else:
            icon_color = "#555566"
            bg_color = "#1a1a22"
        
        # Draw background circle
        draw.ellipse(
            [(x, y), (x + size, y + size)],
            fill=bg_color,
            outline=icon_color if has_link else "#333344",
            width=1,
        )
        
        # Center point
        cx = x + size // 2
        cy = y + size // 2
        
        # Draw the appropriate icon
        if icon_type == "twitter":
            # X (Twitter) logo - stylized X shape
            # Thicker lines for visibility
            m = 4  # margin from edge
            draw.line([(x + m, y + m), (x + size - m, y + size - m)], fill=icon_color, width=2)
            draw.line([(x + size - m, y + m), (x + m, y + size - m)], fill=icon_color, width=2)
            
        elif icon_type == "website":
            # Globe icon - circle with latitude/longitude lines
            r = size // 2 - 3  # radius
            # Outer circle (already drawn as bg)
            # Horizontal line (equator)
            draw.line([(cx - r, cy), (cx + r, cy)], fill=icon_color, width=1)
            # Vertical line (meridian)
            draw.line([(cx, cy - r), (cx, cy + r)], fill=icon_color, width=1)
            # Inner ellipse (globe curve)
            draw.arc([(cx - r//2, cy - r), (cx + r//2, cy + r)], 0, 360, fill=icon_color, width=1)
            
        elif icon_type == "telegram":
            # Telegram paper plane icon
            m = 4  # margin
            # Paper plane shape - triangle pointing right
            points = [
                (x + m, cy - 1),           # Left top
                (x + size - m, cy),        # Right point (tip)
                (x + m, cy + 3),           # Left bottom
                (x + m + 3, cy),           # Inner fold
            ]
            draw.polygon(points, fill=icon_color)
            # Add a small line for the fold detail
            draw.line([(x + m + 2, cy), (x + size - m - 2, cy - 1)], fill=bg_color, width=1)
        
        else:
            # Fallback: draw a "?" 
            draw.text((cx - 3, cy - 6), "?", font=self.font_info_small, fill=icon_color)
        
        return size + 5  # Return width + spacing
    
    def _draw_header(
        self,
        draw: ImageDraw.Draw,
        img: Image.Image,
        result: ScanResponse,
        colors: dict,
    ) -> None:
        """Draw token logo + large ticker only (no name, socials, or contract). Then price changes row."""
        name_box = HEADER_NAME_BOX
        ca_box = HEADER_CA_BOX
        logo_box = TOKEN_LOGO_BOX
        
        # ═══════════════════════════════════════════════════════════════
        # TOKEN LOGO (circle on left)
        # ═══════════════════════════════════════════════════════════════
        logo_url = result.overview.logo_uri if hasattr(result.overview, 'logo_uri') else None
        token_logo = self._fetch_token_logo(logo_url)
        
        if token_logo:
            circular_logo = self._draw_circle_mask(token_logo)
            img.paste(circular_logo, (logo_box["x"], logo_box["y"]), circular_logo)
        else:
            draw.ellipse(
                [(logo_box["x"], logo_box["y"]),
                 (logo_box["x"] + logo_box["size"], logo_box["y"] + logo_box["size"])],
                fill="#1a2a3a",
                outline=colors["primary"],
                width=2,
            )
            draw.text(
                (logo_box["x"] + 18, logo_box["y"] + 12),
                "?",
                font=self.font_token_ticker,
                fill=colors["primary"],
            )
        
        # ═══════════════════════════════════════════════════════════════
        # LARGE TICKER ONLY (no name, socials, or contract address)
        # ═══════════════════════════════════════════════════════════════
        symbol = result.overview.symbol[:10] if result.overview.symbol else "???"
        ticker_text = f"${symbol}"
        ticker_x = name_box["x"]
        ticker_y = name_box["y"] - 8  # Slightly higher for better vertical alignment with logo
        
        self._draw_text_glow(
            draw, (ticker_x, ticker_y), ticker_text,
            self.font_token_ticker_large, "#ffffff", "#002211", 2
        )
        
        # ═══════════════════════════════════════════════════════════════
        # RIGHT SIDE: Price Changes (no arrows — color is green/red)
        # ═══════════════════════════════════════════════════════════════
        changes_x = ca_box["x"]
        changes_y = ca_box["y"] + 5
        
        # Get price changes
        pct_24h = float(result.market.price_change_24h or 0)
        pct_1h = float(result.market.price_change_1h or 0)
        # Estimate 5m and 1m from 1h (since we don't have exact data)
        pct_5m = pct_1h / 12 if result.market.price_change_1h else 0
        pct_1m = pct_1h / 60 if result.market.price_change_1h else 0
        
        changes = [
            ("24h", pct_24h),
            ("1h", pct_1h),
            ("5m", pct_5m),
            ("1m", pct_1m),
        ]
        
        spacing = 140
        for i, (label, pct) in enumerate(changes):
            cx = changes_x + i * spacing
            
            if pct >= 0:
                pct_color = "#00ff66"
            else:
                pct_color = "#ff4455"
            
            pct_text = f"{'+' if pct >= 0 else ''}{pct:.1f}%"
            glow = "#003311" if pct >= 0 else "#331111"
            
            # Draw label (dimmer)
            self._draw_text_glow(draw, (cx, changes_y), label,
                                self.font_price_label, "#aabbbb", "#111111", 1)
            
            # Draw percentage only (no arrows — color is green/red)
            label_bbox = draw.textbbox((0, 0), label, font=self.font_price_label)
            label_w = label_bbox[2] - label_bbox[0]
            pct_x = cx + label_w + 10
            self._draw_text_glow(draw, (pct_x, changes_y), pct_text,
                                self.font_price_changes, pct_color, glow, 2)
    
    def _draw_score(
        self, 
        draw: ImageDraw.Draw, 
        score: float, 
        colors: dict,
    ) -> None:
        """Draw the score in digital style (1.7x size), centered in box. / in regular font (Digital has no slash)."""
        box = SCORE_BOX
        score_text = str(int(score))
        
        bbox = draw.textbbox((0, 0), score_text, font=self.font_score)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
        
        # "/" in regular font, "100" in Digital
        slash_bbox = draw.textbbox((0, 0), "/", font=self.font_score_slash)
        slash_width = slash_bbox[2] - slash_bbox[0]
        hundred_bbox = draw.textbbox((0, 0), "100", font=self.font_score_sub)
        hundred_width = hundred_bbox[2] - hundred_bbox[0]
        hundred_height = hundred_bbox[3] - hundred_bbox[1]
        
        total_width = text_width + 8 + slash_width + 8 + hundred_width
        
        # Center horizontally and vertically in box (moved down for centering)
        x = box["x"] + (box["width"] - total_width) // 2
        y_top = box["y"] + (box["height"] - text_height) // 2 + 8  # +8 nudge down
        y = y_top
        
        glow_colors = colors.get("score_glow", ["#001a0d", "#002211", "#003322", "#004433", "#005544"])
        for i, gc in enumerate(glow_colors):
            offset = 5 - i
            for dx, dy in [(-1,-1), (0,-1), (1,-1), (-1,0), (1,0), (-1,1), (0,1), (1,1)]:
                draw.text((x + dx * offset, y + dy * offset), score_text,
                         font=self.font_score, fill=gc)
        draw.text((x, y), score_text, font=self.font_score, fill=colors["primary"])
        # Slight highlight: green gets mint, orange/red get lighter tint of primary
        primary = colors["primary"]
        highlight_color = "#88ffaa" if primary == "#00ff41" else "#ffaa66" if primary == "#ff9900" else "#ff4466" if primary == "#ff003c" else primary
        draw.text((x - 1, y - 1), score_text, font=self.font_score, fill=highlight_color)
        draw.text((x, y), score_text, font=self.font_score, fill=colors["primary"])
        
        # "/" in regular font (Digital doesn't have slash)
        slash_x = x + text_width + 8
        # Align slash with the bottom baseline of the main score
        slash_y = y + text_height - (slash_bbox[3] - slash_bbox[1]) - 8
        self._draw_text_glow(draw, (slash_x, slash_y), "/", self.font_score_slash, "#ffffff", "#003322", 2)
        
        # "100" in Digital font - align with slash baseline (same Y position)
        hundred_x = slash_x + slash_width + 8
        # Align "100" to the same baseline as the slash
        hundred_y = slash_y + (slash_bbox[3] - slash_bbox[1]) - hundred_height
        self._draw_text_glow(draw, (hundred_x, hundred_y), "100", self.font_score_sub, "#ffffff", "#003322", 2)

    def _draw_info_panel(
        self,
        draw: ImageDraw.Draw,
        result: ScanResponse,
        colors: dict,
    ) -> None:
        """Draw MC, VOL, B/S, SNIPES, TOP 10, SOCIALS in the bottom-left box — bold labels, aligned values."""
        box = CHECKLIST_BOX
        x = box["x"] + 14
        y = box["y"] + 12
        line_height = 27
        label_color = "#ffffff"
        value_glow = "#001a0d"
        label_width = 72  # Fixed width so values align

        def row(label: str, value: str, value_color: str = "#00ff88") -> None:
            nonlocal y
            # Bold label
            self._draw_text_glow(draw, (x, y), label, self.font_checklist_value, label_color, "#0a0a0a", 1)
            # Value aligned at label_width
            self._draw_text_glow(draw, (x + label_width, y), value, self.font_checklist_value, value_color, value_glow, 2)
            y += line_height

        # MC
        mc_val = result.market.market_cap or (result.market.fully_diluted_valuation if result.market else None)
        mc_str = self._format_number(mc_val) if mc_val else "—"
        row("MC", mc_str)

        # VOL
        vol_val = result.market.volume_24h if result.market else None
        vol_str = self._format_number(vol_val) if vol_val else "—"
        row("VOL", vol_str)

        # B/S
        buy_24h = int(result.market.buy_24h or 0) if result.market else 0
        sell_24h = int(result.market.sell_24h or 0) if result.market else 0
        row("B/S", f"{buy_24h} / {sell_24h}")

        # SNIPES
        if result.snipers:
            cnt = result.snipers.block_zero_count or 0
            pct = float(result.snipers.block_zero_percentage or 0)
            snipe_color = "#00ff66" if pct < 15 else "#ffcc00" if pct < 30 else "#ff4455"
            row("SNIPES", f"{cnt} ({pct:.0f}%)", snipe_color)
        else:
            row("SNIPES", "—")

        # TOP 10
        if result.security and result.security.top_10_holder_percentage is not None:
            top10 = float(result.security.top_10_holder_percentage)
            # Tight: >25% = risk (red flag)
            top10_color = "#00ff66" if top10 <= 15 else "#ffcc00" if top10 <= 22 else "#ff8844" if top10 <= 30 else "#ff4455"
            row("TOP 10", f"{top10:.0f}%", top10_color)
        else:
            row("TOP 10", "—")

        # Meme/PumpFun (Solana): source, progress, graduated
        meme_info = getattr(result, "meme_info", None)
        if meme_info:
            src = (meme_info.source or "").replace("_dot_", ".").replace("_", " ").strip() or "—"
            prog = f"{int(meme_info.progress_percent)}%" if meme_info.progress_percent is not None else "—"
            grad = "Grad" if getattr(meme_info, "graduated", False) else "Bond"
            row("SOURCE", f"{src} {prog} {grad}", "#00ff88")

        # SOCIALS (checkmarks for which exist)
        has_web = bool(result.social and result.social.website)
        has_tw = bool(result.social and result.social.twitter)
        has_tg = bool(result.social and result.social.telegram)
        has_dc = bool(result.social and result.social.discord)
        check, cross = "✓", "✗"
        socials_parts = [
            f"Web{check if has_web else cross}",
            f"X{check if has_tw else cross}",
            f"TG{check if has_tg else cross}",
            f"DC{check if has_dc else cross}",
        ]
        socials_str = "  ".join(socials_parts)
        row("SOCIALS", socials_str, "#00ff88" if (has_web or has_tw or has_tg or has_dc) else "#666666")
    
    def _draw_checklist(
        self,
        draw: ImageDraw.Draw,
        result: ScanResponse,
        colors: dict,
    ) -> None:
        """Draw PumpFun-focused security info: Dev, Bundle, Sniper, Top10, Liq."""
        box = CHECKLIST_BOX
        
        x = box["x"] + 10
        y = box["y"] + 6
        line_height = 34
        
        # ═══════════════════════════════════════════════════════════════
        # ROW 1: DEV STATUS (most important for PumpFun)
        # ═══════════════════════════════════════════════════════════════
        if result.dev:
            dev_pct = float(result.dev.token_percentage or 0)
            if result.dev.sold_all or dev_pct == 0:
                dev_text = "SOLD ALL"
                dev_color = "#00ff66"
                dev_ok = True
            elif dev_pct < 2:
                dev_text = f"Holds {dev_pct:.1f}%"
                dev_color = "#88ff44"
                dev_ok = True
            elif dev_pct < 5:
                dev_text = f"Holds {dev_pct:.1f}%"
                dev_color = "#ffcc00"
                dev_ok = False
            elif dev_pct < 15:
                dev_text = f"Holds {dev_pct:.1f}%"
                dev_color = "#ff8844"
                dev_ok = False
            else:
                dev_text = f"HOLDS {dev_pct:.0f}%!"
                dev_color = "#ff4455"
                dev_ok = False
        else:
            dev_text = "Unknown"
            dev_color = "#888888"
            dev_ok = False
        
        self._draw_checklist_row(draw, x, y, "Dev", dev_text, dev_ok, dev_color)
        y += line_height
        
        # ═══════════════════════════════════════════════════════════════
        # ROW 2: BUNDLE % (bundled wallets from same funding source)
        # Uses Helius forensics data when available
        # ═══════════════════════════════════════════════════════════════
        bundle_pct = 0.0
        bundle_count = 0
        
        # Get bundle data from snipers analysis (populated by Helius forensics)
        if result.snipers:
            bundle_count = result.snipers.bundled_wallets or 0
            bundle_pct = float(result.snipers.bundled_percentage or 0)
        
        if bundle_pct < 5:
            bundle_text = f"{bundle_pct:.0f}%" if bundle_pct > 0 else "Clean"
            bundle_color = "#00ff66"
            bundle_ok = True
        elif bundle_pct < 15:
            bundle_text = f"{bundle_pct:.0f}%"
            bundle_color = "#ffcc00"
            bundle_ok = False
        elif bundle_pct < 30:
            bundle_text = f"{bundle_pct:.0f}%"
            bundle_color = "#ff8844"
            bundle_ok = False
        else:
            bundle_text = f"{bundle_pct:.0f}% ⚠"
            bundle_color = "#ff4455"
            bundle_ok = False
        
        self._draw_checklist_row(draw, x, y, "Bundle", bundle_text, bundle_ok, bundle_color)
        y += line_height
        
        # ═══════════════════════════════════════════════════════════════
        # ROW 3: SNIPER % (block 0 / first block buyers)
        # ═══════════════════════════════════════════════════════════════
        if result.snipers:
            sniper_pct = float(result.snipers.block_zero_percentage)
            sniper_count = result.snipers.block_zero_count or 0
            
            if sniper_pct < 3:
                sniper_text = f"{sniper_pct:.0f}%" if sniper_pct > 0 else "None"
                sniper_color = "#00ff66"
                sniper_ok = True
            elif sniper_pct < 10:
                sniper_text = f"{sniper_pct:.0f}% ({sniper_count})"
                sniper_color = "#88ff44"
                sniper_ok = True
            elif sniper_pct < 20:
                sniper_text = f"{sniper_pct:.0f}% ({sniper_count})"
                sniper_color = "#ffcc00"
                sniper_ok = False
            elif sniper_pct < 35:
                sniper_text = f"{sniper_pct:.0f}%"
                sniper_color = "#ff8844"
                sniper_ok = False
            else:
                sniper_text = f"{sniper_pct:.0f}% ⚠"
                sniper_color = "#ff4455"
                sniper_ok = False
        else:
            sniper_text = "???"
            sniper_color = "#888888"
            sniper_ok = False
        
        self._draw_checklist_row(draw, x, y, "Sniper", sniper_text, sniper_ok, sniper_color)
        y += line_height
        
        # ═══════════════════════════════════════════════════════════════
        # ROW 4: TOP 10 HOLDERS %
        # ═══════════════════════════════════════════════════════════════
        if result.security and result.security.top_10_holder_percentage is not None:
            top10 = float(result.security.top_10_holder_percentage)
            # Tight: >25% = red flag
            if top10 <= 15:
                top10_text = f"{top10:.0f}%"
                top10_color = "#00ff66"
                top10_ok = True
            elif top10 <= 22:
                top10_text = f"{top10:.0f}%"
                top10_color = "#88ff44"
                top10_ok = True
            elif top10 <= 30:
                top10_text = f"{top10:.0f}%"
                top10_color = "#ffcc00"
                top10_ok = False
            else:
                top10_text = f"{top10:.0f}% ⚠"
                top10_color = "#ff4455"
                top10_ok = False
        else:
            top10_text = "???"
            top10_color = "#888888"
            top10_ok = False
        
        self._draw_checklist_row(draw, x, y, "Top10", top10_text, top10_ok, top10_color)
        y += line_height
        
        # ═══════════════════════════════════════════════════════════════
        # ROW 5: LIQUIDITY (actual $ value)
        # ═══════════════════════════════════════════════════════════════
        liq_val = float(result.market.liquidity_usd) if result.market and result.market.liquidity_usd else 0
        if liq_val >= 100000:
            liq_text = f"${liq_val/1000:.0f}K"
            liq_color = "#00ff66"
            liq_ok = True
        elif liq_val >= 30000:
            liq_text = f"${liq_val/1000:.0f}K"
            liq_color = "#88ff44"
            liq_ok = True
        elif liq_val >= 10000:
            liq_text = f"${liq_val/1000:.1f}K"
            liq_color = "#ffcc00"
            liq_ok = False
        elif liq_val > 0:
            liq_text = f"${liq_val/1000:.1f}K"
            liq_color = "#ff8844"
            liq_ok = False
        else:
            liq_text = "Bonding"
            liq_color = "#888888"
            liq_ok = False
        
        self._draw_checklist_row(draw, x, y, "Liq", liq_text, liq_ok, liq_color)
    
    def _draw_checklist_row(
        self,
        draw: ImageDraw.Draw,
        x: int,
        y: int,
        label: str,
        value: str,
        is_ok: bool,
        value_color: str,
    ) -> None:
        """Draw a single checklist row with icon, label, and BOLD value."""
        # Icon
        icon = "●" if is_ok else "○"
        icon_color = "#00ff66" if is_ok else "#ff4455"
        glow = "#003311" if is_ok else "#331111"
        
        self._draw_text_glow(draw, (x, y), icon, self.font_checklist, icon_color, glow, 2)
        
        # Label (dim white)
        label_text = f"{label}:"
        self._draw_text_glow(draw, (x + 24, y), label_text, 
                            self.font_checklist, "#888888", "#111111", 1)
        
        # Value (BOLD, bright color) - using bold font for emphasis
        label_width = draw.textbbox((0, 0), label_text, font=self.font_checklist)[2]
        value_glow = "#003322" if is_ok else "#332211"
        self._draw_text_glow(draw, (x + 24 + label_width + 8, y), value, 
                            self.font_checklist_value, value_color, value_glow, 3)  # More glow for pop
    
    def _draw_footer(
        self,
        draw: ImageDraw.Draw,
        colors: dict,
    ) -> None:
        """Draw the footer tagline with glow."""
        box = FOOTER_BOX
        
        tagline = "KERO SCANNER  //  Real-Time Intel. Deploy with Confidence."
        
        # Glowing footer
        self._draw_text_glow(
            draw, (box["x"], box["y"]), tagline,
            self.font_footer, colors["primary"], "#003322", 2
        )
    
    def _draw_token_info(
        self,
        draw: ImageDraw.Draw,
        img: Image.Image,
        result: ScanResponse,
        colors: dict,
        ohlcv_data: list[dict] | None = None,
        chart_image_bytes: bytes | None = None,
    ) -> None:
        """Draw chart in the right panel. Uses embedded chart image (same as charts) when provided, else draws mini chart from OHLCV."""
        box = CHART_BOX
        box_x, box_y, box_w, box_h = box["x"], box["y"], box["width"], box["height"]

        if chart_image_bytes:
            # Use the same chart image as standalone charts (1m style from ChartGenerator)
            try:
                chart_img = Image.open(io.BytesIO(chart_image_bytes)).convert("RGB")
                chart_img = chart_img.resize((box_w, box_h), Image.Resampling.LANCZOS)
                img.paste(chart_img, (box_x, box_y))
            except Exception as e:
                logger.warning(f"Failed to embed chart image, falling back to mini chart: {e}")
                padding = 10
                chart_x, chart_y = box_x + padding, box_y + padding
                chart_width = box_w - padding * 2
                chart_height = box_h - padding * 2
                self._draw_mini_chart(draw, chart_x, chart_y, chart_width, chart_height, result, colors, ohlcv_data)
        else:
            # Fallback: draw mini chart from OHLCV (or simulated)
            padding = 10
            chart_x = box_x + padding
            chart_y = box_y + padding
            chart_width = box_w - padding * 2
            chart_height = box_h - padding * 2
            self._draw_mini_chart(draw, chart_x, chart_y, chart_width, chart_height, result, colors, ohlcv_data)

    def _overlay_card_character(self, img: Image.Image, color_level: str) -> None:
        """Overlay the tier-specific character (lobster-red / lobster-orange / lobstergreen) on the card."""
        tier_config = SCORE_TIERS.get(color_level, SCORE_TIERS["green"])
        character_path = tier_config.get("character")
        if not character_path or not character_path.exists():
            return
        try:
            lobster = Image.open(character_path).convert("RGBA")
            pw, ph = lobster.size
            margin_x, margin_y = 0, 0
            # Raise lobster by 100 pixels (subtract 100 from paste_y)
            paste_x = TEMPLATE_WIDTH - pw - margin_x
            paste_y = TEMPLATE_HEIGHT - ph - margin_y - 100
            if ph > TEMPLATE_HEIGHT:
                ratio = TEMPLATE_HEIGHT / ph
                new_w = int(pw * ratio)
                lobster = lobster.resize((new_w, TEMPLATE_HEIGHT), Image.Resampling.LANCZOS)
                pw, ph = lobster.size
                paste_x = TEMPLATE_WIDTH - pw - margin_x
                paste_y = TEMPLATE_HEIGHT - ph - margin_y - 100
            img.paste(lobster, (paste_x, paste_y), lobster)
        except Exception as e:
            logger.debug("Card character overlay skipped: %s", e)
    
    def _is_dead_token(self, result: ScanResponse) -> bool:
        """Check if token is dead: no buys in 5m, MC at launch level (3.5k-4k), < 5 holders."""
        if not result.market:
            return False
        
        buy_5m = getattr(result.market, "buy_5m", None)
        if buy_5m is None or buy_5m != 0:
            return False
        
        mc_value = result.market.market_cap or result.market.fully_diluted_valuation
        if mc_value is None:
            return False
        
        mc_float = float(mc_value)
        if not (3500 <= mc_float <= 4000):
            return False
        
        holder_count = None
        if result.overview and result.overview.holder_count is not None:
            holder_count = result.overview.holder_count
        elif result.holders:
            holder_count = len(result.holders)
        
        if holder_count is None or holder_count >= 5:
            return False
        
        return True
    
    def _overlay_dead_label(self, draw: ImageDraw.Draw, img: Image.Image) -> None:
        """Draw a giant 'DEAD' overlay covering the card."""
        try:
            # Create a semi-transparent dark overlay
            overlay = Image.new("RGBA", img.size, (0, 0, 0, 180))  # Dark overlay with ~70% opacity
            img.paste(overlay, (0, 0), overlay)
            
            # Recreate draw object after overlay paste
            draw = ImageDraw.Draw(img)
            
            # Draw giant "DEAD" text in the center
            text = "DEAD"
            
            # Use a very large font size
            font_size = 200
            try:
                # Try to load a bold font for the dead label
                orbitron_path = FONTS_DIR / "Orbitron-Bold.ttf"
                if orbitron_path.exists():
                    font = ImageFont.truetype(str(orbitron_path), font_size)
                else:
                    # Fallback to default font
                    font = ImageFont.load_default()
            except Exception:
                font = ImageFont.load_default()
            
            # Get text dimensions
            bbox = draw.textbbox((0, 0), text, font=font)
            text_width = bbox[2] - bbox[0]
            text_height = bbox[3] - bbox[1]
            
            # Center the text
            x = (TEMPLATE_WIDTH - text_width) // 2
            y = (TEMPLATE_HEIGHT - text_height) // 2
            
            # Draw text with glow effect (multiple layers for visibility)
            # Draw shadow/glow layers (thick outline)
            for offset_x in range(-8, 9, 2):
                for offset_y in range(-8, 9, 2):
                    if offset_x == 0 and offset_y == 0:
                        continue
                    draw.text(
                        (x + offset_x, y + offset_y),
                        text,
                        font=font,
                        fill="#000000"  # Black shadow
                    )
            
            # Draw main text in bright red
            draw.text(
                (x, y),
                text,
                font=font,
                fill="#ff003c"  # Bright red
            )
            
            logger.info("Added DEAD overlay to card")
        except Exception as e:
            logger.warning(f"Failed to add DEAD overlay: {e}")
    
    def _draw_mini_chart(
        self,
        draw: ImageDraw.Draw,
        x: int,
        y: int,
        width: int,
        height: int,
        result: ScanResponse,
        colors: dict,
        ohlcv_data: list[dict] | None = None,
    ) -> None:
        """Draw a clean, professional candlestick chart - TradingView style."""
        
        # ═══════════════════════════════════════════════════════════════
        # CLEAN CHART - Full size, professional look
        # ═══════════════════════════════════════════════════════════════
        
        # ═══════════════════════════════════════════════════════════════
        # CHART LAYOUT - Reserve space for axes
        # ═══════════════════════════════════════════════════════════════
        
        # Reserve space: left for price axis, bottom for time axis
        axis_padding = 45  # Left side for price labels
        bottom_padding = 22  # Bottom for time labels
        top_padding = 8
        right_padding = 55  # Right side for current price indicator
        
        chart_x = x + axis_padding
        chart_y = y + top_padding
        chart_w = width - axis_padding - right_padding
        chart_h = height - top_padding - bottom_padding
        
        # Dark background for entire area
        draw.rectangle(
            [(x, y), (x + width, y + height)],
            fill="#0a0e14",
            outline="#1a3025",
            width=2
        )
        
        # ─── GRID LINES ───
        grid_color = "#152520"  # Slightly visible green-tinted grid
        grid_color_light = "#0d1a15"
        
        # Horizontal grid lines (5 lines)
        for i in range(1, 6):
            line_y = chart_y + (chart_h * i // 6)
            # Alternate between light and normal
            color = grid_color if i % 2 == 0 else grid_color_light
            draw.line([(chart_x, line_y), (chart_x + chart_w, line_y)], fill=color, width=1)
        
        # Vertical grid lines (5 lines)
        for i in range(1, 5):
            line_x = chart_x + (chart_w * i // 5)
            draw.line([(line_x, chart_y), (line_x, chart_y + chart_h)], fill=grid_color_light, width=1)
        
        # ═══════════════════════════════════════════════════════════════
        # USE REAL OHLCV DATA - FILTER OUT DEAD TIME
        # ═══════════════════════════════════════════════════════════════
        
        # Get price change for indicator (always needed)
        pct_1h = float(result.market.price_change_1h or 0)
        
        ohlc_data = []
        candle_times = []  # Track timestamps for dynamic time labels
        
        if ohlcv_data:
            # USE REAL DATA only - no fake/simulated candles
            logger.info(f"[Chart] Processing {len(ohlcv_data)} candles from API")
            for candle in ohlcv_data:
                o = float(candle.get("o", 0))
                h = float(candle.get("h", 0))
                l = float(candle.get("l", 0))
                c = float(candle.get("c", 0))
                unix_time = candle.get("unixTime", 0)
                if o > 0 and h > 0 and l > 0 and c > 0:
                    ohlc_data.append((o, h, l, c))
                    candle_times.append(unix_time)
            logger.info(f"[Chart] Using {len(ohlc_data)} real candles")
        
        # No simulated/fake candles - if no real data, show placeholder
        if not ohlc_data:
            try:
                font = ImageFont.truetype(str(FONTS_DIR / "Inter-Medium.ttf"), 18)
            except Exception:
                font = ImageFont.load_default()
            msg = "No chart data"
            bbox = draw.textbbox((0, 0), msg, font=font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            tx = x + (width - tw) // 2
            ty = y + (height - th) // 2
            draw.rectangle([(x, y), (x + width, y + height)], fill="#0a0e14", outline="#1a3025", width=2)
            draw.text((tx, ty), msg, fill=colors.get("text", "#888888"), font=font)
            return
        
        num_candles = len(ohlc_data)
        candle_spacing = chart_w / num_candles
        candle_body_width = int(candle_spacing * 0.6)
        
        # ═══════════════════════════════════════════════════════════════
        # NORMALIZE PRICES - Use actual highs/lows so full range is visible
        # ═══════════════════════════════════════════════════════════════
        
        # Use data range from lows and highs only (exclude zeros)
        valid_lows = [ohlc[2] for ohlc in ohlc_data if ohlc[2] and ohlc[2] > 0]
        valid_highs = [ohlc[1] for ohlc in ohlc_data if ohlc[1] and ohlc[1] > 0]
        if not valid_lows or not valid_highs:
            valid_lows = [ohlc[2] for ohlc in ohlc_data]
            valid_highs = [ohlc[1] for ohlc in ohlc_data]
        min_price = min(valid_lows) if valid_lows else 0
        max_price = max(valid_highs) if valid_highs else 1
        price_range = max_price - min_price
        
        # Symmetric padding so highs and lows are not flush with edges (5% each side)
        if price_range <= 0 or (min_price > 0 and price_range < min_price * 0.001):
            pad = min_price * 0.02 if min_price > 0 else max_price * 0.02
            min_price = max(0, min_price - pad)
            max_price = max_price + pad
            price_range = max_price - min_price
        else:
            pad = price_range * 0.05
            min_price -= pad
            max_price += pad
            price_range = max_price - min_price
        
        if price_range <= 0:
            price_range = 1
        
        # Map full price range to full chart height (high at top, low at bottom)
        def price_to_y(p):
            norm = (p - min_price) / price_range
            norm = max(0, min(1, norm))
            return int(chart_y + (1 - norm) * chart_h)
        
        # ═══════════════════════════════════════════════════════════════
        # Y-AXIS LABELS - High/Low on the RIGHT side (outside chart)
        # ═══════════════════════════════════════════════════════════════
        
        label_color = "#6aaa8a"  # Bright green
        
        # Get chart high/low prices
        chart_low = min(ohlc[2] for ohlc in ohlc_data)
        chart_high = max(ohlc[1] for ohlc in ohlc_data)
        
        # Helper to format prices nicely
        def format_price_short(p):
            if p >= 1_000_000:
                return f"${p/1_000_000:.1f}M"
            elif p >= 1_000:
                return f"${p/1_000:.1f}K"
            elif p >= 1:
                return f"${p:.2f}"
            elif p >= 0.001:
                return f"${p:.4f}"
            else:
                # For very small prices, show significant digits
                return f"${p:.6f}"
        
        # Y-axis labels on the RIGHT side of chart (won't overlap with info text)
        # High label at top-right corner
        high_label = format_price_short(chart_high)
        draw.text(
            (chart_x + chart_w - 60, chart_y + 22),  # Below the 1H badge
            f"H: {high_label}",
            font=self.font_info_small,
            fill=label_color,
        )
        # Low label at bottom-right corner
        low_label = format_price_short(chart_low)
        draw.text(
            (chart_x + chart_w - 60, chart_y + chart_h - 30),  # Above the price % indicator
            f"L: {low_label}",
            font=self.font_info_small,
            fill=label_color,
        )
        
        
        # ═══════════════════════════════════════════════════════════════
        # X-AXIS TIME LABELS
        # ═══════════════════════════════════════════════════════════════
        
        # Calculate actual time range if we have timestamps
        range_minutes = 20  # Default
        if candle_times and len(candle_times) >= 2:
            range_seconds = max(candle_times) - min(candle_times)
            range_minutes = max(1, int(range_seconds / 60))
        
        # Simple 3-point labels
        time_labels = [f"-{range_minutes}m", f"-{range_minutes//2}m", "Now"]
        
        for i, label in enumerate(time_labels):
            label_x = chart_x + (chart_w * i // 2)
            x_offset = -20 if i == 2 else -10
            draw.text(
                (label_x + x_offset, y + height - 16),
                label,
                font=self.font_info_small,
                fill=label_color
            )
        
        # ═══════════════════════════════════════════════════════════════
        # DRAW CANDLES - Brighter, more visible colors
        # ═══════════════════════════════════════════════════════════════
        
        for i, (o, h, l, c) in enumerate(ohlc_data):
            cx = chart_x + i * candle_spacing + candle_spacing / 2
            
            is_green = c >= o
            
            # Bright neon colors for visibility
            if is_green:
                body_color = "#00ff88"  # Bright green
                wick_color = "#00cc66"
            else:
                body_color = "#ff4466"  # Bright red
                wick_color = "#cc3355"
            
            # Wick (centered line) - thicker
            wick_x = int(cx)
            draw.line(
                [(wick_x, price_to_y(h)), (wick_x, price_to_y(l))],
                fill=wick_color,
                width=2
            )
            
            # Body
            body_left = int(cx - candle_body_width / 2)
            body_right = int(cx + candle_body_width / 2)
            body_top = price_to_y(max(o, c))
            body_bottom = price_to_y(min(o, c))
            
            # Ensure minimum body height for visibility
            if body_bottom - body_top < 3:
                body_bottom = body_top + 3
            
            draw.rectangle(
                [(body_left, body_top), (body_right, body_bottom)],
                fill=body_color
            )
        
        # ═══════════════════════════════════════════════════════════════
        # CURRENT PRICE LINE & INDICATOR
        # ═══════════════════════════════════════════════════════════════
        
        last_close = ohlc_data[-1][3]
        price_y = price_to_y(last_close)
        line_color = "#00ff88" if pct_1h >= 0 else "#ff4466"
        
        # Dashed horizontal line at current price
        dash_len = 5
        for dx in range(0, chart_w, dash_len * 2):
            draw.line(
                [(chart_x + dx, price_y), (chart_x + dx + dash_len, price_y)],
                fill=line_color,
                width=1
            )
        
        # Helper: Format price nicely
        def format_short_price(p):
            """Format price compactly for labels."""
            if p < 0.00001:
                # Very small - use scientific-ish notation
                exp = 0
                temp = p
                while temp < 1 and exp < 10:
                    temp *= 10
                    exp += 1
                return f".{int(temp):.0f}e-{exp}"
            elif p < 0.001:
                return f"${p:.6f}"[:-2]  # Trim last 2 digits
            elif p < 1:
                return f"${p:.4f}"
            elif p < 1000:
                return f"${p:.2f}"
            else:
                return f"${p/1000:.1f}K"
        
        # Current price box on right side - show % change from chart open
        pct_from_open = 0
        if ohlc_data[0][0] > 0:
            pct_from_open = ((last_close - ohlc_data[0][0]) / ohlc_data[0][0]) * 100
        
        price_text = f"{'+' if pct_from_open >= 0 else ''}{pct_from_open:.1f}%"
        
        # Calculate box width based on text
        price_bbox = draw.textbbox((0, 0), price_text, font=self.font_info_small)
        box_width = price_bbox[2] - price_bbox[0] + 12
        box_x = chart_x + chart_w - box_width - 2
        
        # Ensure the box doesn't go outside chart bounds
        box_y_top = max(chart_y + 22, price_y - 10)  # Below 1H badge
        box_y_bottom = min(chart_y + chart_h - 2, price_y + 10)
        
        draw.rectangle(
            [(box_x, box_y_top), (chart_x + chart_w - 2, box_y_bottom)],
            fill=line_color
        )
        draw.text(
            (box_x + 5, box_y_top + 2),
            price_text,
            font=self.font_info_small,
            fill="#000000"
        )
        
        # ═══════════════════════════════════════════════════════════════
        # CHART INFO BAR - Top left corner (candle count + time range)
        # ═══════════════════════════════════════════════════════════════
        
        # Build info text with candle count and time range
        if candle_times and len(candle_times) >= 2:
            range_minutes = max(1, int((max(candle_times) - min(candle_times)) / 60))
            info_text = f"{len(ohlc_data)} candles | {range_minutes}m"
        else:
            info_text = f"{len(ohlc_data)} candles"
        
        # Draw semi-transparent background for info text
        info_bbox = draw.textbbox((0, 0), info_text, font=self.font_info_small)
        info_width = info_bbox[2] - info_bbox[0]
        
        draw.rectangle(
            [(chart_x + 2, chart_y + 2), (chart_x + info_width + 10, chart_y + 18)],
            fill="#0a1410",  # Dark background
        )
        draw.text(
            (chart_x + 5, chart_y + 3),
            info_text,
            font=self.font_info_small,
            fill="#6aaa8a"  # Bright green
        )
        
        # ═══════════════════════════════════════════════════════════════
        # 1H CHANGE BADGE - Top right of chart
        # ═══════════════════════════════════════════════════════════════
        
        badge_text = f"1H: {'+' if pct_1h >= 0 else ''}{pct_1h:.1f}%"
        badge_color = "#00ff88" if pct_1h >= 0 else "#ff4466"
        
        # Calculate badge width based on text
        badge_bbox = draw.textbbox((0, 0), badge_text, font=self.font_info_small)
        badge_width = badge_bbox[2] - badge_bbox[0] + 10
        badge_x = chart_x + chart_w - badge_width - 2
        
        draw.rectangle(
            [(badge_x, chart_y + 2), (chart_x + chart_w - 2, chart_y + 18)],
            fill=badge_color,
            outline=None
        )
        draw.text(
            (badge_x + 5, chart_y + 3),
            badge_text,
            font=self.font_info_small,
            fill="#000000"
        )
    
    def _format_age(self, seconds: int | None) -> str:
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
    
    def _draw_chart_placeholder(
        self,
        draw: ImageDraw.Draw,
        colors: dict,
    ) -> None:
        """Draw a placeholder when no chart data is available."""
        box = CHART_BOX
        
        # Center text
        text = "📊 Chart Loading..."
        bbox = draw.textbbox((0, 0), text, font=self.font_title)
        text_width = bbox[2] - bbox[0]
        
        x = box["x"] + (box["width"] - text_width) // 2
        y = box["y"] + box["height"] // 2
        
        draw.text((x, y), text, font=self.font_title, fill=colors["secondary"])
    
    def _format_number(self, value: Decimal | float | None) -> str:
        """Format number with K/M/B suffix."""
        if value is None:
            return "N/A"
        
        num = float(value)
        
        if num >= 1_000_000_000:
            return f"${num / 1_000_000_000:.2f}B"
        elif num >= 1_000_000:
            return f"${num / 1_000_000:.2f}M"
        elif num >= 1_000:
            return f"${num / 1_000:.2f}K"
        elif num >= 1:
            return f"${num:.2f}"
        else:
            return f"${num:.6f}"
    
    def generate(
        self,
        result: ScanResponse,
        ohlcv_data: list[dict] | None = None,
        chart_image_bytes: bytes | None = None,
    ) -> bytes:
        """
        Generate a scan card image from the scan result.

        Args:
            result: The complete scan response
            ohlcv_data: Optional OHLCV for fallback mini chart when chart_image_bytes is not used
            chart_image_bytes: Optional PNG bytes from ChartGenerator (1m style) - same as standalone charts

        Returns:
            PNG image as bytes
        """
        score = float(result.scores.overall_score) if result.scores else 50.0
        try:
            img, color_level = self._get_template(score)
        except FileNotFoundError as e:
            logger.error(f"Template not found: {e}")
            raise

        colors = COLORS[color_level]
        draw = ImageDraw.Draw(img)

        # Token profile + score + bottom-left info panel + chart
        self._draw_header(draw, img, result, colors)
        self._draw_score(draw, score, colors)
        self._draw_info_panel(draw, result, colors)
        self._draw_token_info(draw, img, result, colors, ohlcv_data, chart_image_bytes)

        # Overlay tier-specific character (lobster-red / lobster-orange / lobstergreen)
        self._overlay_card_character(img, color_level)
        
        # Overlay "DEAD" if token is dead
        if self._is_dead_token(result):
            self._overlay_dead_label(draw, img)

        # Save to bytes
        output = io.BytesIO()
        img.save(output, format="PNG", optimize=True)
        output.seek(0)
        
        return output.getvalue()
    
    def generate_to_file(self, result: ScanResponse, output_path: str | Path) -> Path:
        """
        Generate a scan card and save to file.
        
        Args:
            result: The complete scan response
            output_path: Where to save the image
            
        Returns:
            Path to the saved file
        """
        img_bytes = self.generate(result)
        
        output_path = Path(output_path)
        output_path.write_bytes(img_bytes)
        
        return output_path


# Global instance (lazy initialization)
_generator: Optional[ScanCardGenerator] = None


def get_card_generator() -> ScanCardGenerator:
    """Get or create the card generator instance."""
    global _generator
    if _generator is None:
        _generator = ScanCardGenerator()
    return _generator


def generate_scan_card(
    result: ScanResponse,
    ohlcv_data: list[dict] | None = None,
    chart_image_bytes: bytes | None = None,
) -> bytes:
    """
    Convenience function to generate a scan card.

    Args:
        result: The scan response
        ohlcv_data: Optional OHLCV for fallback mini chart
        chart_image_bytes: Optional PNG from ChartGenerator (1m) - same chart as standalone charts

    Returns:
        PNG image as bytes
    """
    generator = get_card_generator()
    return generator.generate(result, ohlcv_data, chart_image_bytes)
