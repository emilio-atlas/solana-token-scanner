"""
Birdeye WebSocket client for new token listings (testing alternative to Helius).

Subscribes to SUBSCRIBE_TOKEN_NEW_LISTING and optionally filters by
sources=["pump_dot_fun"]. Provides clean token data without transaction decoding.

Docs: docs/Birdeye-docs/Websockets/new-token-listing.md.txt
"""

import asyncio
import json
import logging
from datetime import datetime
from typing import Optional, Callable, Awaitable, Any, Dict
from dataclasses import dataclass

import websockets
from websockets.exceptions import ConnectionClosed, WebSocketException

from app.pumpfun.config import get_pumpfun_settings


logger = logging.getLogger(__name__)


# Callback: (mint, name, symbol, liquidity, decimals, timestamp) -> None
BirdeyeListingCallback = Callable[[str, str, str, str, int, datetime], Awaitable[None]]


@dataclass
class BirdeyeWebSocketStats:
    """Statistics for the Birdeye WebSocket connection."""

    connected_at: Optional[datetime] = None
    disconnected_at: Optional[datetime] = None
    reconnect_count: int = 0
    messages_received: int = 0
    listing_events: int = 0
    errors: int = 0
    last_message_at: Optional[datetime] = None


class BirdeyeWebSocket:
    """
    Birdeye WebSocket client for real-time new token listings.

    Uses SUBSCRIBE_TOKEN_NEW_LISTING; optionally filter by sources=["pump_dot_fun"].
    Waits for WELCOME then sends subscription. No transaction fetch/decode needed.
    """

    def __init__(
        self,
        api_key: str,
        on_listing: Optional[BirdeyeListingCallback] = None,
        on_error: Optional[Callable[[Exception], Awaitable[None]]] = None,
        sources: Optional[list] = None,
    ):
        """
        Initialize the Birdeye WebSocket client.

        Args:
            api_key: Birdeye API key
            on_listing: Callback(mint, name, symbol, liquidity, decimals, timestamp)
            on_error: Callback for errors
            sources: Optional list e.g. ["pump_dot_fun"] to filter meme sources
        """
        self.api_key = api_key
        self.settings = get_pumpfun_settings()
        self.on_listing = on_listing
        self.on_error = on_error
        self.sources = sources or ["pump_dot_fun"]

        self._ws: Optional[websockets.WebSocketClientProtocol] = None
        self._running = False
        self._should_reconnect = True
        self.stats = BirdeyeWebSocketStats()
        self._ping_task: Optional[asyncio.Task] = None
        self._welcome_received = False

    @property
    def ws_url(self) -> str:
        """WebSocket URL with API key."""
        return self.settings.birdeye_ws_url.format(api_key=self.api_key)

    @property
    def is_connected(self) -> bool:
        return self._ws is not None and self._ws.open

    async def connect(self) -> None:
        """Connect, subscribe to new listings, and run receive loop with reconnect."""
        self._running = True
        self._should_reconnect = True
        retry_delay = 5
        max_retry_delay = 300

        while self._running and self._should_reconnect:
            try:
                logger.info("Connecting to Birdeye WebSocket...")

                # Birdeye doc: Origin + subprotocol required for subscription
                async with websockets.connect(
                    self.ws_url,
                    ping_interval=None,
                    close_timeout=10,
                    extra_headers={
                        "Origin": "https://birdeye.so",
                    },
                    subprotocols=["echo-protocol"],
                ) as ws:
                    self._ws = ws
                    self.stats.connected_at = datetime.utcnow()
                    self._welcome_received = False
                    logger.info("Connected to Birdeye WebSocket")

                    self._ping_task = asyncio.create_task(self._heartbeat(ws))
                    await self._receive_loop(ws)

            except ConnectionClosed as e:
                logger.warning("Birdeye WebSocket connection closed: %s", e)
                self.stats.disconnected_at = datetime.utcnow()
            except WebSocketException as e:
                logger.error("Birdeye WebSocket error: %s", e)
                self.stats.errors += 1
                if self.on_error:
                    await self.on_error(e)
            except Exception as e:
                logger.error("Unexpected error in Birdeye WebSocket: %s", e, exc_info=True)
                self.stats.errors += 1
                if self.on_error:
                    await self.on_error(e)
            finally:
                self._ws = None
                self._welcome_received = False
                if self._ping_task:
                    self._ping_task.cancel()
                    try:
                        await self._ping_task
                    except asyncio.CancelledError:
                        pass

            if self._running and self._should_reconnect:
                self.stats.reconnect_count += 1
                delay = min(retry_delay * (2 ** min(self.stats.reconnect_count, 5)), max_retry_delay)
                retry_delay = min(retry_delay * 2, max_retry_delay)
                logger.info("Reconnecting in %s seconds (attempt %s)", delay, self.stats.reconnect_count)
                await asyncio.sleep(delay)

    async def disconnect(self) -> None:
        """Disconnect from Birdeye WebSocket."""
        logger.info("Disconnecting from Birdeye WebSocket...")
        self._running = False
        self._should_reconnect = False
        if self._ws and self._ws.open:
            await self._ws.close()
        self.stats.disconnected_at = datetime.utcnow()
        logger.info("Disconnected from Birdeye WebSocket")

    async def _receive_loop(self, ws: websockets.WebSocketClientProtocol) -> None:
        """Receive messages and handle WELCOME + TOKEN_NEW_LISTING_DATA."""
        async for raw_message in ws:
            try:
                self.stats.messages_received += 1
                self.stats.last_message_at = datetime.utcnow()

                if isinstance(raw_message, bytes):
                    raw_message = raw_message.decode("utf-8")
                msg = json.loads(raw_message)
                msg_type = msg.get("type", "")

                # Log every message type so we see what Birdeye sends
                logger.info("Birdeye msg type=%s", msg_type or "(empty)")

                if not self._welcome_received and msg_type == "WELCOME":
                    self._welcome_received = True
                    # No sources filter = get ALL new meme listings (pump + meteora + ...) to verify stream
                    payload: Dict[str, Any] = {
                        "type": "SUBSCRIBE_TOKEN_NEW_LISTING",
                        "meme_platform_enabled": True,
                    }
                    # Optionally filter server-side (can disable to get any listing first)
                    if self.sources:
                        payload["sources"] = self.sources
                    await ws.send(json.dumps(payload))
                    logger.info("Sent SUBSCRIBE_TOKEN_NEW_LISTING payload=%s", payload)

                if msg_type == "TOKEN_NEW_LISTING_DATA":
                    data = msg.get("data", {})
                    mint = data.get("address")
                    name = data.get("name", "Unknown")
                    symbol = data.get("symbol", "Unknown")
                    liquidity = data.get("liquidity", "0")
                    if isinstance(liquidity, (int, float)):
                        liquidity = str(liquidity)
                    decimals = data.get("decimals", 0)
                    if isinstance(decimals, str):
                        try:
                            decimals = int(decimals)
                        except (ValueError, TypeError):
                            decimals = 0
                    ts = data.get("liquidityAddedAt", 0)
                    if isinstance(ts, str):
                        try:
                            ts = int(ts)
                        except (ValueError, TypeError):
                            ts = 0
                    timestamp = datetime.fromtimestamp(ts) if ts else datetime.utcnow()

                    if not mint:
                        continue
                    self.stats.listing_events += 1
                    logger.info("Birdeye new listing: %s (%s) mint=%s...", symbol, (name or "")[:30], mint[:16])

                    if self.on_listing:
                        try:
                            await self.on_listing(mint, name or "", symbol or "", liquidity, decimals, timestamp)
                        except Exception as e:
                            logger.error("Error in on_listing callback: %s", e, exc_info=True)

            except json.JSONDecodeError as e:
                logger.warning("Invalid JSON from Birdeye: %s", e)
                self.stats.errors += 1
            except Exception as e:
                logger.error("Error processing Birdeye message: %s", e)
                self.stats.errors += 1

    async def _heartbeat(self, ws: websockets.WebSocketClientProtocol) -> None:
        """Send periodic pings to keep connection alive."""
        try:
            while self._running and ws.open:
                await asyncio.sleep(20)
                try:
                    await ws.ping()
                except Exception as e:
                    logger.warning("Birdeye ping failed: %s", e)
                    break
        except asyncio.CancelledError:
            pass

    def get_stats(self) -> dict:
        """Return stats dict for monitoring."""
        return {
            "connected": self.is_connected,
            "connected_at": self.stats.connected_at.isoformat() if self.stats.connected_at else None,
            "messages_received": self.stats.messages_received,
            "listing_events": self.stats.listing_events,
            "errors": self.stats.errors,
            "reconnect_count": self.stats.reconnect_count,
            "last_message_at": self.stats.last_message_at.isoformat() if self.stats.last_message_at else None,
        }


def create_birdeye_websocket(
    api_key: Optional[str] = None,
    on_listing: Optional[BirdeyeListingCallback] = None,
    sources: Optional[list] = None,
) -> BirdeyeWebSocket:
    """Create a BirdeyeWebSocket using config API key if not provided."""
    settings = get_pumpfun_settings()
    key = api_key or settings.birdeye_api_key
    if not key:
        raise ValueError("Birdeye API key is required for WebSocket")
    return BirdeyeWebSocket(api_key=key, on_listing=on_listing, sources=sources or ["pump_dot_fun"])
