"""
Pump.fun Module Configuration.

Pydantic settings for the Pump.fun trend detection module.
"""

from functools import lru_cache
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class PumpfunSettings(BaseSettings):
    """Settings for the Pump.fun module."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="PUMPFUN_",
        case_sensitive=False,
        extra="ignore",
    )
    
    # ═══════════════════════════════════════════════════════════════════════════
    # FEATURE FLAGS
    # ═══════════════════════════════════════════════════════════════════════════
    
    # Master switch for the Pump.fun module
    # Env: PUMPFUN_ENABLED
    enabled: bool = False
    
    # ═══════════════════════════════════════════════════════════════════════════
    # DATABASE (separate DB for pumpfun - recommended for production)
    # ═══════════════════════════════════════════════════════════════════════════
    
    # Separate database URL for pumpfun (falls back to main DATABASE_URL if not set)
    # Env: PUMPFUN_DATABASE_URL
    database_url: Optional[str] = None
    
    # Connection pool settings
    db_min_connections: int = 2
    db_max_connections: int = 10
    
    # ═══════════════════════════════════════════════════════════════════════════
    # HELIUS WEBSOCKET
    # ═══════════════════════════════════════════════════════════════════════════
    
    # Helius API key (shared with main app or separate)
    helius_api_key: Optional[str] = None
    
    # WebSocket URL template
    helius_ws_url: str = "wss://mainnet.helius-rpc.com/?api-key={api_key}"
    
    # Birdeye WebSocket (testing: new token listings without Helius decode)
    # Env: PUMPFUN_USE_BIRDEYE_WEBSOCKET, PUMPFUN_BIRDEYE_API_KEY
    use_birdeye_websocket: bool = False
    birdeye_api_key: Optional[str] = None
    birdeye_ws_url: str = "wss://public-api.birdeye.so/socket/solana?x-api-key={api_key}"
    
    # Reconnection settings
    ws_reconnect_delay_seconds: int = 5
    ws_max_reconnect_attempts: int = 10
    ws_ping_interval_seconds: int = 30
    
    # ═══════════════════════════════════════════════════════════════════════════
    # EARLY BUYER TRACKING
    # ═══════════════════════════════════════════════════════════════════════════
    
    # How long to watch a new token for early buyers
    early_buyer_watch_window_seconds: int = 300  # 5 minutes
    
    # Maximum early buyers to track per token
    max_early_buyers_per_token: int = 25
    
    # Poll interval for fetching new transactions
    buyer_poll_interval_seconds: int = 10
    
    # Max tokens to poll per cycle (keeps cycle time bounded so watches can complete)
    max_tokens_per_poll_cycle: int = 25
    
    # ═══════════════════════════════════════════════════════════════════════════
    # SHORTLIST SCORING
    # ═══════════════════════════════════════════════════════════════════════════
    
    # Minimum score to be shortlisted for enrichment
    shortlist_threshold: int = 8
    
    # Scout wallet detection thresholds
    scout_threshold_24h: int = 8
    scout_threshold_7d: int = 30
    
    # Deployer spam threshold (deploys per 24h)
    deployer_spam_threshold: int = 10
    
    # ═══════════════════════════════════════════════════════════════════════════
    # HEURISTIC THRESHOLDS (all tunable via env vars)
    # ═══════════════════════════════════════════════════════════════════════════
    
    # --- Buyer Velocity Heuristic ---
    # Unique buyer count tiers (raised to filter bundle bots)
    buyer_tier1_count: int = 40       # >= this many unique buyers
    buyer_tier1_points: int = 2       # gives this many points
    buyer_tier2_count: int = 60       # >= this (higher tier)
    buyer_tier2_points: int = 4       # gives this many points
    
    # BURST velocity (buys in first 30 seconds) - this is what matters on pump.fun
    burst_window_seconds: int = 30    # window to measure burst
    burst_tier1_count: int = 15       # >= this many buys in window
    burst_tier1_points: int = 3
    burst_tier2_count: int = 30       # >= this many buys in window
    burst_tier2_points: int = 5
    
    # Legacy per-minute (less important now)
    velocity_tier1_per_min: float = 20.0  # raised from 8
    velocity_tier1_points: int = 1        # lowered - burst matters more
    velocity_tier2_per_min: float = 40.0  # raised from 12
    velocity_tier2_points: int = 2
    
    # --- Scout Overlap Heuristic ---
    scout_tier1_count: int = 2        # >= this many scouts bought
    scout_tier1_points: int = 5       # raised - scouts are gold
    scout_tier2_count: int = 4
    scout_tier2_points: int = 8       # raised - auto-shortlist territory
    
    # --- Deployer Reputation Heuristic ---
    deployer_spam_penalty: int = -5   # penalty for spam deployers
    deployer_whitelist_bonus: int = 3 # bonus for whitelisted deployers
    deployer_rug_history_penalty: int = -10  # dev sold 100% before = instant reject
    
    # --- Bundle Detection Heuristic (NEW) ---
    bundle_detected_penalty: int = -5  # identical buy amounts = bundled
    bundle_uniformity_threshold: float = 0.5  # >50% same amounts = bundle
    bundle_check_count: int = 20       # check first N buys for uniformity
    
    # --- Sybil Detector Heuristic ---
    sybil_penalty: int = -3           # penalty when sybil detected
    sybil_min_avg_sol: float = 0.02   # raised from 0.01 (dust filtering)
    sybil_buy_ratio_threshold: float = 2.5  # buys/unique_buyers ratio threshold
    
    # --- Bonding Curve Progress Heuristic (NEW) ---
    curve_progress_tier1_pct: float = 30.0   # >= 30% progress
    curve_progress_tier1_points: int = 2
    curve_progress_tier2_pct: float = 60.0   # >= 60% = heating up
    curve_progress_tier2_points: int = 4
    curve_progress_low_penalty: int = -1     # < 10% = too early/risky
    
    # --- Top Holder Concentration Heuristic (NEW) ---
    top_holders_count: int = 10              # check top N holders
    top_holders_warning_pct: float = 30.0    # > 30% = cabal warning
    top_holders_warning_penalty: int = -3
    top_holders_danger_pct: float = 50.0     # > 50% = rug likely
    top_holders_danger_penalty: int = -6
    
    # --- Name Quality Heuristic ---
    name_garbage_penalty: int = -2
    name_clean_bonus: int = 1
    name_max_length: int = 30
    symbol_max_length: int = 10
    
    # --- Metadata Quality Heuristic ---
    metadata_image_points: int = 1
    metadata_twitter_points: int = 1   # downgraded - easy to fake
    metadata_telegram_points: int = 1
    metadata_description_points: int = 1
    metadata_website_points: int = 2   # upgraded - harder to fake
    metadata_twitter_match_bonus: int = 2  # Twitter matches token name = legit
    metadata_twitter_mismatch_penalty: int = -1  # Twitter doesn't match = sus
    metadata_zero_effort_penalty: int = -2  # no image + no socials
    
    # ═══════════════════════════════════════════════════════════════════════════
    # BIRDEYE ENRICHMENT
    # ═══════════════════════════════════════════════════════════════════════════
    
    # Delay between enrichment calls (rate limiting)
    enrichment_delay_seconds: float = 0.5
    
    # Maximum concurrent enrichment tasks
    max_concurrent_enrichments: int = 3
    
    # ═══════════════════════════════════════════════════════════════════════════
    # EMBEDDING & CLUSTERING
    # ═══════════════════════════════════════════════════════════════════════════
    
    # Embedding model
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    
    # Minimum similarity to join existing cluster
    cluster_similarity_threshold: float = 0.78
    
    # Batch size for embedding generation
    embedding_batch_size: int = 32
    
    # ═══════════════════════════════════════════════════════════════════════════
    # ALERTING
    # ═══════════════════════════════════════════════════════════════════════════
    
    # Telegram channel for alerts (negative chat ID)
    alert_channel_id: Optional[int] = None
    
    # Minimum tokens in cluster to trigger cluster alert
    cluster_alert_min_tokens: int = 4
    
    # Minimum shortlisted tokens in cluster for alert
    cluster_alert_min_shortlisted: int = 2
    
    # Deduplication window (seconds)
    alert_dedup_window_seconds: int = 3600
    
    # Maximum alerts per hour (rate limiting)
    max_alerts_per_hour: int = 20
    
    # ═══════════════════════════════════════════════════════════════════════════
    # DATABASE
    # ═══════════════════════════════════════════════════════════════════════════
    
    # Cleanup: remove tokens older than this many days
    token_retention_days: int = 30
    
    # Cleanup: remove early buys older than this many days
    early_buy_retention_days: int = 7


@lru_cache
def get_pumpfun_settings() -> PumpfunSettings:
    """Get cached Pump.fun settings."""
    return PumpfunSettings()
