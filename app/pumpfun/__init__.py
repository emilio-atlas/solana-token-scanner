"""
Pump.fun Trend Detection Module.

A modular system for real-time detection and analysis of Pump.fun token launches.

Features:
- Real-time mint detection via Helius WebSocket
- Early buyer tracking and scout wallet discovery
- Heuristic-based shortlisting
- Birdeye enrichment for shortlisted tokens
- Semantic clustering for narrative detection
- Telegram alerts for high-scoring tokens and trending narratives

Usage:
    from app.pumpfun import PumpfunService
    
    service = PumpfunService(db_pool, helius_provider, birdeye_provider)
    await service.start()
"""

from app.pumpfun.constants import (
    PUMPFUN_PROGRAM_ID,
    CREATE_DISCRIMINATOR,
    BUY_DISCRIMINATOR,
)
from app.pumpfun.config import get_pumpfun_settings, PumpfunSettings
from app.pumpfun.service import PumpfunService

__all__ = [
    "PUMPFUN_PROGRAM_ID",
    "CREATE_DISCRIMINATOR",
    "BUY_DISCRIMINATOR",
    "PumpfunService",
    "PumpfunSettings",
    "get_pumpfun_settings",
]
