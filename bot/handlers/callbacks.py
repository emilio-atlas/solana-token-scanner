"""
Callback query handlers for button presses.

Includes in-memory caching for fast button responses.
"""

import asyncio
import io
import logging
import time
from typing import Optional

from telegram import Update
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from app.services.scan import ScanService
from app.models.responses import ScanResponse
from bot.formatters.scan import (
    format_scan_result,
    format_scan_photo_caption,
    format_market_detail,
    format_security_detail,
    format_social_detail,
    format_first_buyers_detail,
)
from bot.formatters.scan_holders import format_holders_detail
from bot.formatters.scan_holders_early import format_holders_early_detail
from bot.keyboards.scan import get_scan_keyboard, get_detail_keyboard, extract_concerns


logger = logging.getLogger(__name__)

# Map short callback action codes back to full names (Telegram callback_data max 64 bytes)
CB_ACTION_TO_FULL = {
    "m": "market",
    "sec": "security",
    "for": "forensics",
    "he": "holders_early",
    "h": "holders",
    "h_all": "holders_show_all",
    "fb": "first_buyers",
    "fb_all": "first_buyers_show_all",
    "soc": "social",
    "b": "back",
    "b_for": "back_forensics",
    "r": "refresh",
    "uc": "update_chart",
    "cfg": "settings",
    "s1": "soon1",
    "s2": "soon2",
    "gbuy": "group_buy",  # Group buy demo message
    "qbuy": "quick_buy",  # Quick buy demo message
}


# ═══════════════════════════════════════════════════════════════════════════════
# IN-MEMORY SCAN CACHE
# ═══════════════════════════════════════════════════════════════════════════════
# Stores recent scan results to avoid re-fetching on every button click.
# This makes button responses instant (<100ms) instead of slow (5-10s).

# Cache structure: {cache_key -> (ScanResponse dict, timestamp)}
# Cleared on bot restart (in-memory only)
_scan_cache: dict[str, tuple[dict, float]] = {}

# Last detail message ID per (chat, token) — so we delete it before sending a new detail from the card (no spam).
_detail_message_cache: dict[str, int] = {}  # key = detail_msg_key(chat_id, chain, address), value = message_id

# Cache settings: only used for tab switches (Market/Security/Holders etc.). New /scan and Refresh = always fresh.
CACHE_TTL_SECONDS = 300  # 5 minutes — tab clicks reuse result; after 5 min next click does full rescan
CACHE_MAX_SIZE = 200     # Max cached tokens


def _detail_msg_key(chat_id: int, chain: str, address: str) -> str:
    """Key for storing/retrieving the last detail message id for this chat+token."""
    return f"detail_msg:{chat_id}:{chain}:{address.lower()}"


def _cache_key(chain: str, address: str) -> str:
    """Generate cache key for a token."""
    return f"{chain}:{address.lower()}"


def _get_cached_scan(chain: str, address: str) -> Optional[ScanResponse]:
    """
    Get cached scan result if available and not expired.
    
    Returns:
        ScanResponse or None if not cached/expired
    """
    key = _cache_key(chain, address)
    
    logger.debug(f"[Cache] Looking for key: {key}")
    logger.debug(f"[Cache] Current keys: {list(_scan_cache.keys())[:5]}...")  # Show first 5 keys
    
    if key not in _scan_cache:
        logger.debug(f"[Cache] Key not found in cache")
        return None
    
    cached_data, cached_time = _scan_cache[key]
    age = time.time() - cached_time
    
    # Check if expired
    if age > CACHE_TTL_SECONDS:
        logger.info(f"[Cache] Expired (age={age:.0f}s > {CACHE_TTL_SECONDS}s)")
        del _scan_cache[key]
        return None
    
    logger.info(f"[Cache] Found valid entry (age={age:.0f}s)")
    
    # Return cached response (use model_validate for robust nested deserialization)
    try:
        return ScanResponse.model_validate(cached_data)
    except Exception as e:
        logger.warning(f"Failed to parse cached scan: {e}")
        del _scan_cache[key]
        return None


def _cache_scan(chain: str, address: str, result: ScanResponse) -> None:
    """
    Cache a scan result.
    
    Implements simple LRU by removing oldest entries when at max size.
    """
    key = _cache_key(chain, address)
    
    # Enforce max size (simple LRU: remove oldest)
    if len(_scan_cache) >= CACHE_MAX_SIZE and key not in _scan_cache:
        # Find and remove oldest entry
        oldest_key = min(_scan_cache.keys(), key=lambda k: _scan_cache[k][1])
        del _scan_cache[oldest_key]
    
    # Cache as dict (mode='json' for JSON-serializable types so deserialization is robust)
    _scan_cache[key] = (result.model_dump(mode="json"), time.time())


def _invalidate_cache(chain: str, address: str) -> None:
    """Remove a token from cache (for refresh)."""
    key = _cache_key(chain, address)
    if key in _scan_cache:
        del _scan_cache[key]


async def _increment_token_heat(trending_service, chain: str, address: str) -> None:
    """Fire-and-forget: increment internal heat for token (scan_count + last_scan_at)."""
    try:
        await trending_service.increment_token_scan(chain=chain, address=address)
    except Exception as e:
        logger.debug(f"Increment token heat failed: {e}")


# ═══════════════════════════════════════════════════════════════════════════════
# CALLBACK HANDLER
# ═══════════════════════════════════════════════════════════════════════════════


async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle button callback queries.
    
    Uses in-memory cache for instant responses on button clicks.
    
    Callback data format: action:chain:address
    """
    query = update.callback_query
    if not query or not query.data:
        return
    
    # Handle "noop" callbacks (label buttons that do nothing)
    if query.data == "noop":
        await query.answer()
        return
    
    # Skip trending callbacks (handled by separate handler)
    if query.data.startswith("trending:"):
        return
    
    # Skip wallet/trading callbacks (handled by trading handler)
    if query.data.startswith("wallet:") or query.data.startswith("trade:"):
        return

    # Trading: show Buy buttons on scan keyboard when enabled
    settings = context.bot_data.get("settings")
    trading_enabled = getattr(settings, "trading_enabled", False) if settings else False
    
    # Parse callback data
    parts = query.data.split(":")
    if len(parts) < 3:
        await query.answer()
        return
    
    action = parts[0]
    chain = parts[1]
    address = parts[2]
    # Map short codes (m, fb, sec, ...) to full action names
    original_action = action
    action = CB_ACTION_TO_FULL.get(action, action)
    logger.info(f"[Callback] Action: '{original_action}' -> '{action}' for {chain}:{address[:12]}...")

    # Handle GROUP BUY button (sends demo message in groups)
    if action == "group_buy":
        await query.answer("✅ Purchase recorded!", show_alert=False)
        
        # Get user info
        user = update.effective_user
        username = user.username if user and user.username else user.first_name if user else "User"
        username_display = f"@{username}" if user and user.username else username
        
        # Get token info from cached scan or message caption
        token_symbol = "TOKEN"
        token_name = "Token"
        result = _get_cached_scan(chain, address)
        if result:
            if result.overview:
                token_symbol = result.overview.symbol or "TOKEN"
                token_name = result.overview.name or "Token"
        
        # Format address for display
        address_short = f"{address[:4]}...{address[-4:]}" if len(address) > 8 else address
        
        # Demo purchase message
        demo_message = (
            f"🚀 <b>COMING SOON - DEMO MESSAGE</b>\n\n"
            f"✅ <b>{username_display} bought {token_symbol}!</b>\n\n"
            f"💰 <b>Amount:</b> 0.1 SOL\n"
            f"🪙 <b>Token:</b> {token_name} ({token_symbol})\n"
            f"📍 <b>Address:</b> <code>{address_short}</code>\n\n"
            f"📊 Transaction is being tracked for PnL calculation."
        )
        
        # Send message in the group
        try:
            await context.bot.send_message(
                chat_id=query.message.chat_id,
                text=demo_message,
                reply_to_message_id=query.message.message_id,
                parse_mode="HTML",
            )
        except Exception as e:
            logger.error(f"Failed to send group buy message: {e}")
            await query.answer("Failed to send message", show_alert=True)
        return

    # Handle QUICK BUY button (sends demo message in private chats)
    if action == "quick_buy":
        await query.answer("✅ Purchase recorded!", show_alert=False)
        
        # Get user info
        user = update.effective_user
        username = user.username if user and user.username else user.first_name if user else "User"
        username_display = f"@{username}" if user and user.username else username
        
        # Get token info from cached scan or message caption
        token_symbol = "TOKEN"
        token_name = "Token"
        result = _get_cached_scan(chain, address)
        if result:
            if result.overview:
                token_symbol = result.overview.symbol or "TOKEN"
                token_name = result.overview.name or "Token"
        
        # Format address for display
        address_short = f"{address[:4]}...{address[-4:]}" if len(address) > 8 else address
        
        # Demo purchase message
        demo_message = (
            f"🚀 <b>COMING SOON - DEMO MESSAGE</b>\n\n"
            f"✅ <b>{username_display} bought {token_symbol}!</b>\n\n"
            f"💰 <b>Amount:</b> 0.1 SOL\n"
            f"🪙 <b>Token:</b> {token_name} ({token_symbol})\n"
            f"📍 <b>Address:</b> <code>{address_short}</code>\n\n"
            f"📊 Transaction is being tracked for PnL calculation."
        )
        
        # Send message in the chat (works for both private and group)
        try:
            await context.bot.send_message(
                chat_id=query.message.chat_id,
                text=demo_message,
                reply_to_message_id=query.message.message_id,
                parse_mode="HTML",
            )
        except Exception as e:
            logger.error(f"Failed to send quick buy message: {e}")
            await query.answer("Failed to send message", show_alert=True)
        return

    # Placeholder buttons (SOON1, SOON2) — do nothing for now
    if action in ("soon1", "soon2"):
        await query.answer()
        return

    # Internal heat: increment token scan/click count (fire-and-forget, non-blocking)
    trending_service = context.bot_data.get("trending_service")
    if trending_service:
        asyncio.create_task(_increment_token_heat(trending_service, chain, address))
    
    scan_service: ScanService = context.bot_data["scan_service"]
    
    # Detect chat type for WebApp support
    chat_type = "private"
    if query.message and query.message.chat:
        if query.message.chat.type in ("group", "supergroup"):
            chat_type = "group"
    
    try:
        # Check in-memory cache first (instant response)
        result = _get_cached_scan(chain, address)
        
        if result:
            logger.info(f"[Cache] HIT for {chain}:{address[:12]}... - instant response!")
            # Ensure result is re-cached to extend TTL (refresh timestamp)
            _cache_scan(chain, address, result)
        else:
            # Cache miss - fetch fresh data (full scan for button responses)
            logger.info(f"[Cache] MISS for {chain}:{address[:12]}... - doing full scan (slow)")
            result = await scan_service.scan(
                chain=chain,
                address=address,
                quick=False,
            )
            # Cache for future button clicks
            _cache_scan(chain, address, result)
            logger.info(f"[Cache] Stored result for {chain}:{address[:12]}...")
        
        # Answer callback: toast for lazy-load path, else acknowledge immediately
        is_lazy_load = getattr(result, "quick_scan", False) and action in ("holders", "holders_show_all", "first_buyers", "first_buyers_show_all")
        if not is_lazy_load:
            await query.answer()
        
        # Quick-scan result but user opened Holders or First Buyers: lazy-load full data on demand
        if is_lazy_load:
            await query.answer("Fetching Deep Intel…", show_alert=False)
            try:
                if query.message.photo:
                    await query.message.edit_caption(caption="⏳ Loading full analysis…")
                else:
                    await query.message.edit_text("⏳ Loading full analysis…")
            except Exception:
                pass
            result = await scan_service.scan(
                chain=chain,
                address=address,
                quick=False,
            )
            _cache_scan(chain, address, result)
            logger.info(f"[Cache] Upgraded to full scan for {chain}:{address[:12]}...")
            # Update card caption so placeholders (Scanning...) are replaced with real detector data
            if query.message.photo:
                try:
                    full_caption = format_scan_photo_caption(result)
                    s_links = {"website": result.social.website, "telegram": result.social.telegram, "twitter": result.social.twitter, "discord": result.social.discord} if result.social else None
                    main_kb = get_scan_keyboard(chain, address, chat_type=chat_type, social=s_links, concerns=extract_concerns(result), result=result, trading_enabled=trading_enabled)
                    await query.message.edit_caption(caption=full_caption, parse_mode="HTML", reply_markup=main_kb)
                except Exception as e:
                    logger.debug("Update card caption after full scan: %s", e)
        
        # Update Chart: refresh card image only (no full re-scan)
        if action == "update_chart":
            if not query.message.photo:
                await query.answer("Use Update Chart on a scan result.", show_alert=False)
                return
            await query.answer("Updating chart...")
            from app.services.chart_generator import ChartGeneratorService
            from app.services.card_generator import generate_scan_card
            from app.services.micro_chart import build_1s_ohlc_from_txs
            from telegram import InputMediaPhoto
            provider = scan_service.provider
            chart_service = ChartGeneratorService(provider)
            token_age_seconds = result.token_age_seconds if result.token_age_seconds is not None else 999999
            ultra_fresh = token_age_seconds < 300
            chart_image_bytes, ohlcv_data = None, None
            try:
                if ultra_fresh and result.creation and result.creation.block_time and getattr(provider, "get_token_txs_recent", None):
                    creation_ts = int(result.creation.block_time.timestamp())
                    txs = await asyncio.wait_for(
                        provider.get_token_txs_recent(chain=chain, address=address, limit=200),
                        timeout=5.0,
                    )
                    if txs:
                        ohlcv_1s = build_1s_ohlc_from_txs(txs, address, creation_ts, max_txs=200)
                        if ohlcv_1s:
                            chart_image_bytes = await asyncio.get_event_loop().run_in_executor(
                                None,
                                lambda o=ohlcv_1s: chart_service.generate_chart_from_ohlcv(
                                    o,
                                    token_name=result.overview.name or "",
                                    token_symbol=result.overview.symbol or "",
                                    timeframe_label="1 Second",
                                ),
                            )
                if not chart_image_bytes:
                    chart_image_bytes, _ = await asyncio.wait_for(
                        chart_service.generate_chart(
                            chain=chain, address=address, timeframe="1m",
                            token_name=result.overview.name or "", token_symbol=result.overview.symbol or "",
                            with_fallback=True,
                        ),
                        timeout=8.0,
                    )
                if not chart_image_bytes:
                    try:
                        ohlcv_data = await asyncio.wait_for(
                            provider.get_ohlcv(chain, address, timeframe="1m", limit=60),
                            timeout=3.0,
                        )
                    except Exception:
                        pass
            except asyncio.TimeoutError:
                pass
            except Exception as e:
                logger.debug("Update chart fetch failed: %s", e)
            
            card_bytes = None
            card_generation_failed = False
            try:
                card_bytes = generate_scan_card(result, ohlcv_data=ohlcv_data, chart_image_bytes=chart_image_bytes)
            except Exception as e:
                logger.warning(f"Card generation failed in chart update: {e}")
                card_generation_failed = True
            
            caption = query.message.caption or format_scan_photo_caption(result)
            if card_generation_failed:
                failure_notice = "\n\n⚠️ <b>Card Generation Failed</b>"
                if len(caption) + len(failure_notice) <= 1024:
                    caption = caption + failure_notice
                else:
                    max_caption_len = 1024 - len(failure_notice)
                    caption = caption[:max_caption_len] + failure_notice
            social_links = None
            if result.social:
                social_links = {
                    "website": result.social.website,
                    "telegram": result.social.telegram,
                    "twitter": result.social.twitter,
                    "discord": result.social.discord,
                }
            keyboard = get_scan_keyboard(chain, address, chat_type=chat_type, social=social_links, concerns=extract_concerns(result), result=result, trading_enabled=trading_enabled)
            
            if card_bytes:
                try:
                    await query.message.edit_media(
                        media=InputMediaPhoto(media=io.BytesIO(card_bytes), caption=caption, parse_mode="HTML"),
                        reply_markup=keyboard,
                    )
                    logger.info("Chart updated (no re-scan): %s:%s...", chain, address[:16])
                except Exception as e:
                    logger.warning(f"Failed to edit media with card: {e}")
                    # Fallback to caption-only update
                    try:
                        await query.message.edit_caption(
                            caption=caption,
                            parse_mode="HTML",
                            reply_markup=keyboard,
                        )
                    except Exception as e2:
                        logger.warning(f"Failed to edit caption: {e2}")
            else:
                # Card generation failed, just update caption
                try:
                    await query.message.edit_caption(
                        caption=caption,
                        parse_mode="HTML",
                        reply_markup=keyboard,
                    )
                except Exception as e:
                    logger.warning(f"Failed to edit caption: {e}")
            return

        # Handle different actions (same 5-row keyboard on all detail views)
        social_links = None
        if result.social:
            social_links = {
                "website": result.social.website,
                "telegram": result.social.telegram,
                "twitter": result.social.twitter,
                "discord": result.social.discord,
            }
        concerns = extract_concerns(result)

        # Forensics: open submenu (Holders, Sniper, Socials, Security, Back) — just change keyboard
        if action == "forensics":
            await query.answer()
            keyboard = get_scan_keyboard(chain, address, chat_type=chat_type, result=result, current_view="forensics", trading_enabled=trading_enabled)
            await query.message.edit_reply_markup(reply_markup=keyboard)
            return
        # Settings: toast; user can use /settings for group settings
        if action == "settings":
            await query.answer("Use /settings for group settings.", show_alert=False)
            return
        # Back from detail view → restore forensics menu on scan card and delete detail message
        if action == "back_forensics":
            logger.info(f"[Back-Forensics] Back button pressed for {chain}:{address[:12]}...")
            await query.answer()
            
            # Ensure we have a valid cached result
            if not result:
                logger.info("[Back-Forensics] Cache expired, fetching fresh scan result")
                result = await scan_service.scan(
                    chain=chain,
                    address=address,
                    quick=False,
                )
                _cache_scan(chain, address, result)
            
            reply_to = query.message.reply_to_message
            if reply_to and reply_to.photo:
                logger.info("[Back-Forensics] Found reply_to photo message, restoring forensics menu")
                keyboard = get_scan_keyboard(chain, address, chat_type=chat_type, result=result, current_view="forensics", trading_enabled=trading_enabled)
                try:
                    await reply_to.edit_reply_markup(reply_markup=keyboard)
                    logger.info("[Back-Forensics] Successfully restored forensics menu")
                except Exception as e:
                    logger.warning(f"[Back-Forensics] Edit reply_to reply_markup failed: {e}")
                    # If edit fails, try editing caption too (might need full update)
                    try:
                        caption = format_scan_photo_caption(result)
                        await reply_to.edit_caption(
                            caption=caption,
                            parse_mode="HTML",
                            reply_markup=keyboard,
                        )
                        logger.info("[Back-Forensics] Successfully restored via edit_caption")
                    except Exception as e2:
                        logger.warning(f"[Back-Forensics] Edit caption also failed: {e2}")
                dkey = _detail_msg_key(query.message.chat_id, chain, address)
                _detail_message_cache.pop(dkey, None)
                try:
                    await query.message.delete()
                    logger.info("[Back-Forensics] Successfully deleted detail message")
                except Exception as e:
                    logger.warning(f"[Back-Forensics] Could not delete detail message: {e}")
            else:
                logger.warning(f"[Back-Forensics] No reply_to photo found! reply_to={reply_to}")
            return

        if action == "holders_early":
            detail_text = format_holders_early_detail(result)
            keyboard = get_detail_keyboard(chain, address, "holders_early", chat_type=chat_type, social=social_links, concerns=concerns, result=result)
        elif action == "holders":
            # From fused menu: show fully expanded top 20 holders
            detail_text = format_holders_detail(result, show_all_holders=True)
            keyboard = get_detail_keyboard(chain, address, "holders", chat_type=chat_type, social=social_links, concerns=concerns, result=result)
        elif action == "holders_show_all":
            detail_text = format_holders_detail(result, show_all_holders=True)
            keyboard = get_detail_keyboard(chain, address, "holders_show_all", chat_type=chat_type, social=social_links, concerns=concerns, result=result)
        elif action == "market":
            # ═══════════════════════════════════════════════════════════════════
            # MARKET VIEW - Shows chart image with market data as caption
            # ═══════════════════════════════════════════════════════════════════
            from app.services.chart_generator import ChartGeneratorService
            from telegram import InputMediaPhoto
            
            # Check if this is already a photo message
            is_photo_message = bool(query.message.photo)
            
            try:
                provider = scan_service.provider
                chart_service = ChartGeneratorService(provider)
                
                # Generate 1m chart by default
                chart_bytes, actual_tf = await chart_service.generate_chart(
                    chain=chain,
                    address=address,
                    timeframe="1m",
                    token_name=result.overview.name,
                    token_symbol=result.overview.symbol,
                    with_fallback=True,
                )
                
                if chart_bytes:
                    # Build market caption
                    detail_text = format_market_detail(result)
                    keyboard = get_detail_keyboard(chain, address, "market", chat_type=chat_type, active_tf=actual_tf, social=social_links, concerns=concerns, result=result)
                    
                    if is_photo_message:
                        # Edit existing photo
                        await query.message.edit_media(
                            media=InputMediaPhoto(
                                media=io.BytesIO(chart_bytes),
                                caption=detail_text,
                                parse_mode="HTML",
                            ),
                            reply_markup=keyboard,
                        )
                    else:
                        # Send new photo message
                        await query.message.reply_photo(
                            photo=chart_bytes,
                            caption=detail_text,
                            parse_mode="HTML",
                            reply_markup=keyboard,
                        )
                    return  # Exit early - already handled
                else:
                    # No chart available, fall back to text
                    detail_text = format_market_detail(result)
                    keyboard = get_detail_keyboard(chain, address, "market", chat_type=chat_type, social=social_links, concerns=concerns, result=result)
            except Exception as e:
                logger.warning(f"Chart generation failed for market view: {e}")
                detail_text = format_market_detail(result)
                keyboard = get_detail_keyboard(chain, address, "market", chat_type=chat_type, social=social_links, concerns=concerns, result=result)
        elif action == "security":
            detail_text = format_security_detail(result)
            keyboard = get_detail_keyboard(chain, address, "security", chat_type=chat_type, social=social_links, concerns=concerns, result=result)
        elif action == "social":
            detail_text = format_social_detail(result)
            keyboard = get_detail_keyboard(chain, address, "social", chat_type=chat_type, social=social_links, concerns=concerns, result=result)
        elif action == "first_buyers":
            # From fused menu: show fully expanded top 20 snipers/buyers
            detail_text = format_first_buyers_detail(result, show_all_first_buyers=True)
            keyboard = get_detail_keyboard(chain, address, "first_buyers", chat_type=chat_type, social=social_links, concerns=concerns, result=result)
        elif action == "first_buyers_show_all":
            detail_text = format_first_buyers_detail(result, show_all_first_buyers=True)
            keyboard = get_detail_keyboard(chain, address, "first_buyers_show_all", chat_type=chat_type, social=social_links, concerns=concerns, result=result)
        elif action == "chart":
            # ═══════════════════════════════════════════════════════════════════
            # CHART TIMEFRAME CHANGE - Uses same market view keyboard
            # ═══════════════════════════════════════════════════════════════════
            from app.services.chart_generator import ChartGeneratorService
            from telegram import InputMediaPhoto
            
            # Get timeframe from callback data (4th part)
            requested_tf = parts[3] if len(parts) > 3 else "1m"
            
            # Check if this is already a photo message - edit in place
            is_photo_message = bool(query.message.photo)
            
            try:
                provider = scan_service.provider
                chart_service = ChartGeneratorService(provider)
                
                # Generate chart with automatic fallback
                chart_bytes, actual_tf = await chart_service.generate_chart(
                    chain=chain,
                    address=address,
                    timeframe=requested_tf,
                    token_name=result.overview.name,
                    token_symbol=result.overview.symbol,
                    with_fallback=True,
                )
                
                if chart_bytes:
                    # Use same market detail caption + full keyboard with all nav buttons
                    detail_text = format_market_detail(result)
                    
                    # Add timeframe indicator and fallback notice
                    tf_note = f"\n📈 <b>{actual_tf.upper()}</b> chart"
                    if actual_tf != requested_tf:
                        tf_note += f" <i>(not enough data for {requested_tf.upper()})</i>"
                    detail_text = detail_text.rstrip() + tf_note
                    
                    # Use detail keyboard with market view - keeps all navigation buttons!
                    keyboard = get_detail_keyboard(chain, address, "market", chat_type=chat_type, active_tf=actual_tf, social=social_links, concerns=concerns, result=result)
                    
                    if is_photo_message:
                        # Edit existing photo
                        await query.message.edit_media(
                            media=InputMediaPhoto(
                                media=io.BytesIO(chart_bytes),
                                caption=detail_text,
                                parse_mode="HTML",
                            ),
                            reply_markup=keyboard,
                        )
                    else:
                        # Send new photo
                        await query.message.reply_photo(
                            photo=chart_bytes,
                            caption=detail_text,
                            parse_mode="HTML",
                            reply_markup=keyboard,
                        )
                else:
                    # No data available
                    error_msg = "❌ Chart unavailable - token too new."
                    if is_photo_message:
                        await query.message.edit_caption(caption=error_msg, parse_mode="HTML")
                    else:
                        await query.message.reply_text(error_msg)
                    
            except Exception as e:
                logger.error(f"Chart generation failed: {e}", exc_info=True)
            
            return  # Don't continue to the normal message edit flow
        elif action == "back":
            # Return to main overview (always use cached result; always show normal scan card)
            logger.info(f"[Back] Back button pressed for {chain}:{address[:12]}...")
            await query.answer()
            
            # Ensure we have a valid cached result (refresh if expired)
            if not result:
                logger.info("[Back] Cache expired, fetching fresh scan result")
                result = await scan_service.scan(
                    chain=chain,
                    address=address,
                    quick=False,
                )
                _cache_scan(chain, address, result)
            else:
                logger.info(f"[Back] Using cached result for {chain}:{address[:12]}...")
            
            social_links = None
            if result.social:
                social_links = {
                    "website": result.social.website,
                    "telegram": result.social.telegram,
                    "twitter": result.social.twitter,
                    "discord": result.social.discord,
                }
            concerns = extract_concerns(result)
            keyboard = get_scan_keyboard(chain, address, chat_type=chat_type, social=social_links, concerns=concerns, result=result, trading_enabled=trading_enabled)
            caption = format_scan_photo_caption(result)

            if query.message.photo:
                # We're on the main card (e.g. came from Market view) — edit in place to main caption
                logger.info("[Back] Editing photo message caption")
                try:
                    await query.message.edit_caption(
                        caption=caption,
                        parse_mode="HTML",
                        reply_markup=keyboard,
                    )
                    logger.info("[Back] Successfully edited photo caption")
                except Exception as e:
                    logger.warning(f"[Back] Edit caption failed: {e}, trying to send new message")
                    # If edit fails, send a new scan card
                    from app.services.card_generator import generate_scan_card
                    card_bytes = None
                    card_generation_failed = False
                    try:
                        card_bytes = generate_scan_card(result)
                    except Exception as card_err:
                        logger.warning(f"Card generation failed in back handler: {card_err}")
                        card_generation_failed = True
                        failure_notice = "\n\n⚠️ <b>Card Generation Failed</b>"
                        if len(caption) + len(failure_notice) <= 1024:
                            caption = caption + failure_notice
                        else:
                            max_caption_len = 1024 - len(failure_notice)
                            caption = caption[:max_caption_len] + failure_notice
                    
                    if card_bytes:
                        await query.message.reply_photo(
                            photo=io.BytesIO(card_bytes),
                            caption=caption,
                            parse_mode="HTML",
                            reply_markup=keyboard,
                        )
                    else:
                        # Send text-only message if card generation failed
                        await query.message.reply_text(
                            text=caption,
                            parse_mode="HTML",
                            reply_markup=keyboard,
                        )
            else:
                # We're on a detail reply (text). Simply delete the detail message since main scan card is still visible above.
                logger.info("[Back] Processing back from detail message (text) - deleting detail message")
                dkey = _detail_msg_key(query.message.chat_id, chain, address)
                _detail_message_cache.pop(dkey, None)  # stop tracking this message
                try:
                    await query.message.delete()
                    logger.info("[Back] Successfully deleted detail message")
                except Exception as e:
                    logger.warning(f"[Back] Could not delete detail message: {e}")
            return
        elif action == "refresh":
            # Rescan: invalidate cache and re-scan. From detail message → update card and delete detail.
            logger.info(f"[Refresh] Refresh button pressed for {chain}:{address[:12]}...")
            is_photo = bool(query.message.photo)
            is_detail_message = not is_photo and query.message.reply_to_message and bool(query.message.reply_to_message.photo)

            if is_photo:
                await query.message.edit_caption(caption="🔄 Refreshing...")
            else:
                await query.message.edit_text("🔄 Rescanning...")

            # Clear both in-memory and Redis cache
            _invalidate_cache(chain, address)
            cache = context.bot_data.get("cache")
            if cache:
                try:
                    await cache.delete(f"scan:{chain}:{address}")
                    logger.info(f"[Refresh] Cleared Redis cache for {chain}:{address[:12]}...")
                except Exception as e:
                    logger.debug(f"[Refresh] Redis cache clear failed: {e}")

            result = await scan_service.scan(chain=chain, address=address)
            _cache_scan(chain, address, result)

            social_links = None
            if result.social:
                social_links = {
                    "website": result.social.website,
                    "telegram": result.social.telegram,
                    "twitter": result.social.twitter,
                    "discord": result.social.discord,
                }
            concerns = extract_concerns(result)
            keyboard = get_scan_keyboard(chain, address, chat_type=chat_type, social=social_links, concerns=concerns, result=result, trading_enabled=trading_enabled)

            if is_photo:
                caption = format_scan_photo_caption(result)
                await query.message.edit_caption(
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )
            elif is_detail_message:
                # Rescan from detail view: update the card (reply_to) and remove this detail message
                card = query.message.reply_to_message
                caption = format_scan_photo_caption(result)
                try:
                    await card.edit_caption(
                        caption=caption,
                        parse_mode="HTML",
                        reply_markup=keyboard,
                    )
                except Exception as e:
                    logger.debug("Rescan: edit card caption failed: %s", e)
                dkey = _detail_msg_key(query.message.chat_id, chain, address)
                _detail_message_cache.pop(dkey, None)
                try:
                    await query.message.delete()
                except Exception as e:
                    logger.warning("Rescan: could not delete detail message: %s", e)
            else:
                detail_text = format_scan_result(result)
                await query.message.edit_text(
                    detail_text,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                    disable_web_page_preview=True,
                )
            return
        else:
            logger.warning(f"[Callback] Unknown action: '{action}' for {chain}:{address[:12]}...")
            await query.answer("Unknown action", show_alert=False)
            return
        
        # ═══════════════════════════════════════════════════════════════════════
        # DISPLAY DETAIL VIEW
        # For photo messages: delete previous detail message (if any), then reply with new one (no spam).
        # For text messages: edit in place (same detail message, different tab).
        # ═══════════════════════════════════════════════════════════════════════
        if query.message.photo:
            # Photo message - delete previous detail message, then send one new reply (avoids caption limit + spam)
            dkey = _detail_msg_key(query.message.chat_id, chain, address)
            prev_msg_id = _detail_message_cache.pop(dkey, None)
            if prev_msg_id is not None:
                try:
                    await context.bot.delete_message(chat_id=query.message.chat_id, message_id=prev_msg_id)
                except Exception as e:
                    logger.debug("Delete previous detail message: %s", e)
            sent = await query.message.reply_text(
                detail_text,
                parse_mode="HTML",
                reply_markup=keyboard,
                disable_web_page_preview=True,
            )
            _detail_message_cache[dkey] = sent.message_id
        else:
            try:
                await query.message.edit_text(
                    detail_text,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                    disable_web_page_preview=True,
                )
            except BadRequest as e:
                if "Message is not modified" not in str(e):
                    raise
                logger.debug("Callback: message unchanged (user tapped same view)")
        
    except BadRequest as e:
        if "Message is not modified" in str(e):
            logger.debug("Callback: message unchanged (%s)", e)
            return
        raise
    except Exception as e:
        logger.error(f"Callback error: {e}", exc_info=True)
        try:
            await query.message.reply_text(
                "❌ Failed to load details. Please try scanning again."
            )
        except Exception:
            pass


# Export cache function for scan handler to use
def cache_initial_scan(chain: str, address: str, result: ScanResponse) -> None:
    """
    Cache the initial scan result from the scan handler.
    
    Called after a fresh scan so subsequent button clicks are instant.
    """
    key = _cache_key(chain, address)
    logger.info(f"[Cache] Storing initial scan: {key} (cache size: {len(_scan_cache)})")
    _cache_scan(chain, address, result)
