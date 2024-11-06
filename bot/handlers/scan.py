"""
Scan command and address detection handlers.

Includes animated progress indicator during scans.
"""

import asyncio
import io
import logging
import os
import re
from pathlib import Path
from typing import Optional

from telegram import Update, Message, InputFile, InputMediaPhoto, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from telegram.error import TelegramError

from app.services.scan import ScanService
from app.services.user import UserService
from app.services.card_generator import generate_scan_card
from app.services.chart_generator import ChartGeneratorService
from app.services.micro_chart import build_1s_ohlc_from_txs
from app.core.exceptions import TokenNotFoundError, ProviderError, RateLimitError
from bot.keyboards.scan import get_scan_keyboard, extract_concerns, get_token_card_keyboard
from bot.formatters.scan import (
    format_scan_result,
    format_scan_photo_caption,
    format_loading_photo_caption,
    format_age,
)
from bot.formatters.scan_helpers import format_number
from bot.formatters.scan_layout import bonding_bar
from bot.formatters.message_formatter import TELEGRAM_CAPTION_LIMIT, truncate_caption_safe
from bot.handlers.callbacks import cache_initial_scan

from app.models.responses import ScanResponse


# Banner image for scan results (fallback if card generation fails)
BANNER_IMAGE_PATH = Path(__file__).parent.parent.parent / "docs" / "examples" / "Gemini_Generated_Image_u441eku441eku441.png"


logger = logging.getLogger(__name__)

# Solana address pattern (base58, 32-44 chars)
SOLANA_ADDRESS_PATTERN = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")

# EVM address pattern (0x + 40 hex chars)
EVM_ADDRESS_PATTERN = re.compile(r"^0x[a-fA-F0-9]{40}$")


# ═══════════════════════════════════════════════════════════════════════════════
# STREAMLINED PROGRESS INDICATOR WITH QUICK PREVIEW
# ═══════════════════════════════════════════════════════════════════════════════


# Compact step indicators (shown inline)
SCAN_STEPS = ["Chart", "Security", "Holders", "Dev", "Snipers", "Score"]

# Cinematic loading: delay between edit_message_media calls (Telegram ~1/s limit)
CINEMATIC_EDIT_DELAY = 0.8


def _format_quick_number(value: float | None, prefix: str = "$") -> str:
    """Format number with K/M suffix."""
    if value is None:
        return "..."
    if value >= 1_000_000:
        return f"{prefix}{value / 1_000_000:.1f}M"
    elif value >= 1_000:
        return f"{prefix}{value / 1_000:.1f}K"
    else:
        return f"{prefix}{value:.0f}"


def _get_loading_keyboard(chain: str, address: str, chat_type: str = "private") -> InlineKeyboardMarkup:
    """Loading screen has no buttons — just the loading view."""
    return InlineKeyboardMarkup([])


def _build_progress_message(
    chain: str,
    address: str,
    step_index: int,
    animate_frame: int = 0,
    quick_data: Optional[dict] = None,
    live_price: Optional[dict] = None,
) -> str:
    """
    Build streamlined progress message with inline steps and LIVE price updates.
    
    Args:
        chain: Blockchain name
        address: Token address
        step_index: Current step (0-5)
        animate_frame: Animation frame for spinner
        quick_data: Optional dict with early market data
        live_price: Optional dict with real-time price updates (price, prev_price, mc)
    """
    # Spinner frames
    spinners = ["◐", "◓", "◑", "◒"]
    spinner = spinners[animate_frame % len(spinners)]
    
    lines = []
    lines.append(f"🔥 <b>Kero Scanner</b> | {chain.upper()}")
    
    # Full contract address (copyable)
    lines.append(f"<code>{address}</code>")
    
    # Quick preview data (shown as soon as market data is available)
    if quick_data:
        name = quick_data.get("name", "Loading...")
        symbol = quick_data.get("symbol", "...")
        mc = quick_data.get("market_cap")
        price_change = quick_data.get("price_change_24h")
        volume = quick_data.get("volume_24h")
        
        lines.append("")
        lines.append(f"📌 <b>{name}</b> (${symbol})")
        
        # ═══════════════════════════════════════════════════════════════════
        # LIVE PRICE DISPLAY WITH REAL-TIME ARROWS
        # ═══════════════════════════════════════════════════════════════════
        current_price = None
        if live_price:
            current_price = live_price.get("price")
        if not current_price and quick_data:
            current_price = quick_data.get("price")
        
        if current_price and current_price > 0:
            prev_price = live_price.get("prev_price") if live_price else None
            live_mc = (live_price.get("mc") if live_price else None) or mc
            
            # Format price with proper decimals for small prices
            if current_price < 0.0001:
                price_str = f"${current_price:.8f}"
            elif current_price < 1:
                price_str = f"${current_price:.6f}"
            else:
                price_str = f"${current_price:.4f}"
            
            # Real-time price movement arrow (only if we have a previous price to compare)
            live_change = ""
            if prev_price and prev_price > 0 and prev_price != current_price:
                pct_change = ((current_price - prev_price) / prev_price) * 100
                if pct_change > 0.05:
                    arrow = "↗️"
                    color = "+"
                elif pct_change < -0.05:
                    arrow = "↘️"
                    color = ""
                else:
                    arrow = "→"
                    color = ""
                live_change = f" {arrow}<code>{color}{pct_change:.2f}%</code>"
            
            # Market cap with live update
            mc_str = _format_quick_number(live_mc)
            mc_arrow = ""
            if live_price and live_price.get("mc_prev"):
                mc_prev = live_price.get("mc_prev")
                if live_mc and mc_prev and live_mc != mc_prev:
                    if live_mc > mc_prev * 1.001:
                        mc_arrow = " ↗️"
                    elif live_mc < mc_prev * 0.999:
                        mc_arrow = " ↘️"
            
            # Always show price line
            lines.append(f"💵 <code>{price_str}</code>{live_change}")
            if price_change is not None:
                lines.append(f"💰 MC: <b>{mc_str}</b>{mc_arrow} | 24h: {price_change:+.1f}%")
            else:
                lines.append(f"💰 MC: <b>{mc_str}</b>{mc_arrow}")
        else:
            # Fallback to static display
            mc_str = _format_quick_number(mc)
            vol_str = _format_quick_number(volume)
            
            change_str = ""
            if price_change is not None:
                emoji = "📈" if price_change >= 0 else "📉"
                change_str = f"{emoji} {price_change:+.1f}%"
            
            lines.append(f"💰 MC: <b>{mc_str}</b> | Vol: {vol_str} {change_str}")
    else:
        lines.append("")
        lines.append(f"{spinner} Fetching token data...")
    
    lines.append("")
    
    # Inline step indicators (all on one line)
    step_parts = []
    for i, step in enumerate(SCAN_STEPS):
        if i < step_index:
            step_parts.append(f"✓{step}")
        elif i == step_index:
            step_parts.append(f"<b>{spinner}{step}</b>")
        else:
            step_parts.append(f"○{step}")
    
    lines.append(" → ".join(step_parts))
    
    # Progress bar
    total_steps = len(SCAN_STEPS)
    progress = step_index / total_steps
    filled = int(progress * 15)
    bar = "█" * filled + "░" * (15 - filled)
    pct = int(progress * 100)
    
    lines.append(f"<code>[{bar}] {pct}%</code>")
    
    return "\n".join(lines)


class ScanAnimator:
    """
    Streamlined animated progress indicator with LIVE PRICE POLLING.
    
    Features:
    - Inline step indicators (not vertical list)
    - Progress bar below
    - Quick preview of market data before full scan completes
    - LIVE price updates with real-time arrows showing movement
    - Quick link buttons (Bubble, DEX, Birdeye, Pump, GMGN)
    """
    
    def __init__(
        self, 
        message: Message,
        chain: str, 
        address: str,
        chat_type: str = "private",
        birdeye_provider = None,  # Optional: for live price polling
    ):
        self.message = message
        self.chain = chain
        self.address = address
        self.chat_type = chat_type
        self.current_step = 0
        self.animate_frame = 0
        self.quick_data: Optional[dict] = None
        self._task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()
        self._last_text = ""
        self._keyboard = _get_loading_keyboard(chain, address, chat_type)
        
        # Live price polling
        self._birdeye = birdeye_provider
        self._live_price: Optional[dict] = None
        self._last_price_poll = 0
        self._price_poll_interval = 1.2  # Poll every 1.2 seconds
        self._poll_count = 0
    
    async def start(self):
        """Start the animation loop in background."""
        self._task = asyncio.create_task(self._animation_loop())
    
    async def stop(self):
        """Stop the animation loop."""
        self._stop_event.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=1.0)
            except asyncio.TimeoutError:
                self._task.cancel()
    
    def advance_step(self):
        """Move to the next scan step."""
        if self.current_step < len(SCAN_STEPS) - 1:
            self.current_step += 1
    
    def set_quick_data(self, data: dict):
        """
        Set quick preview data (called as soon as market data is available).
        
        Args:
            data: Dict with name, symbol, market_cap, price_change_24h, volume_24h
        """
        self.quick_data = data
        
        # Initialize live price from quick data
        if data:
            price = data.get("price")
            mc = data.get("market_cap")
            
            self._live_price = {
                "price": price,
                "prev_price": None,
                "mc": mc,
                "mc_prev": None,
            }
            
            logger.debug(f"[LivePrice] Initialized: ${price}, MC: {mc}")
    
    async def _poll_live_price(self):
        """Fetch current price from Birdeye (non-blocking background task)."""
        if not self._birdeye:
            return
        
        try:
            import time
            current_time = time.time()
            
            # Only poll if enough time has passed (1 second minimum between polls)
            if current_time - self._last_price_poll < 1.0:
                return
            
            self._last_price_poll = current_time
            self._poll_count += 1
            
            # Get market data with short timeout
            market = await asyncio.wait_for(
                self._birdeye.get_token_market(self.chain, self.address),
                timeout=1.5  # Short timeout to not block too long
            )
            
            if market and market.price_usd:
                new_price = float(market.price_usd)
                new_mc = float(market.market_cap) if market.market_cap else None
                
                # Store previous values for comparison
                prev_price = self._live_price.get("price") if self._live_price else None
                prev_mc = self._live_price.get("mc") if self._live_price else None
                
                # Update live price dict
                self._live_price = {
                    "price": new_price,
                    "prev_price": prev_price,
                    "mc": new_mc,
                    "mc_prev": prev_mc,
                }
                
                # Log price change
                direction = ""
                if prev_price and new_price != prev_price:
                    direction = " ↗️" if new_price > prev_price else " ↘️"
                logger.info(f"[LivePrice] #{self._poll_count}: ${new_price:.8f}{direction}")
                
        except asyncio.TimeoutError:
            logger.debug("[LivePrice] Timeout")
        except Exception as e:
            logger.debug(f"[LivePrice] Error: {e}")
    
    async def _animation_loop(self):
        """Background animation loop with NON-BLOCKING price polling."""
        update_interval = 0.35  # Fast animation updates
        price_poll_task = None
        
        while not self._stop_event.is_set():
            try:
                # Start price poll as background task (non-blocking)
                if self._birdeye and price_poll_task is None:
                    price_poll_task = asyncio.create_task(self._poll_live_price())
                
                # Check if price poll completed
                if price_poll_task and price_poll_task.done():
                    try:
                        price_poll_task.result()  # Get any exceptions
                    except Exception:
                        pass
                    price_poll_task = None  # Allow next poll
                
                # Build new message with quick preview data AND live price
                new_text = _build_progress_message(
                    self.chain, 
                    self.address,
                    self.current_step,
                    self.animate_frame,
                    self.quick_data,
                    self._live_price,  # Pass live price data
                )
                
                # Only update if text changed (avoid rate limits)
                if new_text != self._last_text:
                    await self.message.edit_text(
                        new_text,
                        parse_mode="HTML",
                        disable_web_page_preview=True,
                        reply_markup=self._keyboard,
                    )
                    self._last_text = new_text
                
                self.animate_frame += 1
                
                # Advance step every 3 frames (~1 second)
                if self.animate_frame % 3 == 0:
                    self.advance_step()
                
            except TelegramError as e:
                # Ignore message edit errors (message may have been deleted)
                if "message is not modified" not in str(e).lower():
                    logger.debug(f"Animation update failed: {e}")
            except Exception as e:
                logger.debug(f"Animation error: {e}")
            
            # Wait before next update (short interval for smooth animation)
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(), 
                    timeout=update_interval
                )
                break  # Event was set, exit loop
            except asyncio.TimeoutError:
                continue  # Keep animating
        
        # Cancel any pending price poll
        if price_poll_task and not price_poll_task.done():
            price_poll_task.cancel()


def _loading_caption(
    chain: str,
    address: str,
    step: str,
    *,
    name: str | None = None,
    symbol: str | None = None,
    age_str: str | None = None,
    mc_str: str | None = None,
    price_1h_str: str | None = None,
    vol_str: str | None = None,
    bond_str: str | None = None,
    buy_24h: str | None = None,
    sell_24h: str | None = None,
    pct_buys: str | None = None,
    spinner_index: int = 0,
) -> str:
    """Caption for loading — fills in market data as we get it from scan_fast."""
    return format_loading_photo_caption(
        chain, address, step,
        name=name, symbol=symbol, age_str=age_str,
        mc_str=mc_str, price_1h_str=price_1h_str, vol_str=vol_str, bond_str=bond_str,
        buy_24h=buy_24h, sell_24h=sell_24h, pct_buys=pct_buys,
        spinner_index=spinner_index,
    )


async def _run_cinematic_frame_sequence(
    scanning_msg: Message,
    chain: str,
    address: str,
    provider,
    chart_service: ChartGeneratorService,
    initial_keyboard: InlineKeyboardMarkup,
    scan_done: asyncio.Event,
    loading_state: dict | None = None,
    cinematic_updating: asyncio.Event | None = None,
) -> None:
    """
    Update the loading photo with charts that match the final scan card timeframe.
    Token age is determined first: if age < 300s use 1s candles (50/100/200 txs);
    if age >= 300s use 1m OHLC so loading chart looks the same as the final card.
    Writes name/symbol/age_str into loading_state so the spinner caption never overwrites with blanks.
    Respects CINEMATIC_EDIT_DELAY and exits when scan_done is set.
    """
    import time as time_module
    if not hasattr(provider, "get_token_creation"):
        logger.debug("[Cinematic] Provider missing get_token_creation, skipping")
        return
    try:
        await asyncio.sleep(CINEMATIC_EDIT_DELAY)
        if scan_done.is_set():
            logger.debug("[Cinematic] Scan done too early, skipping")
            return
        logger.debug("[Cinematic] Starting chart animation sequence")
        creation_task = asyncio.create_task(provider.get_token_creation(chain, address))
        overview_task = asyncio.create_task(provider.get_token_overview(chain, address))
        creation = await creation_task
        overview = await overview_task
        if scan_done.is_set():
            logger.debug("[Cinematic] Scan done after fetching creation/overview, skipping")
            return
        if not creation or not creation.block_time or not overview:
            logger.debug(f"[Cinematic] Missing data: creation={bool(creation)}, overview={bool(overview)}, skipping")
            return
        logger.debug(f"[Cinematic] Got creation data, proceeding with chart updates")
    except (asyncio.CancelledError, Exception) as e:
        logger.warning(f"[Cinematic] Frames skipped: {e}", exc_info=True)
        return
    creation_ts = int(creation.block_time.timestamp())
    token_age_seconds = int(time_module.time()) - creation_ts
    name = (overview.name or "") if overview else ""
    symbol = (overview.symbol or "") if overview else ""
    age_str = format_age(token_age_seconds) if token_age_seconds is not None else None
    # Share with spinner loop so caption never "reloads" to blank — fill in as we get it
    if loading_state is not None:
        loading_state["name"] = name or None
        loading_state["symbol"] = symbol or None
        loading_state["age_str"] = age_str
    loop = asyncio.get_event_loop()

    if token_age_seconds >= 300:
        # Same as final card: 1m chart. Fetch + render 3 times so the chart animates.
        logger.debug(f"[Cinematic] Token age {token_age_seconds}s >= 300s, using 1m chart animation")
        frame_shown = False
        spinner_index = 0
        for step_label in ("Chart", "Security check", "Finalizing"):
            logger.debug(f"[Cinematic] Showing frame: {step_label}")
            if frame_shown and scan_done.is_set():
                return
            try:
                await asyncio.wait_for(scan_done.wait(), timeout=CINEMATIC_EDIT_DELAY)
                if frame_shown:
                    return
            except asyncio.TimeoutError:
                pass
            if frame_shown and scan_done.is_set():
                return
            try:
                ohlcv_1m = await asyncio.wait_for(
                    provider.get_ohlcv(chain=chain, address=address, timeframe="1m", limit=60),
                    timeout=4.0,
                )
            except (asyncio.TimeoutError, Exception) as e:
                logger.debug(f"Cinematic 1m fetch failed: {e}")
                continue
            if not ohlcv_1m or (frame_shown and scan_done.is_set()):
                continue
            try:
                frame_bytes = await loop.run_in_executor(
                    None,
                    lambda o=ohlcv_1m: chart_service.generate_chart_from_ohlcv(
                        o,
                        token_name=name,
                        token_symbol=symbol,
                        timeframe_label="1 Minute",
                    ),
                )
            except Exception as e:
                logger.debug(f"Frame 1m chart render failed: {e}")
                continue
            if not frame_bytes or (frame_shown and scan_done.is_set()):
                continue
            age_str = format_age(token_age_seconds) if token_age_seconds is not None else None
            try:
                # Signal that we're updating (pause spinner)
                if cinematic_updating:
                    cinematic_updating.clear()
                
                await scanning_msg.edit_media(
                    media=InputMediaPhoto(
                        media=io.BytesIO(frame_bytes),
                        caption=_loading_caption(
                            chain, address, step_label,
                            name=name or None, symbol=symbol or None, age_str=age_str,
                            spinner_index=spinner_index,
                        ),
                        parse_mode="HTML",
                    ),
                    reply_markup=initial_keyboard,
                )
                frame_shown = True
                spinner_index += 1
                logger.debug(f"[Cinematic] Successfully updated chart frame: {step_label}")
                
                # Small delay to ensure edit completes before allowing spinner to resume
                await asyncio.sleep(0.2)
                
                # Signal update complete (resume spinner)
                if cinematic_updating:
                    cinematic_updating.set()
            except TelegramError as e:
                logger.warning(f"[Cinematic] edit_media failed: {e}")
                # Still signal update complete even on error
                if cinematic_updating:
                    cinematic_updating.set()
        return
    # Ultra-fresh: 1s chart from txs (same as final card). F1: 50 txs, F2: 100, F3: 200.
    logger.debug(f"[Cinematic] Token age {token_age_seconds}s < 300s, using 1s chart from transactions")
    if not hasattr(provider, "get_token_txs_recent"):
        logger.debug("[Cinematic] Provider missing get_token_txs_recent, skipping")
        return
    try:
        txs = await asyncio.wait_for(
            provider.get_token_txs_recent(chain=chain, address=address, limit=200),
            timeout=3.0,
        )
    except (asyncio.TimeoutError, Exception) as e:
        logger.debug(f"Cinematic txs fetch failed: {e}")
        return
    if not txs or scan_done.is_set():
        return
    frame_shown = False
    spinner_index = 0
    step_slices = [(50, "Chart"), (100, "Security check"), (200, "Finalizing")]
    for slice_end, step_label in step_slices:
        logger.debug(f"[Cinematic] Showing 1s chart frame: {step_label} ({slice_end} txs)")
        if frame_shown and scan_done.is_set():
            return
        try:
            await asyncio.wait_for(scan_done.wait(), timeout=CINEMATIC_EDIT_DELAY)
            if frame_shown:
                return
        except asyncio.TimeoutError:
            pass
        if frame_shown and scan_done.is_set():
            return
        use_txs = txs[:slice_end]
        if not use_txs:
            continue
        ohlcv = build_1s_ohlc_from_txs(use_txs, address, creation_ts, max_txs=slice_end)
        if not ohlcv:
            continue
        if frame_shown and scan_done.is_set():
            return
        try:
            frame_bytes = await loop.run_in_executor(
                None,
                lambda o=ohlcv: chart_service.generate_chart_from_ohlcv(
                    o, token_name=name, token_symbol=symbol, timeframe_label="1 Second",
                ),
            )
        except Exception as e:
            logger.debug(f"Frame chart render failed: {e}")
            continue
        if not frame_bytes or (frame_shown and scan_done.is_set()):
            continue
        age_str = format_age(token_age_seconds) if token_age_seconds is not None else None
        try:
            # Signal that we're updating (pause spinner)
            if cinematic_updating:
                cinematic_updating.clear()
            
            await scanning_msg.edit_media(
                media=InputMediaPhoto(
                    media=io.BytesIO(frame_bytes),
                    caption=_loading_caption(
                        chain, address, step_label,
                        name=name or None, symbol=symbol or None, age_str=age_str,
                        spinner_index=spinner_index,
                    ),
                    parse_mode="HTML",
                ),
                reply_markup=initial_keyboard,
            )
            frame_shown = True
            spinner_index += 1
            logger.debug(f"[Cinematic] Successfully updated 1s chart frame: {step_label}")
            
            # Small delay to ensure edit completes before allowing spinner to resume
            await asyncio.sleep(0.2)
            
            # Signal update complete (resume spinner)
            if cinematic_updating:
                cinematic_updating.set()
        except TelegramError as e:
            logger.warning(f"[Cinematic] edit_media failed: {e}")
            # Still signal update complete even on error
            if cinematic_updating:
                cinematic_updating.set()


# ═══════════════════════════════════════════════════════════════════════════════
# ADDRESS DETECTION
# ═══════════════════════════════════════════════════════════════════════════════


def detect_chain(address: str) -> str | None:
    """
    Detect blockchain from address format.
    
    Args:
        address: Token address
        
    Returns:
        Chain identifier or None
    """
    address = address.strip()
    
    if SOLANA_ADDRESS_PATTERN.match(address):
        return "solana"
    elif EVM_ADDRESS_PATTERN.match(address):
        # Default to Ethereum for EVM addresses
        # Could be enhanced with chain detection later
        return "ethereum"
    
    return None


def _normalize_pasted_text(text: str) -> str:
    """Strip invisible/zero-width chars and normalize whitespace for pasted content."""
    if not text:
        return ""
    # Remove zero-width and other invisible chars that can appear when pasting
    text = re.sub(r"[\u200b-\u200d\ufeff\u00ad]", "", text)
    return text.strip()


def extract_address(text: str) -> str | None:
    """
    Extract token contract address from message text.
    Works for: plain address, URLs (pump.fun, dexscreener, solscan, etc.), or text containing an address.
    No /scan needed — pasting an address (or link) triggers a scan.
    """
    if not text:
        return None
    
    text = _normalize_pasted_text(text)
    if not text:
        return None
    
    # Strip URL scheme first
    text = re.sub(r"^https?://", "", text, flags=re.IGNORECASE)
    
    # Common URL path prefixes that end with the address (path is the address)
    url_prefixes = [
        "solscan.io/token/", "solscan.io/account/",
        "birdeye.so/token/", "birdeye.so/",
        "dexscreener.com/solana/", "dexscreener.com/",
        "jup.ag/swap/", "raydium.io/swap/",
        "pump.fun/", "pumpfun.io/", "www.pump.fun/",
        "gmgn.ai/sol/token/", "geckoterminal.com/solana/pools/",
    ]
    text_lower = text.lower()
    for prefix in url_prefixes:
        if prefix in text_lower:
            idx = text_lower.index(prefix) + len(prefix)
            text = text[idx:]
            break
    
    # Take last path segment if there are slashes (address is usually at the end of path)
    if "/" in text:
        text = text.split("/")[-1]
    if "?" in text:
        text = text.split("?")[0]
    
    text = text.strip()
    if detect_chain(text):
        return text
    
    # Find first Solana (32–44 base58) or EVM (0x + 40 hex) address in the string
    solana_match = re.search(r"\b([1-9A-HJ-NP-Za-km-z]{32,44})\b", text)
    if solana_match:
        candidate = solana_match.group(1)
        if detect_chain(candidate):
            return candidate
    evm_match = re.search(r"\b(0x[a-fA-F0-9]{40})\b", text)
    if evm_match:
        return evm_match.group(1)
    
    # Fallback: split by whitespace/commas and check each token
    words = re.split(r"[\s,\n\r\t]+", text)
    for word in words:
        word = word.strip().rstrip(".,;:!?")
        if detect_chain(word):
            return word
    
    return None


# ═══════════════════════════════════════════════════════════════════════════════
# COMMAND HANDLERS
# ═══════════════════════════════════════════════════════════════════════════════


async def scan_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle /scan <address> command.
    """
    if not update.message or not update.effective_user:
        return
    
    # Get address from command args
    if not context.args:
        await update.message.reply_text(
            "Usage: /scan <token_address>\n\n"
            "Or just paste a token address directly."
        )
        return
    
    address = context.args[0].strip()
    await _perform_scan(update, context, address)


async def card_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Show a quick token card: image, name, symbol, price, liquidity, 24h change.
    Usage: /card <address> or /card (then reply to a message containing an address).
    Uses Birdeye only (no full scan). Works for Solana and EVM tokens.
    """
    if not update.message or not update.effective_user:
        return

    address = None
    if context.args and len(context.args) > 0:
        address = context.args[0].strip()
    if not address and update.message.reply_to_message and getattr(update.message.reply_to_message, "text", None):
        address = extract_address(update.message.reply_to_message.text)
    if not address and update.message.text:
        address = extract_address(update.message.text)

    if not address:
        await update.message.reply_text(
            "📇 <b>Token Card</b>\n\n"
            "Send a token address to see a quick card (image, name, price, liquidity).\n\n"
            "• <code>/card &lt;address&gt;</code>\n"
            "• Or reply with <code>/card</code> to a message containing an address.",
            parse_mode="HTML",
        )
        return

    chain = detect_chain(address)
    if not chain:
        await update.message.reply_text("Invalid address. Use a Solana (32–44 base58) or EVM (0x + 40 hex) address.")
        return

    scan_service = context.bot_data.get("scan_service")
    if not scan_service or not getattr(scan_service, "provider", None):
        await update.message.reply_text("Token card is not available (no provider configured).")
        return

    provider = scan_service.provider
    status_msg = await update.message.reply_text(
        f"📇 Loading card for <code>{address[:8]}…{address[-4:]}</code>…",
        parse_mode="HTML",
    )
    try:
        if hasattr(provider, "get_token_overview_and_market"):
            overview, market = await provider.get_token_overview_and_market(chain, address)
        else:
            overview = await provider.get_token_overview(chain, address)
            market = await provider.get_token_market(chain, address) if hasattr(provider, "get_token_market") else None
    except (TokenNotFoundError, ProviderError) as e:
        await status_msg.edit_text(f"❌ Token not found or error: {str(e)[:200]}")
        return
    except Exception as e:
        logger.exception("Token card fetch failed")
        await status_msg.edit_text(f"❌ Failed to load token: {str(e)[:200]}")
        return

    if not overview:
        await status_msg.edit_text("❌ No token data returned.")
        return

    name = overview.name or "Unknown"
    symbol = overview.symbol or "???"
    logo_uri = getattr(overview, "logo_uri", None) or getattr(overview, "logoURI", None)
    price_str = "..."
    liq_str = "..."
    change_24h_str = ""
    if market:
        if market.price_usd is not None:
            try:
                p = float(market.price_usd)
                price_str = f"${p:.8f}" if p < 0.0001 else (f"${p:.6f}" if p < 1 else f"${p:.2f}")
            except (TypeError, ValueError):
                price_str = str(market.price_usd)
        if getattr(market, "liquidity_usd", None) is not None:
            try:
                liq = float(market.liquidity_usd)
                if liq >= 1_000_000:
                    liq_str = f"${liq / 1_000_000:.1f}M"
                elif liq >= 1_000:
                    liq_str = f"${liq / 1_000:.1f}K"
                else:
                    liq_str = f"${liq:.0f}"
            except (TypeError, ValueError):
                liq_str = str(market.liquidity_usd)
        if getattr(market, "price_change_24h", None) is not None:
            try:
                ch = float(market.price_change_24h)
                sign = "+" if ch >= 0 else ""
                change_24h_str = f" • 24h {sign}{ch:.1f}%"
            except (TypeError, ValueError):
                pass

    caption = (
        f"📇 <b>{name}</b> (${symbol})\n"
        f"<code>{address}</code>\n\n"
        f"Price: {price_str} • Liq: {liq_str}{change_24h_str}"
    )
    keyboard = get_token_card_keyboard(chain, address)
    try:
        await status_msg.delete()
    except TelegramError:
        pass
    if logo_uri and isinstance(logo_uri, str) and logo_uri.startswith("http"):
        try:
            await update.message.reply_photo(
                photo=logo_uri,
                caption=caption,
                parse_mode="HTML",
                reply_markup=keyboard,
            )
        except TelegramError:
            await update.message.reply_text(caption, parse_mode="HTML", reply_markup=keyboard)
    else:
        await update.message.reply_text(caption, parse_mode="HTML", reply_markup=keyboard)


async def address_message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle text messages that contain a pasted contract or wallet address.
    No /scan needed: pasting an address (or a link like pump.fun/...) triggers a scan.
    Skip only when user is in the middle of a custom amount input (quick buy).
    Routes: token address -> token scan; wallet address -> wallet forensics.
    Works in private chats and groups (no group setting check — pasted addresses always scanned).
    """
    if context.user_data.get("pending_quick_buy") or context.user_data.get("pending_custom_amount"):
        return
    
    if not update.message or not update.message.text or not update.effective_user:
        return
    
    if update.message.text.startswith("/"):
        return
    
    address = extract_address(update.message.text)
    if not address:
        return
    
    logger.info(f"Pasted address detected, scanning: {address[:8]}...{address[-4:]}")
    
    # Show initial loading message while detecting type
    loading_msg = await update.message.reply_text(
        f"🔍 Detecting address type...\n"
        f"<code>{address[:8]}...{address[-4:]}</code>",
        parse_mode="HTML",
    )
    
    try:
        # Detect if address is a token or wallet
        address_type = await _detect_address_type(address, context)
        
        if address_type == "wallet":
            # Update loading message for wallet
            await loading_msg.edit_text(
                f"👤 <b>Wallet Research</b>\n"
                f"<code>{address[:8]}...{address[-4:]}</code>\n\n"
                f"⏳ Analyzing wallet...\n"
                f"├ Fetching transactions\n"
                f"├ Calculating PnL\n"
                f"└ Tracing funding sources",
                parse_mode="HTML",
            )
            
            # Route to wallet forensics
            wallet_service = context.bot_data.get("wallet_service")
            if wallet_service:
                try:
                    from bot.handlers.wallet import wallet_handler
                    original_args = getattr(context, 'args', None)
                    context.args = [address]
                    await wallet_handler(update, context, loading_msg=loading_msg)
                    if original_args:
                        context.args = original_args
                    return
                except Exception as e:
                    logger.error(f"Wallet analysis failed: {e}", exc_info=True)
                    await loading_msg.edit_text(
                        f"❌ Failed to analyze wallet.\n\n"
                        f"Error: {str(e)[:200]}",
                    )
                    return
            else:
                await loading_msg.edit_text(
                    "❌ Wallet forensics requires Helius API key.\n\n"
                    "Please configure HELIUS_API_KEY in your environment."
                )
                return
        
        # Token scan - update loading message
        await loading_msg.edit_text(
            f"🔥 <b>Kero Scanner</b> | SOLANA\n"
            f"<code>{address}</code>\n\n"
            f"◐ Initializing scan...",
            parse_mode="HTML",
        )
        
        # Delete loading and proceed with token scan
        try:
            await loading_msg.delete()
        except:
            pass
        
        # Default to token scan
        await _perform_scan(update, context, address)
        
    except Exception as e:
        logger.error(f"Address detection failed: {e}", exc_info=True)
        await loading_msg.edit_text(
            f"❌ Failed to detect address type.\n\n"
            f"Error: {str(e)[:200]}",
        )


async def _detect_address_type(address: str, context: ContextTypes.DEFAULT_TYPE) -> str:
    """
    Detect if an address is a token mint or a wallet.
    
    Strategy (most reliable first):
    1. Check account owner via Helius (most accurate)
    2. If that fails, try fetching token metadata (Birdeye)
    3. Default to token if uncertain (backward compatible)
    
    Returns:
        "token" or "wallet"
    """
    # Only check Solana addresses (EVM addresses are always tokens for now)
    if not SOLANA_ADDRESS_PATTERN.match(address):
        return "token"  # Default to token for EVM
    
    # Strategy 1: Check account owner via Helius (MOST RELIABLE)
    # This is the definitive way to distinguish tokens from wallets
    helius = context.bot_data.get("helius")
    if helius:
        try:
            account_info = await helius.get_account_info(address)
            if account_info:
                owner = account_info.get("owner")
                
                # Token Program IDs
                TOKEN_PROGRAM_ID = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
                TOKEN_2022_PROGRAM_ID = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
                SYSTEM_PROGRAM_ID = "11111111111111111111111111111111"
                
                if owner == TOKEN_PROGRAM_ID or owner == TOKEN_2022_PROGRAM_ID:
                    logger.debug(f"Address {address[:8]}... detected as TOKEN (owned by Token Program)")
                    return "token"
                elif owner == SYSTEM_PROGRAM_ID:
                    # System Program = wallet account
                    logger.debug(f"Address {address[:8]}... detected as WALLET (owned by System Program)")
                    return "wallet"
                else:
                    # Other program = could be either, but likely wallet if not token program
                    logger.debug(f"Address {address[:8]}... detected as WALLET (owner: {owner})")
                    return "wallet"
        except Exception as e:
            logger.debug(f"Account info check failed: {e}, trying fallback")
    
    # Strategy 2: Fallback - Try fetching token metadata (less reliable)
    scan_service = context.bot_data.get("scan_service")
    if scan_service and scan_service.provider:
        try:
            # Try fetching token overview - if it succeeds, it's likely a token
            overview = await scan_service.provider.get_token_overview("solana", address)
            if overview and overview.name:
                logger.debug(f"Address {address[:8]}... detected as TOKEN (has metadata)")
                return "token"
        except Exception:
            # Token fetch failed - might be a wallet
            logger.debug(f"Address {address[:8]}... token fetch failed, assuming wallet")
            return "wallet"
    
    # Default: assume token (backward compatible)
    logger.debug(f"Address {address[:8]}... defaulting to TOKEN (uncertain)")
    return "token"


# Track active scans to prevent duplicates
_active_scans: set[str] = set()


async def _background_full_scan(
    bot,
    scan_service: ScanService,
    chain: str,
    address: str,
    user_id: int | None,
    chat_id: int | None,
    scanning_msg: Message,
    provider,
    update: Update,
) -> None:
    """
    Run full scan in background and update the scan message with complete data.
    Called after the fast card is shown; updates cache and edits the same message.
    """
    try:
        full_result = await scan_service.scan(
            chain, address, user_id=user_id, chat_id=chat_id, quick=False
        )
        cache_initial_scan(chain, address, full_result)

        chart_service = ChartGeneratorService(provider)
        chart_image_bytes = None
        ohlcv_data = None
        try:
            chart_image_bytes, _ = await asyncio.wait_for(
                chart_service.generate_chart(
                    chain=chain,
                    address=address,
                    timeframe="1m",
                    token_name=full_result.overview.name or "",
                    token_symbol=full_result.overview.symbol or "",
                    with_fallback=True,
                ),
                timeout=8.0,
            )
        except (asyncio.TimeoutError, Exception) as e:
            logger.debug("Background full-scan chart: %s", e)
        if not chart_image_bytes:
            try:
                ohlcv_data = await asyncio.wait_for(
                    provider.get_ohlcv(chain, address, timeframe="1m", limit=60),
                    timeout=3.0,
                )
            except Exception:
                pass

        try:
            caption = format_scan_photo_caption(full_result)
        except Exception as e:
            logger.warning("Background caption format: %s", e)
            caption = f"🔥 <b>${full_result.overview.symbol}</b>\n<code>{full_result.address}</code>\n\n👇 Tap buttons for details"
        if len(caption) > TELEGRAM_CAPTION_LIMIT:
            caption = truncate_caption_safe(caption, max_total=TELEGRAM_CAPTION_LIMIT, reserve=len("\n<i>…</i>") + 38)

        chat_type = "private"
        if update.effective_chat and update.effective_chat.type in ("group", "supergroup"):
            chat_type = "group"
        social_links = None
        if full_result.social:
            social_links = {
                "website": full_result.social.website,
                "telegram": full_result.social.telegram,
                "twitter": full_result.social.twitter,
                "discord": full_result.social.discord,
            }
        concerns = extract_concerns(full_result)
        trading_enabled = getattr(context.bot_data.get("settings"), "trading_enabled", False) if context.bot_data.get("settings") else False
        keyboard = get_scan_keyboard(
            chain, address, chat_type=chat_type, social=social_links, concerns=concerns, result=full_result, trading_enabled=trading_enabled
        )

        loop = asyncio.get_event_loop()
        card_bytes = await asyncio.wait_for(
            loop.run_in_executor(
                None,
                lambda: generate_scan_card(
                    full_result,
                    ohlcv_data=ohlcv_data,
                    chart_image_bytes=chart_image_bytes,
                ),
            ),
            timeout=30.0,
        )
        await bot.edit_message_media(
            chat_id=scanning_msg.chat_id,
            message_id=scanning_msg.message_id,
            media=InputMediaPhoto(
                media=io.BytesIO(card_bytes),
                caption=caption,
                parse_mode="HTML",
            ),
            reply_markup=keyboard,
        )
        logger.info("Background full-scan card updated: %s:%s...", chain, address[:16])
    except TelegramError as e:
        if "message is not modified" not in str(e).lower():
            logger.warning("Background full-scan edit failed: %s", e)
    except Exception as e:
        logger.warning("Background full-scan failed: %s", e, exc_info=True)


async def _perform_scan(
    update: Update, 
    context: ContextTypes.DEFAULT_TYPE, 
    address: str
) -> None:
    """
    Perform token scan and send result.
    
    Features:
    - Quick preview of market data before full scan
    - Streamlined progress indicator
    - Photo banner with compact caption
    - Deduplication to prevent double scans
    
    Args:
        update: Telegram update
        context: Bot context
        address: Token address
    """
    if not update.message or not update.effective_user:
        return
    
    # Dedupe: Prevent same user from scanning same address twice simultaneously
    user_id = update.effective_user.id
    scan_key = f"{user_id}:{address.lower()}"
    
    if scan_key in _active_scans:
        logger.info(f"[Scan] Ignoring duplicate scan for {address[:12]}...")
        return  # Silently ignore duplicate
    
    _active_scans.add(scan_key)
    
    try:
        await _do_scan(update, context, address)
    finally:
        # Always remove from active scans
        _active_scans.discard(scan_key)


async def _do_scan(
    update: Update, 
    context: ContextTypes.DEFAULT_TYPE, 
    address: str
) -> None:
    """Actually perform the scan (called by _perform_scan after dedupe check)."""
    scan_service: ScanService = context.bot_data["scan_service"]
    user_service: UserService = context.bot_data["user_service"]
    
    # Detect chain
    chain = detect_chain(address)
    if not chain:
        await update.message.reply_text(
            "Invalid address format. Please provide a valid Solana or EVM address."
        )
        return
    
    # Detect chat type for WebApp buttons
    chat_type = "private"
    if update.effective_chat:
        if update.effective_chat.type in ("group", "supergroup"):
            chat_type = "group"
    
    # Build initial keyboard with quick links
    initial_keyboard = _get_loading_keyboard(chain, address, chat_type)
    provider = scan_service.provider
    chart_service = ChartGeneratorService(provider)

    # Cinematic loading: send photo (placeholder) first, then edit with live chart frames
    placeholder_bytes = chart_service.generate_loading_placeholder(
        chain=chain, address=address, subtitle="Analyzing..."
    )
    loading_cap = _loading_caption(chain, address, "Initializing scan...")
    scanning_msg = await update.message.reply_photo(
        photo=placeholder_bytes,
        caption=loading_cap,
        parse_mode="HTML",
        reply_markup=initial_keyboard,
    )

    chat_id = update.effective_chat.id if update.effective_chat else None
    user_id = update.effective_user.id if update.effective_user else None
    # Shared state: fill in as we get data (scan_fast → market early; cinematic → name/symbol/age)
    loading_state = {
        "name": None, "symbol": None, "age_str": None,
        "mc_str": None, "price_1h_str": None, "vol_str": None, "bond_str": None,
        "buy_24h": None, "sell_24h": None, "pct_buys": None,
    }
    scan_done = asyncio.Event()
    # Flag to coordinate: when cinematic is updating chart, spinner should pause
    cinematic_updating = asyncio.Event()
    cinematic_updating.set()  # Start with it set (no chart updates yet)
    
    frame_sequence_task = asyncio.create_task(
        _run_cinematic_frame_sequence(
            scanning_msg, chain, address, provider, chart_service, initial_keyboard, scan_done,
            loading_state=loading_state,
            cinematic_updating=cinematic_updating,
        )
    )

    async def _spinner_caption_loop():
        """Animate loading caption; use loading_state so market data shows as soon as scan_fast returns.
        Pauses when cinematic sequence is updating chart to avoid conflicts."""
        spinner_index = 0
        while not scan_done.is_set():
            try:
                await asyncio.wait_for(scan_done.wait(), timeout=1.0)
                break
            except asyncio.TimeoutError:
                pass
            
            # Check if cinematic is currently updating (if flag is cleared, wait for it)
            if cinematic_updating and not cinematic_updating.is_set():
                # Cinematic is updating chart, wait for it to finish
                try:
                    await asyncio.wait_for(cinematic_updating.wait(), timeout=2.0)
                except asyncio.TimeoutError:
                    # Timeout waiting, continue anyway
                    pass
            
            spinner_index += 1
            try:
                cap = _loading_caption(
                    chain, address, "Loading…",
                    name=loading_state.get("name"),
                    symbol=loading_state.get("symbol"),
                    age_str=loading_state.get("age_str"),
                    mc_str=loading_state.get("mc_str"),
                    price_1h_str=loading_state.get("price_1h_str"),
                    vol_str=loading_state.get("vol_str"),
                    bond_str=loading_state.get("bond_str"),
                    buy_24h=loading_state.get("buy_24h"),
                    sell_24h=loading_state.get("sell_24h"),
                    pct_buys=loading_state.get("pct_buys"),
                    spinner_index=spinner_index,
                )
                await scanning_msg.edit_caption(caption=cap, parse_mode="HTML")
            except TelegramError:
                pass

    spinner_task = asyncio.create_task(_spinner_caption_loop())

    try:
        # Get market data early (~1–2s) so loading view shows MC, 1h, Vol, Bond while full scan runs
        # Clear cache for fresh fast scan too
        cache = context.bot_data.get("cache")
        if cache:
            cache_key = f"scan:{chain}:{address}"
            try:
                await cache.delete(cache_key)
            except Exception:
                pass
        fast_result = await scan_service.scan_fast(chain, address)
        loading_state["name"] = (fast_result.overview.name or "").strip() or None
        loading_state["symbol"] = (fast_result.overview.symbol or "").strip() or None
        if fast_result.token_age_seconds is not None:
            loading_state["age_str"] = format_age(fast_result.token_age_seconds)
        m = fast_result.market
        if m:
            mc_val = m.market_cap or m.fully_diluted_valuation
            loading_state["mc_str"] = format_number(mc_val) if mc_val else None
            if m.price_change_1h is not None:
                pct = float(m.price_change_1h)
                emoji = "🟢" if pct >= 0 else "🔴"
                sign = "+" if pct >= 0 else ""
                loading_state["price_1h_str"] = f"{emoji} {sign}{pct:.0f}%"
            loading_state["vol_str"] = format_number(m.volume_24h) if m.volume_24h else None
            buy_24h = int(m.buy_24h or 0)
            sell_24h = int(m.sell_24h or 0)
            total_bs = buy_24h + sell_24h
            if total_bs:
                loading_state["buy_24h"] = str(buy_24h)
                loading_state["sell_24h"] = str(sell_24h)
                loading_state["pct_buys"] = f"{int((buy_24h / total_bs) * 100)}%"
        meme = fast_result.meme_info
        if meme and meme.progress_percent is not None:
            bond_pct = float(meme.progress_percent)
            bonded = bond_pct >= 99.9
            loading_state["bond_str"] = ("🔥 " if bonded else "") + f"{int(bond_pct)}%"

        # Full scan: holders, forensics, first buyers, etc. — loading view already shows market data
        # Always fetch fresh data for /scan commands (invalidate cache first)
        cache = context.bot_data.get("cache")
        if cache:
            cache_key = f"scan:{chain}:{address}"
            try:
                await cache.delete(cache_key)
                logger.info(f"[Scan] Cleared cache for fresh scan: {chain}:{address[:12]}...")
            except Exception as e:
                logger.debug(f"[Scan] Cache clear failed (non-critical): {e}")
        
        result = await scan_service.scan(
            chain, address,
            user_id=user_id, chat_id=chat_id,
            quick=False,
            force_fresh=True,  # Always fresh for /scan commands
        )
        scan_done.set()
        spinner_task.cancel()
        try:
            await spinner_task
        except asyncio.CancelledError:
            pass

        # Chart for final card (full result has creation — 1m for now; cinematic already showed progressive chart)
        chart_image_bytes = None
        ohlcv_data = None
        try:
            chart_image_bytes, _ = await asyncio.wait_for(
                chart_service.generate_chart(
                    chain=chain, address=address, timeframe="1m",
                    token_name=result.overview.name or "", token_symbol=result.overview.symbol or "",
                    with_fallback=True,
                ),
                timeout=8.0,
            )
        except (asyncio.TimeoutError, Exception) as e:
            logger.debug("Chart generation: %s", e)
        if not chart_image_bytes:
            try:
                ohlcv_data = await asyncio.wait_for(
                    provider.get_ohlcv(chain, address, timeframe="1m", limit=60),
                    timeout=3.0,
                )
            except Exception:
                pass

        # Update group message tracking if scan was performed in a group
        if chat_id and update.effective_chat.type in ("group", "supergroup"):
            group_tracker = context.bot_data.get("group_tracker")
            if group_tracker and update.message:
                try:
                    group_row = await group_tracker.db_pool.fetchrow(
                        "SELECT id FROM groups WHERE telegram_id = $1",
                        chat_id,
                    )
                    if group_row:
                        await group_tracker.db_pool.execute(
                            """
                            UPDATE group_messages 
                            SET scan_performed = true 
                            WHERE group_id = $1 AND telegram_message_id = $2
                            """,
                            group_row["id"], update.message.message_id,
                        )
                except Exception as e:
                    logger.debug(f"Failed to update scan tracking: {e}")

        # Cache result for instant button responses
        cache_initial_scan(chain, address, result)
        
        # Increment user scan count
        await user_service.increment_scan_count(update.effective_user.id)
        
        # Detect chat type for WebApp support
        chat_type = "private"
        if update.effective_chat:
            if update.effective_chat.type in ("group", "supergroup"):
                chat_type = "group"
        
        # Build social links dict for keyboard buttons
        social_links = None
        if result.social:
            social_links = {
                "website": result.social.website,
                "telegram": result.social.telegram,
                "twitter": result.social.twitter,
                "discord": result.social.discord,
            }
        
        # Extract concerns for button indicators (! marks)
        concerns = extract_concerns(result)
        
        # Format keyboard (Chart not Market; Security hidden for bonding curve tokens)
        trading_enabled = getattr(context.bot_data.get("settings"), "trading_enabled", False) if context.bot_data.get("settings") else False
        keyboard = get_scan_keyboard(
            chain, address, chat_type=chat_type, social=social_links, concerns=concerns, result=result, trading_enabled=trading_enabled
        )

        # Frame sequence exits when scan_done is set; no need to await it.
        await asyncio.sleep(CINEMATIC_EDIT_DELAY)  # avoid Telegram rate limit

        # Format the caption (before editing the message). Never exceed Telegram limit.
        try:
            caption = format_scan_photo_caption(result)
        except Exception as e:
            logger.error(f"Caption formatting error: {e}", exc_info=True)
            caption = f"🔥 <b>${result.overview.symbol}</b>\n<code>{result.address}</code>\n\n👇 Tap buttons for details"
        # Final safety cap: ensure caption never over 1024 (avoids "unclosed tag" / 400 errors)
        if len(caption) > TELEGRAM_CAPTION_LIMIT:
            caption = truncate_caption_safe(caption, max_total=TELEGRAM_CAPTION_LIMIT, reserve=len("\n<i>…</i>") + 38)
        logger.info(f"Caption length: {len(caption)} chars")

        # Edit the loading photo to final scan card (no delete + new message).
        # Run card generation in a thread so it doesn't block the event loop; use a generous
        # timeout so we can fall back to caption-only if it or the upload is slow
        CARD_GEN_AND_SEND_TIMEOUT = 60.0
        card_sent = False
        card_generation_failed = False
        try:
            loop = asyncio.get_event_loop()
            card_bytes = await asyncio.wait_for(
                loop.run_in_executor(
                    None,
                    lambda: generate_scan_card(
                        result,
                        ohlcv_data=ohlcv_data,
                        chart_image_bytes=chart_image_bytes,
                    ),
                ),
                timeout=CARD_GEN_AND_SEND_TIMEOUT,
            )
            await scanning_msg.edit_media(
                media=InputMediaPhoto(
                    media=io.BytesIO(card_bytes),
                    caption=caption,
                    parse_mode="HTML",
                ),
                reply_markup=keyboard,
            )
            card_sent = True
            logger.info(f"Scan complete with dynamic card: {chain}:{address[:16]}...")
        except asyncio.TimeoutError:
            logger.warning("Dynamic card generation or upload timed out, using fallback")
            card_generation_failed = True
        except Exception as e:
            logger.warning(f"Failed to generate/send dynamic card: {e}")
            card_generation_failed = True

        if not card_sent:
            # Add "Card Generation Failed" message to caption instead of using stock image
            if card_generation_failed:
                failure_notice = "\n\n⚠️ <b>Card Generation Failed</b>"
                # Ensure caption doesn't exceed limit
                if len(caption) + len(failure_notice) <= TELEGRAM_CAPTION_LIMIT:
                    caption = caption + failure_notice
                else:
                    # Truncate caption to make room for failure notice
                    max_caption_len = TELEGRAM_CAPTION_LIMIT - len(failure_notice)
                    caption = truncate_caption_safe(caption, max_total=max_caption_len, reserve=len("\n<i>…</i>"))
                    caption = caption + failure_notice
            
            try:
                await scanning_msg.edit_caption(
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )
                card_sent = True
                logger.info(f"Scan complete (caption only): {chain}:{address[:16]}...")
            except TelegramError as e:
                logger.warning(f"Edit caption failed: {e}")

        # EMERGENCY: only replace with text if we never got a photo shown. If the message already
        # has a photo (placeholder or cinematic frame), keep it — user already sees an image.
        if not card_sent and update.effective_chat:
            has_photo = bool(getattr(scanning_msg, "photo", None))
            if not has_photo:
                try:
                    await scanning_msg.delete()
                except TelegramError:
                    pass
                try:
                    text_safe = truncate_caption_safe(caption, max_total=TELEGRAM_CAPTION_LIMIT, reserve=0, suffix="")
                    await update.effective_chat.send_message(
                        text=text_safe,
                        parse_mode="HTML",
                        reply_markup=keyboard,
                    )
                    logger.info(f"Scan complete (emergency text-only): {chain}:{address[:16]}...")
                except TelegramError as e:
                    logger.warning(f"Emergency text-only send failed: {e}")
            else:
                logger.info(f"Scan complete (kept existing photo after timeouts): {chain}:{address[:16]}...")

        # Delete the user's message (pasted address) so only the scan result remains
        if update.message and update.effective_chat:
            try:
                await context.bot.delete_message(
                    chat_id=update.effective_chat.id,
                    message_id=update.message.message_id,
                )
            except TelegramError:
                pass  # Bot may lack permission in some groups
        
    except TokenNotFoundError:
        try:
            await scanning_msg.edit_caption(
                caption=(
                    f"❌ Token not found on {chain.title()}.\n"
                    "Please check the address and try again."
                ),
                parse_mode="HTML",
            )
        except TelegramError:
            pass
    except RateLimitError:
        try:
            await scanning_msg.edit_caption(
                caption="⏳ This token was just scanned. Please wait a moment.",
                parse_mode="HTML",
            )
        except TelegramError:
            pass
    except ProviderError as e:
        logger.error(f"Provider error: {e}")
        try:
            await scanning_msg.edit_caption(
                caption="❌ Failed to fetch token data. Please try again later.",
                parse_mode="HTML",
            )
        except TelegramError:
            pass
    except Exception as e:
        logger.exception(f"Scan error: {e}")
        try:
            await scanning_msg.edit_caption(
                caption="❌ An error occurred while scanning. Please try again.",
                parse_mode="HTML",
            )
        except TelegramError:
            pass
