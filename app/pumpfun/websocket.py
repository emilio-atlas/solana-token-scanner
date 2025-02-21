"""
Helius WebSocket Client for Pump.fun Monitoring.

Connects to Helius WebSocket API and subscribes to Pump.fun program logs
to detect new token mints in real-time.
"""

import asyncio
import json
import logging
from datetime import datetime
from typing import Optional, Callable, Awaitable, Any, Dict
from dataclasses import dataclass, field

import websockets
from websockets.exceptions import ConnectionClosed, WebSocketException

from app.pumpfun.constants import (
    PUMPFUN_PROGRAM_ID,
    CREATE_LOG_PATTERNS,
    BUY_LOG_PATTERNS,
    PUMPFUN_INVOKE_PATTERN,
)
from app.pumpfun.config import get_pumpfun_settings


logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# TYPE DEFINITIONS
# ═══════════════════════════════════════════════════════════════════════════════

# Callback type for handling log notifications
LogCallback = Callable[[str, list, Optional[dict]], Awaitable[None]]


# ═══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class WebSocketStats:
    """Statistics for the WebSocket connection."""
    
    connected_at: Optional[datetime] = None
    disconnected_at: Optional[datetime] = None
    reconnect_count: int = 0
    messages_received: int = 0
    create_events: int = 0
    buy_events: int = 0
    errors: int = 0
    last_message_at: Optional[datetime] = None


@dataclass
class SubscriptionState:
    """State for a WebSocket subscription."""
    
    subscription_id: Optional[int] = None
    is_subscribed: bool = False
    subscribed_at: Optional[datetime] = None


# ═══════════════════════════════════════════════════════════════════════════════
# WEBSOCKET CLIENT
# ═══════════════════════════════════════════════════════════════════════════════

class HeliusWebSocket:
    """
    Helius WebSocket client for real-time Pump.fun monitoring.
    
    Uses logsSubscribe to receive program logs for the Pump.fun program ID.
    Automatically handles reconnection and subscription management.
    
    Usage:
        ws = HeliusWebSocket(api_key="your-api-key")
        ws.on_create = my_create_handler
        ws.on_buy = my_buy_handler
        await ws.connect()
    """
    
    def __init__(
        self,
        api_key: str,
        on_create: Optional[LogCallback] = None,
        on_buy: Optional[LogCallback] = None,
        on_error: Optional[Callable[[Exception], Awaitable[None]]] = None,
    ):
        """
        Initialize the WebSocket client.
        
        Args:
            api_key: Helius API key
            on_create: Callback for Create events
            on_buy: Callback for Buy events  
            on_error: Callback for errors
        """
        self.api_key = api_key
        self.settings = get_pumpfun_settings()
        
        # Callbacks
        self.on_create = on_create
        self.on_buy = on_buy
        self.on_error = on_error
        
        # Connection state
        self._ws: Optional[websockets.WebSocketClientProtocol] = None
        self._running = False
        self._should_reconnect = True
        self._request_id = 0
        
        # Subscription state
        self._subscription = SubscriptionState()
        
        # Statistics
        self.stats = WebSocketStats()
        
        # Tasks
        self._receive_task: Optional[asyncio.Task] = None
        self._ping_task: Optional[asyncio.Task] = None
    
    @property
    def ws_url(self) -> str:
        """Get the WebSocket URL with API key."""
        return self.settings.helius_ws_url.format(api_key=self.api_key)
    
    @property
    def is_connected(self) -> bool:
        """Check if WebSocket is connected."""
        return self._ws is not None and self._ws.open
    
    def _next_request_id(self) -> int:
        """Generate unique request ID."""
        self._request_id += 1
        return self._request_id
    
    # ═══════════════════════════════════════════════════════════════════════════
    # CONNECTION MANAGEMENT
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def connect(self) -> None:
        """
        Connect to Helius WebSocket and start receiving messages.
        
        This method will:
        1. Establish WebSocket connection
        2. Subscribe to Pump.fun program logs
        3. Start message processing loop
        4. Handle reconnection on disconnect
        """
        self._running = True
        self._should_reconnect = True
        
        while self._running and self._should_reconnect:
            try:
                logger.info(f"Connecting to Helius WebSocket...")
                
                async with websockets.connect(
                    self.ws_url,
                    ping_interval=self.settings.ws_ping_interval_seconds,
                    ping_timeout=30,
                    close_timeout=10,
                ) as ws:
                    self._ws = ws
                    self.stats.connected_at = datetime.utcnow()
                    logger.info("Connected to Helius WebSocket")
                    
                    # Subscribe to Pump.fun logs
                    await self._subscribe()
                    
                    # Start ping task
                    self._ping_task = asyncio.create_task(self._ping_loop())
                    
                    # Process messages
                    await self._receive_loop()
                    
            except ConnectionClosed as e:
                logger.warning(f"WebSocket connection closed: {e}")
                self.stats.disconnected_at = datetime.utcnow()
                
            except WebSocketException as e:
                logger.error(f"WebSocket error: {e}")
                self.stats.errors += 1
                if self.on_error:
                    await self.on_error(e)
                    
            except Exception as e:
                logger.error(f"Unexpected error: {e}")
                self.stats.errors += 1
                if self.on_error:
                    await self.on_error(e)
            
            finally:
                self._ws = None
                self._subscription = SubscriptionState()
                
                if self._ping_task:
                    self._ping_task.cancel()
                    try:
                        await self._ping_task
                    except asyncio.CancelledError:
                        pass
            
            # Reconnect with backoff
            if self._running and self._should_reconnect:
                self.stats.reconnect_count += 1
                delay = min(
                    self.settings.ws_reconnect_delay_seconds * (2 ** min(self.stats.reconnect_count, 5)),
                    60  # Max 60 seconds
                )
                logger.info(f"Reconnecting in {delay} seconds (attempt {self.stats.reconnect_count})")
                await asyncio.sleep(delay)
    
    async def disconnect(self) -> None:
        """Gracefully disconnect from WebSocket."""
        logger.info("Disconnecting from Helius WebSocket...")
        self._running = False
        self._should_reconnect = False
        
        if self._ws and self._ws.open:
            # Unsubscribe first
            if self._subscription.subscription_id:
                await self._unsubscribe()
            
            await self._ws.close()
        
        self.stats.disconnected_at = datetime.utcnow()
        logger.info("Disconnected from Helius WebSocket")
    
    # ═══════════════════════════════════════════════════════════════════════════
    # SUBSCRIPTION MANAGEMENT
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def _subscribe(self) -> None:
        """Subscribe to Pump.fun program logs."""
        if not self._ws or not self._ws.open:
            logger.warning("Cannot subscribe: WebSocket not connected")
            return
        
        request = {
            "jsonrpc": "2.0",
            "id": self._next_request_id(),
            "method": "logsSubscribe",
            "params": [
                {
                    "mentions": [PUMPFUN_PROGRAM_ID]
                },
                {
                    "commitment": "processed"  # Fastest, less finality
                }
            ]
        }
        
        logger.info(f"Subscribing to Pump.fun logs (program: {PUMPFUN_PROGRAM_ID})")
        await self._ws.send(json.dumps(request))
        
        # Wait for subscription confirmation
        try:
            response = await asyncio.wait_for(self._ws.recv(), timeout=10)
            data = json.loads(response)
            
            if "result" in data:
                self._subscription.subscription_id = data["result"]
                self._subscription.is_subscribed = True
                self._subscription.subscribed_at = datetime.utcnow()
                logger.info(f"Subscribed with ID: {self._subscription.subscription_id}")
            elif "error" in data:
                logger.error(f"Subscription failed: {data['error']}")
                
        except asyncio.TimeoutError:
            logger.error("Subscription confirmation timeout")
    
    async def _unsubscribe(self) -> None:
        """Unsubscribe from Pump.fun program logs."""
        if not self._ws or not self._ws.open:
            return
        
        if not self._subscription.subscription_id:
            return
        
        request = {
            "jsonrpc": "2.0",
            "id": self._next_request_id(),
            "method": "logsUnsubscribe",
            "params": [self._subscription.subscription_id]
        }
        
        logger.info(f"Unsubscribing from subscription {self._subscription.subscription_id}")
        await self._ws.send(json.dumps(request))
        
        self._subscription = SubscriptionState()
    
    # ═══════════════════════════════════════════════════════════════════════════
    # MESSAGE PROCESSING
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def _receive_loop(self) -> None:
        """Main loop for receiving and processing messages."""
        if not self._ws:
            return
        
        async for message in self._ws:
            try:
                self.stats.messages_received += 1
                self.stats.last_message_at = datetime.utcnow()
                
                data = json.loads(message)
                await self._handle_message(data)
                
            except json.JSONDecodeError as e:
                logger.warning(f"Invalid JSON received: {e}")
                self.stats.errors += 1
                
            except Exception as e:
                logger.error(f"Error processing message: {e}")
                self.stats.errors += 1
    
    async def _handle_message(self, data: Dict[str, Any]) -> None:
        """
        Handle a parsed WebSocket message.
        
        Filters for logsNotification and dispatches to appropriate handlers.
        """
        # Check if it's a notification
        method = data.get("method")
        if method != "logsNotification":
            # Could be subscription confirmation or other response
            logger.debug(f"Non-notification message: {data.get('method', 'unknown')}")
            return
        
        # Extract notification data
        params = data.get("params", {})
        result = params.get("result", {})
        value = result.get("value", {})
        
        signature = value.get("signature", "")
        logs = value.get("logs", [])
        err = value.get("err")
        
        if not signature or not logs:
            return
        
        # Skip failed transactions
        if err:
            logger.debug(f"Skipping failed transaction: {signature[:16]}...")
            return
        
        # Dispatch based on log content
        await self._dispatch_event(signature, logs, value)
    
    async def _dispatch_event(
        self,
        signature: str,
        logs: list,
        raw_value: dict
    ) -> None:
        """Dispatch event to appropriate callback based on log content."""
        
        # Check for Pump.fun Create event - must be within a Pump.fun program context
        # "Instruction: Create" can come from other programs (e.g. Jupiter's CreateTokenAccount)
        # So we need to verify it's actually from Pump.fun
        if self._is_pumpfun_create(logs):
            self.stats.create_events += 1
            logger.info(f"Create event detected: {signature[:16]}...")
            
            if self.on_create:
                try:
                    await self.on_create(signature, logs, raw_value)
                except Exception as e:
                    logger.error(f"Error in on_create callback: {e}")
            return
        
        # Check for Buy event (various patterns including BuyExactSolIn from Jupiter routing)
        if self._is_pumpfun_buy(logs):
            self.stats.buy_events += 1
            logger.debug(f"Buy event detected: {signature[:16]}...")
            
            if self.on_buy:
                try:
                    await self.on_buy(signature, logs, raw_value)
                except Exception as e:
                    logger.error(f"Error in on_buy callback: {e}")
            return
    
    def _is_pumpfun_create(self, logs: list) -> bool:
        """
        Check if logs indicate a Pump.fun Create instruction.
        
        Must have:
        1. Pump.fun program invoke
        2. "Instruction: Create" or "Instruction: CreateV2" log AFTER the invoke
        """
        in_pumpfun_context = False
        
        for log in logs:
            # Track when we enter/exit Pump.fun program
            if PUMPFUN_INVOKE_PATTERN in log:
                in_pumpfun_context = True
            elif "success" in log and PUMPFUN_PROGRAM_ID in log:
                in_pumpfun_context = False
            
            # Check for Create instruction only within Pump.fun context
            if in_pumpfun_context:
                stripped = log.strip()
                for pattern in CREATE_LOG_PATTERNS:
                    if stripped == pattern:
                        return True
        
        return False
    
    def _is_pumpfun_buy(self, logs: list) -> bool:
        """Check if logs indicate a Pump.fun Buy instruction."""
        for pattern in BUY_LOG_PATTERNS:
            if any(pattern in log for log in logs):
                return True
        return False
    
    async def _ping_loop(self) -> None:
        """Keep-alive ping loop."""
        while self._running and self._ws and self._ws.open:
            try:
                await asyncio.sleep(self.settings.ws_ping_interval_seconds)
                
                # Send a simple RPC request as a ping
                request = {
                    "jsonrpc": "2.0",
                    "id": self._next_request_id(),
                    "method": "getHealth",
                }
                await self._ws.send(json.dumps(request))
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning(f"Ping error: {e}")
    
    # ═══════════════════════════════════════════════════════════════════════════
    # STATISTICS
    # ═══════════════════════════════════════════════════════════════════════════
    
    def get_stats(self) -> dict:
        """Get WebSocket statistics as a dictionary."""
        return {
            "connected": self.is_connected,
            "connected_at": self.stats.connected_at.isoformat() if self.stats.connected_at else None,
            "subscription_id": self._subscription.subscription_id,
            "is_subscribed": self._subscription.is_subscribed,
            "messages_received": self.stats.messages_received,
            "create_events": self.stats.create_events,
            "buy_events": self.stats.buy_events,
            "errors": self.stats.errors,
            "reconnect_count": self.stats.reconnect_count,
            "last_message_at": self.stats.last_message_at.isoformat() if self.stats.last_message_at else None,
        }


# ═══════════════════════════════════════════════════════════════════════════════
# FACTORY FUNCTION
# ═══════════════════════════════════════════════════════════════════════════════

def create_helius_websocket(
    api_key: Optional[str] = None,
    on_create: Optional[LogCallback] = None,
    on_buy: Optional[LogCallback] = None,
) -> HeliusWebSocket:
    """
    Factory function to create a HeliusWebSocket instance.
    
    Args:
        api_key: Helius API key (defaults to settings)
        on_create: Callback for Create events
        on_buy: Callback for Buy events
        
    Returns:
        Configured HeliusWebSocket instance
    """
    settings = get_pumpfun_settings()
    key = api_key or settings.helius_api_key
    
    if not key:
        raise ValueError("Helius API key is required for WebSocket connection")
    
    return HeliusWebSocket(
        api_key=key,
        on_create=on_create,
        on_buy=on_buy,
    )
