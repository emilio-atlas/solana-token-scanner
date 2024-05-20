"""
Configuration management using Pydantic Settings.

Validates all environment variables on startup.
Fails fast if required variables are missing.
"""

from functools import lru_cache
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ===================
    # REQUIRED
    # ===================

    telegram_bot_token: str = Field(
        ...,
        description="Telegram bot token from @BotFather",
    )

    birdeye_api_key: str = Field(
        ...,
        description="Birdeye API key for token data",
    )

    database_url: str = Field(
        ...,
        description="PostgreSQL connection string",
    )

    # ===================
    # FORENSICS PROVIDERS (Optional but recommended)
    # ===================

    helius_api_key: Optional[str] = Field(
        default=None,
        description="Helius API key for Solana RPC forensics (transaction history, wallet analysis)",
    )

    rapid_api_key: Optional[str] = Field(
        default=None,
        description="RapidAPI key for Twitter/social verification",
    )
    
    # Note: RugCheck API is public (no key needed) for LP lock queries

    # ===================
    # OPTIONAL
    # ===================

    redis_url: str = Field(
        default="redis://localhost:6379",
        description="Redis connection URL for caching",
    )

    log_level: str = Field(
        default="INFO",
        description="Logging level",
    )

    cache_ttl_static: int = Field(
        default=3600,
        description="Cache TTL for static data (metadata, security) in seconds",
    )

    cache_ttl_dynamic: int = Field(
        default=60,
        description="Cache TTL for dynamic data (price, volume) in seconds",
    )

    scan_cooldown_seconds: int = Field(
        default=2,
        description="Minimum seconds between scans of same token",
    )

    admin_telegram_ids: str = Field(
        default="",
        description="Comma-separated list of admin Telegram user IDs",
    )

    trading_webapp_url: Optional[str] = Field(
        default=None,
        description="URL for the Trading WebApp (for Buy/Sell button)",
    )

    # Web App URLs for bot menu links
    webapp_wallets_url: Optional[str] = Field(
        default=None,
        description="Web app URL for Wallets page (e.g., https://your-app.up.railway.app/wallets)",
    )
    webapp_automate_url: Optional[str] = Field(
        default=None,
        description="Web app URL for Automate page (e.g., https://your-app.up.railway.app/automate)",
    )
    webapp_trade_url: Optional[str] = Field(
        default=None,
        description="Web app URL for Trade page (e.g., https://your-app.up.railway.app/monitor)",
    )
    webapp_deploy_url: Optional[str] = Field(
        default=None,
        description="Web app URL for Deploy page (e.g., https://your-app.up.railway.app/deploy)",
    )
    webapp_api_url: Optional[str] = Field(
        default=None,
        description="Web app URL for API page (e.g., https://your-app.up.railway.app/premium-api)",
    )
    webapp_docs_url: Optional[str] = Field(
        default=None,
        description="Web app URL for Docs page (e.g., https://your-app.up.railway.app/docs)",
    )

    # Trading (in-group buy, link, /pnl) — optional
    trading_enabled: bool = Field(
        default=False,
        description="Enable trading handlers and Buy buttons (quick buy, /pnl)",
    )
    trading_api_url: Optional[str] = Field(
        default=None,
        description="Trading API base URL (e.g. http://127.0.0.1:8001) for bot to call",
    )
    
    wallet_encryption_key: str = Field(
        default="",
        description="Master key for encrypting wallet private keys (required for automatic trading). Generate with: python -c 'import secrets; print(secrets.token_urlsafe(32))'",
    )

    # ===================
    # COMPUTED PROPERTIES
    # ===================

    @property
    def admin_ids(self) -> list[int]:
        """Parse admin IDs from comma-separated string."""
        if not self.admin_telegram_ids:
            return []
        return [int(id.strip()) for id in self.admin_telegram_ids.split(",") if id.strip()]

    # ===================
    # VALIDATORS
    # ===================

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        """Ensure log level is valid."""
        valid_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper = v.upper()
        if upper not in valid_levels:
            raise ValueError(f"Invalid log level: {v}. Must be one of {valid_levels}")
        return upper

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        """Ensure database URL is PostgreSQL."""
        if not v.startswith("postgresql://") and not v.startswith("postgres://"):
            raise ValueError("DATABASE_URL must be a PostgreSQL connection string")
        return v


@lru_cache
def get_settings() -> Settings:
    """
    Get cached settings instance.
    
    Uses lru_cache to ensure settings are only loaded once.
    Raises ValidationError on startup if required vars are missing.
    """
    return Settings()
