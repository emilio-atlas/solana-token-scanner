"""
Chart Generator Service

Generates professional candlestick charts with volume for Telegram.
Similar to TTF Bot style with dark theme and proper formatting.
"""

import io
import logging
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional

import matplotlib
matplotlib.use('Agg')  # Non-interactive backend for server use

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import matplotlib.font_manager as fm
from matplotlib.patches import Rectangle
import numpy as np

logger = logging.getLogger(__name__)

# Digital font (same as scan card score) for loading screen
_CHART_BASE = Path(__file__).resolve().parent.parent
DIGITAL_FONT_PATH = _CHART_BASE / "public" / "fonts" / "Digital" / "Technology-Bold.ttf"


# ═══════════════════════════════════════════════════════════════════════════════
# CHART STYLE CONFIGURATION (Dark theme like TTF Bot)
# ═══════════════════════════════════════════════════════════════════════════════

CHART_STYLE = {
    "background": "#0d1117",      # Dark background
    "grid": "#21262d",            # Subtle grid
    "text": "#c9d1d9",            # Light text
    "candle_up": "#00ff88",       # Green candles
    "candle_down": "#ff4466",     # Red candles
    "volume_up": "#00ff8844",     # Green volume (transparent)
    "volume_down": "#ff446644",   # Red volume (transparent)
    "wick": "#888888",            # Candle wicks
    "axis": "#30363d",            # Axis lines
}

# Timeframe configurations (key = user-friendly, value.tf = Birdeye API format)
TIMEFRAMES = {
    "1m": {"tf": "1m", "bars": 60, "label": "1 Minute"},
    "5m": {"tf": "5m", "bars": 60, "label": "5 Minutes"},
    "15m": {"tf": "15m", "bars": 60, "label": "15 Minutes"},
    "1h": {"tf": "1H", "bars": 48, "label": "1 Hour"},
    "4h": {"tf": "4H", "bars": 48, "label": "4 Hours"},
    "1d": {"tf": "1D", "bars": 30, "label": "1 Day"},
}

# Fallback order: when requested timeframe has no data, try these in order
TIMEFRAME_FALLBACK = {
    "1d": ["4h", "1h", "15m", "5m", "1m"],  # 1d -> try smaller
    "4h": ["1h", "15m", "5m", "1m"],
    "1h": ["15m", "5m", "1m"],
    "15m": ["5m", "1m"],
    "5m": ["1m"],
    "1m": [],  # No fallback for 1m
}


class ChartGeneratorService:
    """
    Generate professional candlestick charts for Telegram.
    """
    
    def __init__(self, birdeye_provider):
        self.provider = birdeye_provider

    def generate_loading_placeholder(
        self,
        chain: str = "",
        address: str = "",
        subtitle: str = "Analyzing...",
    ) -> bytes:
        """
        Generate a loading HUD image (dark theme) for cinematic scan sequence.
        Uses the same big DIGITAL font (Technology-Bold) as the scan card score.
        Sync; returns PNG bytes. Uses same figsize as charts for consistent size.
        """
        fig, ax = plt.subplots(1, 1, figsize=(10, 6), facecolor=CHART_STYLE["background"])
        ax.set_facecolor(CHART_STYLE["background"])
        ax.axis("off")

        # Big DIGITAL font for main loading text (same as score on scan card)
        digital_font_prop = None
        if DIGITAL_FONT_PATH.exists():
            try:
                digital_font_prop = fm.FontProperties(fname=str(DIGITAL_FONT_PATH))
            except Exception as e:
                logger.debug("Could not load Digital font for loading screen: %s", e)

        chain_upper = (chain or "token").upper()
        title = f"Kero Scanner  |  {chain_upper}"
        ax.text(0.5, 0.62, title, color=CHART_STYLE["text"], fontsize=14, fontweight="bold", ha="center", va="center")
        # Main loading text in big DIGITAL font (like score)
        if digital_font_prop is not None:
            ax.text(0.5, 0.45, subtitle, color=CHART_STYLE["candle_up"], fontsize=42, ha="center", va="center", fontproperties=digital_font_prop)
        else:
            ax.text(0.5, 0.45, subtitle, color=CHART_STYLE["candle_up"], fontsize=28, fontweight="bold", ha="center", va="center")
        if address:
            short = f"{address[:8]}...{address[-6:]}" if len(address) > 18 else address
            ax.text(0.5, 0.30, short, color=CHART_STYLE["grid"], fontsize=10, ha="center", va="center", family="monospace")
        ax.text(0.5, 0.12, "◐", color=CHART_STYLE["text"], fontsize=24, ha="center", va="center")
        buf = io.BytesIO()
        fig.savefig(
            buf,
            format="png",
            dpi=150,
            facecolor=CHART_STYLE["background"],
            edgecolor="none",
            bbox_inches="tight",
            pad_inches=0.15,
        )
        plt.close(fig)
        buf.seek(0)
        return buf.getvalue()

    async def generate_chart(
        self,
        chain: str,
        address: str,
        timeframe: str = "15m",
        token_name: str = "",
        token_symbol: str = "",
        with_fallback: bool = True,
    ) -> tuple[Optional[bytes], str]:
        """
        Generate a candlestick chart image with automatic timeframe fallback.
        
        Args:
            chain: Blockchain (e.g., "solana")
            address: Token contract address
            timeframe: Chart timeframe (1m, 5m, 15m, 1h, 4h, 1d)
            token_name: Token name for title
            token_symbol: Token symbol for title
            with_fallback: If True, try smaller timeframes when not enough data
            
        Returns:
            Tuple of (PNG image bytes or None, actual timeframe used)
        """
        # Build list of timeframes to try
        timeframes_to_try = [timeframe]
        if with_fallback:
            timeframes_to_try.extend(TIMEFRAME_FALLBACK.get(timeframe, []))
        
        for try_tf in timeframes_to_try:
            result = await self._try_generate_chart(
                chain=chain,
                address=address,
                timeframe=try_tf,
                token_name=token_name,
                token_symbol=token_symbol,
            )
            
            if result:
                if try_tf != timeframe:
                    logger.info(f"Fallback: {timeframe} -> {try_tf} (not enough data)")
                return result, try_tf
        
        logger.warning(f"No data available for any timeframe")
        return None, timeframe
    
    def generate_chart_from_ohlcv(
        self,
        ohlcv_data: list[dict],
        token_name: str = "",
        token_symbol: str = "",
        timeframe_label: str = "1 Second",
    ) -> Optional[bytes]:
        """
        Render chart from pre-built OHLC data (e.g. 1s reconstruction from txs).
        Sync; call from async via asyncio.to_thread if needed.
        Returns PNG image bytes or None.
        """
        if not ohlcv_data:
            return None
        try:
            return self._render_chart(
                ohlcv_data,
                token_name=token_name,
                token_symbol=token_symbol,
                timeframe_label=timeframe_label,
            )
        except Exception as e:
            logger.error(f"Chart render from OHLC failed: {e}", exc_info=True)
            return None
    
    async def _try_generate_chart(
        self,
        chain: str,
        address: str,
        timeframe: str,
        token_name: str = "",
        token_symbol: str = "",
    ) -> Optional[bytes]:
        """
        Try to generate chart for a specific timeframe.
        
        Returns:
            PNG image bytes or None if not enough data
        """
        try:
            # Get timeframe config
            tf_config = TIMEFRAMES.get(timeframe, TIMEFRAMES["15m"])
            
            # Fetch OHLCV data from Birdeye
            ohlcv_data = await self.provider.get_ohlcv(
                chain=chain,
                address=address,
                timeframe=tf_config["tf"],  # Use Birdeye's timeframe format
                limit=tf_config["bars"],
            )
            
            # Accept even 1 candle so scan card always gets new chart style (no fake candles)
            min_candles = 1
            
            if not ohlcv_data or len(ohlcv_data) < min_candles:
                logger.debug(f"Not enough data for {timeframe}: {len(ohlcv_data) if ohlcv_data else 0} candles")
                return None
            
            # Generate the chart
            return self._render_chart(
                ohlcv_data,
                token_name=token_name,
                token_symbol=token_symbol,
                timeframe_label=tf_config["label"],
            )
            
        except Exception as e:
            logger.error(f"Chart generation failed for {timeframe}: {e}", exc_info=True)
            return None
    
    def _render_chart(
        self,
        ohlcv_data: list[dict],
        token_name: str = "",
        token_symbol: str = "",
        timeframe_label: str = "",
    ) -> bytes:
        """
        Render candlestick chart with volume using matplotlib.
        
        Returns PNG image bytes.
        """
        # Parse OHLCV data
        times = []
        opens = []
        highs = []
        lows = []
        closes = []
        volumes = []
        
        for candle in ohlcv_data:
            # Parse timestamp
            ts = candle.get("unixTime", 0)
            if ts:
                times.append(datetime.fromtimestamp(ts, tz=timezone.utc))
            
            opens.append(float(candle.get("o", 0)))
            highs.append(float(candle.get("h", 0)))
            lows.append(float(candle.get("l", 0)))
            closes.append(float(candle.get("c", 0)))
            volumes.append(float(candle.get("v", 0)))
        
        if not times:
            raise ValueError("No valid candle data")
        
        # Convert to numpy arrays
        opens = np.array(opens)
        highs = np.array(highs)
        lows = np.array(lows)
        closes = np.array(closes)
        volumes = np.array(volumes)
        
        # ═══════════════════════════════════════════════════════════════════════
        # CREATE FIGURE WITH DARK THEME
        # ═══════════════════════════════════════════════════════════════════════
        
        fig, (ax_price, ax_volume) = plt.subplots(
            2, 1,
            figsize=(10, 6),
            gridspec_kw={'height_ratios': [3, 1]},
            facecolor=CHART_STYLE["background"],
        )
        
        # Style axes
        for ax in [ax_price, ax_volume]:
            ax.set_facecolor(CHART_STYLE["background"])
            ax.tick_params(colors=CHART_STYLE["text"], labelsize=9)
            ax.spines['top'].set_visible(False)
            ax.spines['right'].set_color(CHART_STYLE["axis"])
            ax.spines['bottom'].set_color(CHART_STYLE["axis"])
            ax.spines['left'].set_color(CHART_STYLE["axis"])
            ax.grid(True, color=CHART_STYLE["grid"], alpha=0.5, linestyle='-', linewidth=0.5)
        
        # ═══════════════════════════════════════════════════════════════════════
        # DRAW CANDLESTICKS
        # ═══════════════════════════════════════════════════════════════════════
        
        # Calculate candle width based on time gaps
        if len(times) > 1:
            time_diff = (times[1] - times[0]).total_seconds()
            candle_width = time_diff * 0.8 / 86400  # Convert to matplotlib date units
        else:
            candle_width = 0.0005
        
        for i in range(len(times)):
            # Determine color
            is_up = closes[i] >= opens[i]
            color = CHART_STYLE["candle_up"] if is_up else CHART_STYLE["candle_down"]
            
            # Draw wick (high-low line)
            ax_price.plot(
                [mdates.date2num(times[i]), mdates.date2num(times[i])],
                [lows[i], highs[i]],
                color=color,
                linewidth=1,
            )
            
            # Draw body (open-close rectangle)
            body_bottom = min(opens[i], closes[i])
            body_height = abs(closes[i] - opens[i])
            
            rect = Rectangle(
                (mdates.date2num(times[i]) - candle_width/2, body_bottom),
                candle_width,
                body_height if body_height > 0 else lows[i] * 0.0001,  # Min height
                facecolor=color,
                edgecolor=color,
                linewidth=0.5,
            )
            ax_price.add_patch(rect)
        
        # ═══════════════════════════════════════════════════════════════════════
        # DRAW VOLUME BARS
        # ═══════════════════════════════════════════════════════════════════════
        
        for i in range(len(times)):
            is_up = closes[i] >= opens[i]
            color = CHART_STYLE["volume_up"] if is_up else CHART_STYLE["volume_down"]
            
            ax_volume.bar(
                mdates.date2num(times[i]),
                volumes[i],
                width=candle_width,
                color=color,
                edgecolor=color,
            )
        
        # ═══════════════════════════════════════════════════════════════════════
        # FORMAT AXES
        # ═══════════════════════════════════════════════════════════════════════
        
        # Price axis formatting
        ax_price.yaxis.set_label_position("right")
        ax_price.yaxis.tick_right()
        
        # Format price labels (handle small numbers)
        data_low = min(lows)
        data_high = max(highs)
        price_range = data_high - data_low
        # Ensure non-zero range so chart shows full high/low (min 2% of level)
        if price_range <= 0:
            level = data_high if data_high > 0 else 1
            price_range = level * 0.02
            data_low = data_high - price_range
        elif price_range < (data_low or data_high) * 0.001:
            level = data_high or data_low or 1
            price_range = level * 0.02
            data_low = data_high - price_range
        # Symmetric padding so all highs and lows are visible (5% top and bottom)
        y_padding = price_range * 0.05
        y_min = data_low - y_padding
        y_max = data_high + y_padding
        ax_price.set_ylim(y_min, y_max)
        if max(highs) < 0.0001:
            ax_price.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, p: f'${x:.8f}'))
        elif max(highs) < 0.01:
            ax_price.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, p: f'${x:.6f}'))
        elif max(highs) < 1:
            ax_price.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, p: f'${x:.4f}'))
        else:
            ax_price.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, p: f'${x:.2f}'))
        
        # Volume axis formatting
        ax_volume.yaxis.set_label_position("right")
        ax_volume.yaxis.tick_right()
        ax_volume.yaxis.set_major_formatter(plt.FuncFormatter(self._format_volume))
        
        # Time axis formatting
        ax_volume.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
        ax_volume.xaxis.set_major_locator(mdates.AutoDateLocator())
        plt.setp(ax_volume.xaxis.get_majorticklabels(), rotation=0, ha='center')
        
        # Hide x-axis labels on price chart
        ax_price.set_xticklabels([])
        
        # ═══════════════════════════════════════════════════════════════════════
        # ADD TITLE AND INFO
        # ═══════════════════════════════════════════════════════════════════════
        
        # Title
        title = f"{token_name} ({token_symbol})" if token_name else "Chart"
        if timeframe_label:
            title += f" - {timeframe_label}"
        
        ax_price.set_title(
            title,
            color=CHART_STYLE["text"],
            fontsize=12,
            fontweight='bold',
            loc='left',
            pad=10,
        )
        
        # Current price indicator
        current_price = closes[-1]
        price_change = ((closes[-1] - opens[0]) / opens[0]) * 100 if opens[0] > 0 else 0
        change_color = CHART_STYLE["candle_up"] if price_change >= 0 else CHART_STYLE["candle_down"]
        change_str = f"+{price_change:.2f}%" if price_change >= 0 else f"{price_change:.2f}%"
        
        # Add price info text
        info_text = f"Price: ${current_price:.8f}" if current_price < 0.0001 else f"Price: ${current_price:.6f}"
        ax_price.text(
            0.99, 0.97,
            f"{info_text}  {change_str}",
            transform=ax_price.transAxes,
            color=change_color,
            fontsize=10,
            fontweight='bold',
            ha='right',
            va='top',
        )
        
        # Volume label
        ax_volume.set_ylabel('Volume', color=CHART_STYLE["text"], fontsize=9)
        
        # Tight layout
        plt.tight_layout()
        plt.subplots_adjust(hspace=0.05)
        
        # ═══════════════════════════════════════════════════════════════════════
        # EXPORT TO BYTES
        # ═══════════════════════════════════════════════════════════════════════
        
        buf = io.BytesIO()
        fig.savefig(
            buf,
            format='png',
            dpi=150,
            facecolor=CHART_STYLE["background"],
            edgecolor='none',
            bbox_inches='tight',
            pad_inches=0.1,
        )
        plt.close(fig)
        
        buf.seek(0)
        return buf.getvalue()
    
    def _format_volume(self, x, pos):
        """Format volume numbers (1K, 1M, etc.)"""
        if x >= 1_000_000:
            return f'{x/1_000_000:.1f}M'
        elif x >= 1_000:
            return f'{x/1_000:.1f}K'
        else:
            return f'{x:.0f}'


# ═══════════════════════════════════════════════════════════════════════════════
# CHART KEYBOARD HELPER
# ═══════════════════════════════════════════════════════════════════════════════

def get_chart_keyboard(chain: str, address: str, current_tf: str = "15m"):
    """
    Generate inline keyboard for chart timeframe selection.
    """
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    
    # Timeframe buttons
    timeframes = ["1m", "15m", "1h", "1d"]
    
    tf_buttons = []
    for tf in timeframes:
        # Highlight current timeframe
        label = f"• {tf.upper()} •" if tf == current_tf else tf.upper()
        callback = f"chart:{chain}:{address}:{tf}"
        tf_buttons.append(InlineKeyboardButton(label, callback_data=callback))
    
    # Back button (uses "back:chain:address" format to match existing handler)
    back_btn = InlineKeyboardButton("← Back to Scan", callback_data=f"back:{chain}:{address}")
    
    keyboard = [
        tf_buttons,
        [back_btn],
    ]
    
    return InlineKeyboardMarkup(keyboard)
