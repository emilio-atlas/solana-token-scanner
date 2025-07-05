"""
Trading-specific configuration.

Uses same env as scanner where possible; trading-only vars here.
Phase 2: HELIUS (URL or API_KEY), BIRDEYE_API_KEY, ENCRYPTION_KEY, DATABASE_URL.
"""

import os
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _trading_root() -> Path:
    """Root of trading/ package (parent of core/)."""
    return Path(__file__).resolve().parent.parent


def _repo_root_env() -> Path:
    """Path to repo root .env (same file as scanner uses)."""
    return Path(__file__).resolve().parent.parent.parent / ".env"


# Helius mainnet base (scanner style)
HELIUS_MAINNET_BASE = "https://mainnet.helius-rpc.com"


def get_helius_rpc_url() -> Optional[str]:
    """
    Prefer HELIUS_HTTPS_URL (smart-goat style) if set; else build from HELIUS_API_KEY (scanner style).
    Reads from environment (no TRADING_ prefix) so same .env works for scanner and smart-goat.
    """
    url = os.environ.get("HELIUS_HTTPS_URL")
    if url:
        return url.strip()
    key = os.environ.get("HELIUS_API_KEY")
    if key:
        return f"{HELIUS_MAINNET_BASE}/?api-key={key.strip()}"
    return None


class TradingSettings(BaseSettings):
    """Trading API and web app settings. Loads from repo root .env (scanner's .env)."""

    model_config = SettingsConfigDict(
        env_file=_repo_root_env(),
        env_file_encoding="utf-8",
        env_prefix="TRADING_",
        case_sensitive=False,
        extra="ignore",
    )

    # Optional: separate DB for trading; if not set, use DATABASE_URL from env (no prefix)
    database_url: Optional[str] = Field(default=None, description="PostgreSQL for wallets/trades/links")

    # Birdeye (same as scanner); read without TRADING_ prefix via env fallback in code
    # birdeye_api_key is optional here; use get_birdeye_api_key() for scanner-shared key

    # Encryption key for wallet private keys at rest (Phase 2)
    encryption_key: Optional[str] = Field(default=None, description="Secret for encrypting wallet keys")

    # Public URL where Trading API + web is served (for Link to Telegram, Web App)
    api_public_url: Optional[str] = Field(default=None, description="e.g. https://trading.yoursite.com")

    # Host/port when running uvicorn (for dev)
    host: str = Field(default="0.0.0.0", description="Bind host")
    port: int = Field(default=8001, description="Bind port")

    # Jupiter / trading defaults
    default_slippage_bps: int = Field(default=300, description="Default slippage in bps (300 = 3%)")
    priority_fee_fallback_lamports: int = Field(default=100_000, description="Fallback priority fee if Helius estimate fails")


def get_database_url() -> Optional[str]:
    """Trading DB URL: TRADING_DATABASE_URL if set, else DATABASE_URL (scanner)."""
    return os.environ.get("TRADING_DATABASE_URL") or os.environ.get("DATABASE_URL")


def get_birdeye_api_key() -> Optional[str]:
    """Birdeye API key (same as scanner; no TRADING_ prefix)."""
    return os.environ.get("BIRDEYE_API_KEY")


def get_encryption_key() -> Optional[str]:
    """Encryption key for wallet keys; TRADING_ENCRYPTION_KEY or ENCRYPTION_KEY."""
    return os.environ.get("TRADING_ENCRYPTION_KEY") or os.environ.get("ENCRYPTION_KEY")


@lru_cache
def get_trading_settings() -> TradingSettings:
    """Cached trading settings."""
    return TradingSettings()


def get_web_root() -> Path:
    """Path to trading/web/ for serving static files."""
    return _trading_root() / "web"
