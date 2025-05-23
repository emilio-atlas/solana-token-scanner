#!/usr/bin/env python3
"""
Run only the Pump.fun ingest service (no Telegram bot).

Use this to verify Create/CreateV2/CreateIdempotent decoding.
Run for ~90 seconds and watch logs for "New token:" (success) or "Could not decode Create event" (failure).

Usage:
  python scripts/run_ingest_only.py [seconds]
  Default: 90 seconds. Ctrl+C to stop early.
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
    seconds = int(sys.argv[1]) if len(sys.argv) > 1 else 90

    from app.pumpfun.config import get_pumpfun_settings
    from app.database.connection import DatabasePool
    from app.providers.helius import HeliusProvider
    from app.providers.birdeye import BirdeyeProvider
    from app.pumpfun.services.ingest_service import IngestService

    settings = get_pumpfun_settings()
    db_url = settings.database_url
    use_birdeye = settings.use_birdeye_websocket and (settings.birdeye_api_key or "").strip()
    helius_key = None if use_birdeye else (settings.helius_api_key or None)
    birdeye_key = (settings.birdeye_api_key or "").strip()

    if not db_url:
        from app.config import get_settings
        db_url = get_settings().database_url
    if not use_birdeye and not helius_key:
        from app.config import get_settings
        helius_key = get_settings().helius_api_key

    if use_birdeye:
        if not birdeye_key:
            logger.error("PUMPFUN_BIRDEYE_API_KEY required when PUMPFUN_USE_BIRDEYE_WEBSOCKET=true")
            sys.exit(1)
        logger.info("Using Birdeye WebSocket for new token listings (no Helius).")
    else:
        if not helius_key:
            logger.error("No Helius API key (PUMPFUN_HELIUS_API_KEY or HELIUS_API_KEY)")
            sys.exit(1)
    if not db_url:
        logger.error("No database URL (PUMPFUN_DATABASE_URL or DATABASE_URL)")
        sys.exit(1)

    logger.info("Connecting to DB...")
    db_pool = DatabasePool(db_url)
    await db_pool.connect()
    helius = HeliusProvider(api_key=helius_key) if helius_key else None
    birdeye = BirdeyeProvider(api_key=birdeye_key) if (use_birdeye and birdeye_key) else None

    ingest = IngestService(
        db_pool=db_pool,
        helius_provider=helius,
        birdeye_provider=birdeye,
    )
    mode = "Birdeye WS" if use_birdeye else "Helius decode"
    logger.info("Starting Pump.fun ingest (%s). Will run for %s seconds...", mode, seconds)
    await ingest.start()

    try:
        await asyncio.sleep(seconds)
    except KeyboardInterrupt:
        logger.info("Stopped by user")
    finally:
        await ingest.stop()
        if helius:
            await helius.close()
        if birdeye:
            await birdeye.close()
        await db_pool.disconnect()

    stats = ingest.get_stats()
    logger.info(
        "Ingest finished. tokens_ingested=%s tokens_failed=%s deployers_seen=%s",
        stats.get("tokens_ingested", 0),
        stats.get("tokens_failed", 0),
        stats.get("deployers_seen", 0),
    )
    if stats.get("birdeye_websocket"):
        logger.info("Birdeye WS: %s", stats["birdeye_websocket"])
    if stats.get("tokens_ingested", 0) > 0:
        logger.info("Ingest is working (New token lines = success).")
    elif stats.get("tokens_failed", 0) > 0 and stats.get("tokens_ingested", 0) == 0 and not use_birdeye:
        logger.warning("All Create events failed to decode - check logs for 'Could not decode Create event'.")
    elif use_birdeye and stats.get("tokens_ingested", 0) == 0:
        logger.info("No new listings in this window (or Birdeye stream not yet sending).")
    else:
        logger.info("No Create events in this window (normal if traffic is low).")


if __name__ == "__main__":
    asyncio.run(main())
