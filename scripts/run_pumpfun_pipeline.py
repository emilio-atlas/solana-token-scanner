#!/usr/bin/env python3
"""
Run the full Pump.fun pipeline (no Telegram bot).

Starts: Ingest (Birdeye or Helius WS) → Buyer tracker → Shortlist → Enrichment.
Runs for a fixed duration so you can see tokens, early buys, shortlist, etc.

Usage:
  python scripts/run_pumpfun_pipeline.py [seconds]
  Default: 120 seconds. Ctrl+C to stop early.
"""

import asyncio
import logging
import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


async def main():
    seconds = int(sys.argv[1]) if len(sys.argv) > 1 else 120

    from app.pumpfun.config import get_pumpfun_settings
    from app.database.connection import DatabasePool
    from app.providers.helius import HeliusProvider
    from app.providers.birdeye import BirdeyeProvider
    from app.pumpfun import PumpfunService

    settings = get_pumpfun_settings()
    if not settings.enabled:
        logger.error("PUMPFUN_ENABLED is false. Set PUMPFUN_ENABLED=true in .env")
        sys.exit(1)

    db_url = settings.database_url
    if not db_url:
        from app.config import get_settings
        db_url = get_settings().database_url
    if not db_url:
        logger.error("No database URL (PUMPFUN_DATABASE_URL or DATABASE_URL)")
        sys.exit(1)

    helius_key = settings.helius_api_key
    if not helius_key:
        from app.config import get_settings
        helius_key = get_settings().helius_api_key
    if not helius_key:
        logger.error("Helius API key required for buyer tracker (PUMPFUN_HELIUS_API_KEY or HELIUS_API_KEY)")
        sys.exit(1)

    birdeye_key = settings.birdeye_api_key
    if not birdeye_key:
        from app.config import get_settings
        birdeye_key = get_settings().birdeye_api_key
    if not birdeye_key:
        logger.error("Birdeye API key required (BIRDEYE_API_KEY or PUMPFUN_BIRDEYE_API_KEY)")
        sys.exit(1)

    use_birdeye_ws = settings.use_birdeye_websocket and (settings.birdeye_api_key or "").strip()
    logger.info(
        "Connecting... Ingest=%s, DB=%s",
        "Birdeye WebSocket" if use_birdeye_ws else "Helius WebSocket",
        "PUMPFUN_DB" if settings.database_url else "main DB",
    )

    db_pool = DatabasePool(db_url)
    await db_pool.connect()
    helius = HeliusProvider(api_key=helius_key)
    birdeye = BirdeyeProvider(api_key=birdeye_key)

    service = PumpfunService(
        db_pool=db_pool,
        helius_provider=helius,
        birdeye_provider=birdeye,
        telegram_bot=None,
    )
    logger.info("Starting full Pump.fun pipeline for %s seconds...", seconds)
    await service.start()

    try:
        await asyncio.sleep(seconds)
    except KeyboardInterrupt:
        logger.info("Stopped by user")
    finally:
        await service.stop()
        await birdeye.close()
        await helius.close()
        await db_pool.disconnect()

    # Summary
    if service.ingest:
        istats = service.ingest.get_stats()
        logger.info(
            "Ingest: tokens_ingested=%s tokens_failed=%s deployers_seen=%s",
            istats.get("tokens_ingested", 0),
            istats.get("tokens_failed", 0),
            istats.get("deployers_seen", 0),
        )
        if istats.get("birdeye_websocket"):
            logger.info("Birdeye WS: %s", istats["birdeye_websocket"])
    if service.buyer_tracker:
        bstats = service.buyer_tracker.stats
        logger.info(
            "Buyer tracker: tokens_watched=%s tokens_completed=%s total_buys=%s scouts=%s",
            bstats.tokens_watched,
            bstats.tokens_completed,
            bstats.total_buys_tracked,
            bstats.scouts_discovered,
        )
    logger.info("Pipeline run finished.")


if __name__ == "__main__":
    asyncio.run(main())
