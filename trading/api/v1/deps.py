"""
Trading API dependencies.

Builds RPC (Helius), Jupiter Lite, and TradeService. RPC is closed on app shutdown.
"""

import logging
from typing import Optional

from trading.core.config import get_helius_rpc_url
from trading.core.providers.helius_rpc import HeliusRpcProvider
from trading.core.providers.jupiter import JupiterLiteProvider
from trading.core.services.trade_service import TradeService

logger = logging.getLogger(__name__)

_rpc: Optional[HeliusRpcProvider] = None
_jupiter: Optional[JupiterLiteProvider] = None
_trade_service: Optional[TradeService] = None


def get_rpc() -> Optional[HeliusRpcProvider]:
    """Return Helius RPC provider; None if HELIUS not configured."""
    global _rpc
    if _rpc is None:
        url = get_helius_rpc_url()
        if not url:
            return None
        try:
            _rpc = HeliusRpcProvider(rpc_url=url)
        except Exception as e:
            logger.warning("Helius RPC not available: %s", e)
            return None
    return _rpc


def get_jupiter() -> JupiterLiteProvider:
    """Return Jupiter Lite provider (no API key)."""
    global _jupiter
    if _jupiter is None:
        _jupiter = JupiterLiteProvider()
    return _jupiter


def get_trade_service() -> Optional[TradeService]:
    """Return TradeService if RPC is available; None otherwise."""
    global _trade_service
    rpc = get_rpc()
    if rpc is None:
        return None
    if _trade_service is None:
        _trade_service = TradeService(rpc=rpc, jupiter=get_jupiter())
    return _trade_service


async def close_rpc() -> None:
    """Close RPC client on app shutdown."""
    global _rpc
    if _rpc is not None:
        await _rpc.close()
        _rpc = None
        logger.info("Helius RPC closed")
