"""
Trading API entry point.

FastAPI app: health + Phase 2 trade (quote, buy, sell via Helius + Jupiter Lite).
Serves trading/web/ at / for the Kero Terminal web app.
"""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse

from trading.api.v1.deps import close_rpc
from trading.api.v1.routes import trade
from trading.core.config import get_trading_settings, get_web_root

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await close_rpc()


def create_app() -> FastAPI:
    """Create and configure Trading API app."""
    app = FastAPI(
        title="Kero Trading API",
        description="Wallet, trade, link Telegram, SPNL",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Health (for bot / load balancer)
    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "trading"}

    @app.get("/ready")
    async def ready():
        return {"status": "ready"}

    # Phase 2: trade routes (quote, buy, sell)
    app.include_router(trade.router, prefix="/api/v1")

    # Serve web app: trading/web/ at / (index.html at /)
    web_root = get_web_root()
    if web_root.exists() and (web_root / "index.html").exists():
        app.mount("/", StaticFiles(directory=str(web_root), html=True), name="web")
    else:
        @app.get("/")
        async def index():
            return JSONResponse(
                {"message": "Kero Trading API", "web": "Add index.html to trading/web/ (Phase 3)"}
            )

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn
    settings = get_trading_settings()
    uvicorn.run(
        "trading.api.main:app",
        host=settings.host,
        port=settings.port,
        reload=True,
    )
