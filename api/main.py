"""
FastAPI application entry point.

Optional REST API for website or external integrations.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database.connection import DatabasePool
from app.cache.redis import CacheClient
from app.providers.birdeye import BirdeyeProvider
from app.scoring.heuristics import HeuristicManager
from app.scoring.engine import ScoringEngine
from app.services.scan import ScanService

from api.v1.endpoints import scan, health


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan - startup and shutdown."""
    settings = get_settings()
    
    # Startup
    logger.info("Starting API...")
    
    # Database
    db_pool = DatabasePool(settings.database_url)
    await db_pool.connect()
    app.state.db_pool = db_pool
    
    # Cache
    cache = CacheClient(settings.redis_url)
    try:
        await cache.connect()
        app.state.cache = cache
    except Exception as e:
        logger.warning(f"Redis connection failed: {e}")
        app.state.cache = None
    
    # Provider
    provider = BirdeyeProvider(settings.birdeye_api_key)
    app.state.provider = provider
    
    # Heuristics
    heuristics = HeuristicManager(db_pool)
    await heuristics.load()
    app.state.heuristics = heuristics
    
    # Scoring
    scoring = ScoringEngine(heuristics)
    app.state.scoring = scoring
    
    # Scan service
    app.state.scan_service = ScanService(
        provider=provider,
        scoring_engine=scoring,
        cache=cache,
        db_pool=db_pool,
        cooldown_seconds=settings.scan_cooldown_seconds,
    )
    
    logger.info("API started")
    
    yield
    
    # Shutdown
    logger.info("Shutting down API...")
    
    await provider.close()
    if cache:
        await cache.disconnect()
    await db_pool.disconnect()
    
    logger.info("API shutdown complete")


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    app = FastAPI(
        title="KeroSystems Scanner API",
        description="Professional token scanner API",
        version="1.0.0",
        lifespan=lifespan,
    )
    
    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # Configure appropriately for production
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Include routers
    app.include_router(health.router, tags=["Health"])
    app.include_router(scan.router, prefix="/v1", tags=["Scan"])
    
    return app


# Create app instance
app = create_app()


if __name__ == "__main__":
    import uvicorn
    
    settings = get_settings()
    uvicorn.run(
        "api.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )
