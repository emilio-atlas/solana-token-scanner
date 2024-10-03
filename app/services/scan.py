"""
Scan service - orchestrates token scanning.

This is the main entry point for scanning tokens.
Combines provider calls, scoring, caching, and history.

Extended for Ultimate PumpFun Scanner with:
- Token creation & age
- Dev wallet analysis
- First buyers tracking
- Sniper detection
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from app.models.responses import ScanResponse
from app.models.token import (
    DevAnalysis,
    DevHistory,
    PriceHistory,
    FirstBuyersSummary,
    SniperAnalysis,
    BondingCurveStatus,
    SmartMoneyAnalysis,
    TokenCreation,
    TokenHealth,
    TokenHolder,
)
from app.models.user import ScanHistory
from app.providers.base import TokenProvider
from app.providers.birdeye import BirdeyeProvider
from app.scoring.engine import ScoringEngine
from app.cache.redis import CacheClient
from app.database.connection import DatabasePool
from app.core.exceptions import RateLimitError
from app.services.scan_analysis import (
    calculate_top_10_excluding_lp,
    build_first_buyers_summary,
    build_sniper_analysis,
)

# Import trending service (optional)
try:
    from app.services.trending import TrendingService
except ImportError:
    TrendingService = None

# Import forensics service (optional)
try:
    from app.services.forensics import ForensicsService, ForensicsResult
    FORENSICS_AVAILABLE = True
except ImportError:
    FORENSICS_AVAILABLE = False
    ForensicsService = None
    ForensicsResult = None


logger = logging.getLogger(__name__)


class ScanService:
    """
    Main service for token scanning.
    
    Responsibilities:
    1. Rate limiting (prevent spam)
    2. Cache checking
    3. Data fetching from provider
    4. Score calculation
    5. History saving
    6. Cache updating
    7. Smart money tracking
    """

    def __init__(
        self,
        provider: TokenProvider,
        scoring_engine: ScoringEngine,
        cache: CacheClient,
        db_pool: DatabasePool,
        cooldown_seconds: int = 2,
        smart_money_service: "SmartMoneyService | None" = None,
        forensics_service: "ForensicsService | None" = None,
        trending_service: "TrendingService | None" = None,
    ):
        """
        Initialize scan service.
        
        Args:
            provider: Token data provider (Birdeye)
            scoring_engine: Scoring engine
            cache: Redis cache client
            db_pool: Database connection pool
            cooldown_seconds: Minimum seconds between same-token scans
            smart_money_service: Smart money tracking service
            forensics_service: Helius-based forensics for bundle/sniper detection
            trending_service: Trending tokens tracking service
        """
        self.provider = provider
        self.scoring = scoring_engine
        self.cache = cache
        self.db_pool = db_pool
        self.cooldown_seconds = cooldown_seconds
        self.smart_money = smart_money_service
        self.forensics = forensics_service
        self.trending = trending_service

    async def scan(
        self,
        chain: str,
        address: str,
        user_id: int | None = None,
        chat_id: int | None = None,
        quick: bool = False,
        force_fresh: bool = False,
    ) -> ScanResponse:
        """
        Scan a token and return analysis.
        
        When quick=True (per-group setting): fast first response (~3-5s).
        Skips: creation, first buyers, forensics, dev, holder SOL, smart money, health.
        Full data can be loaded on first Holders/First Buyers click.
        
        Args:
            chain: Blockchain identifier
            address: Token contract address
            user_id: Telegram user ID (optional, for history)
            chat_id: Telegram chat ID (optional, for history)
            quick: If True, skip heavy steps for faster first response
            force_fresh: If True, bypass cache and always fetch fresh data
            
        Returns:
            ScanResponse with token data and scores
        """
        cache_key = f"scan:{chain}:{address}"
        
        # Check cache first (if cache is available and not forcing fresh)
        if self.cache and not force_fresh:
            cached = await self.cache.get(cache_key)
            if cached:
                logger.info(f"Cache hit for {chain}:{address}")
                # Return cached response with flag
                cached["cached"] = True
                return ScanResponse(**cached)
            
            # Check rate limit (prevent hammering same token)
            rate_key = f"rate:{chain}:{address}"
            if await self.cache.exists(rate_key):
                logger.warning(f"Rate limit hit for {chain}:{address}")
                raise RateLimitError(f"Token was scanned {self.cooldown_seconds}s ago")
        
        # ═══════════════════════════════════════════════════════════════════════
        # PARALLEL API CALLS - Fetch core data (Solana: try meme detail first)
        # Solana: GET /defi/v3/token/meme/detail/single gives overview + market + meme_info
        # (creation_time, graduated_time, progress_percent, source, creator). EVM uses different endpoints.
        # ═══════════════════════════════════════════════════════════════════════
        logger.info(f"Fetching data for {chain}:{address} (parallel)")
        meme_info = None
        market_data_v3_task = None  # For rich market data from v3 endpoint
        
        # Fetch v3 market-data in parallel (includes holder count + unique wallet metrics)
        # Request 1m, 5m, and 1h timeframes for unique wallet change tracking
        if hasattr(self.provider, "get_token_market_data_v3"):
            market_data_v3_task = asyncio.create_task(
                self.provider.get_token_market_data_v3(chain, address, frames="1m,5m,1h")
            )
        
        if chain == "solana" and hasattr(self.provider, "get_token_meme_detail"):
            meme_result = await self.provider.get_token_meme_detail(chain, address)
            if meme_result is not None:
                overview, market, meme_info = meme_result
                # Meme endpoint doesn't return volume/buy/sell; supplement from token_overview
                gather_tasks = [
                    self.provider.get_token_security(chain, address),
                    self.provider.get_token_social(chain, address),
                ]
                if hasattr(self.provider, "get_token_market_supplement"):
                    gather_tasks.append(self.provider.get_token_market_supplement(chain, address))
                gather_results = await asyncio.gather(*gather_tasks, return_exceptions=False)
                security, social = gather_results[0], gather_results[1]
                supplement = gather_results[2] if len(gather_results) > 2 else {}
                if isinstance(supplement, dict) and supplement:
                    if supplement.get("volume_24h") is not None:
                        market.volume_24h = supplement["volume_24h"]
                    if supplement.get("buy_24h") is not None:
                        market.buy_24h = supplement["buy_24h"]
                    if supplement.get("sell_24h") is not None:
                        market.sell_24h = supplement["sell_24h"]
                    if supplement.get("price_change_24h") is not None:
                        market.price_change_24h = supplement["price_change_24h"]
                    if supplement.get("price_change_1h") is not None:
                        market.price_change_1h = supplement["price_change_1h"]
                    if supplement.get("unique_wallets_24h") is not None:
                        market.unique_wallets_24h = supplement["unique_wallets_24h"]
                logger.info(f"Core data from meme/detail/single (Solana)")
        if meme_info is None:
            if hasattr(self.provider, "get_token_overview_and_market"):
                (overview, market), security, social = await asyncio.gather(
                    self.provider.get_token_overview_and_market(chain, address),
                    self.provider.get_token_security(chain, address),
                    self.provider.get_token_social(chain, address),
                    return_exceptions=False,
                )
            else:
                overview, market, security, social = await asyncio.gather(
                    self.provider.get_token_overview(chain, address),
                    self.provider.get_token_market(chain, address),
                    self.provider.get_token_security(chain, address),
                    self.provider.get_token_social(chain, address),
                    return_exceptions=False,
                )
            logger.info(f"Core data fetched in parallel")
        
        # ═══════════════════════════════════════════════════════════════════════
        # HOLDERS (skipped in quick/initial mode — lazy load on first Holders click)
        # PumpFun tokens always have 1 billion supply
        # ═══════════════════════════════════════════════════════════════════════
        holders: list = []
        lp_addresses: list = []
        if not quick:
            total_supply = overview.total_supply if overview.total_supply else Decimal("1000000000")
            logger.info(f"[Scan] Total supply: {total_supply}")
            holders_result, lp_addresses = await asyncio.gather(
                self.provider.get_token_holders(chain, address, limit=30, total_supply=total_supply),
                self.provider.get_token_lp_addresses(chain, address),
            )
            # Handle tuple return (holders, total_count) or legacy list return
            if isinstance(holders_result, tuple):
                holders, holder_count = holders_result
            else:
                holders = holders_result
                holder_count = None
            
            if holders:
                top_10_pct = calculate_top_10_excluding_lp(holders, lp_addresses)
                if top_10_pct is not None and security:
                    security.top_10_holder_percentage = Decimal(str(top_10_pct))
            if holders and chain == "solana" and hasattr(self.provider, "get_wallet_sol_balance"):
                holders = await self._enrich_holders_sol_balance(holders, max_holders=20)
            
            # Get holder count and rich market data from v3 market-data endpoint
            if market_data_v3_task:
                try:
                    market_data_v3 = await market_data_v3_task
                    if isinstance(market_data_v3, dict):
                        # Extract holder count (most accurate source)
                        v3_holder_count = market_data_v3.get("holder")
                        if v3_holder_count is not None:
                            holder_count = int(v3_holder_count)
                            logger.info(f"[Holders] Got holder count from v3 market-data: {holder_count}")
                        
                        # Check for ATH fields in market-data response
                        ath_price_raw = market_data_v3.get("ath_price") or market_data_v3.get("all_time_high") or market_data_v3.get("ath")
                        ath_mc_raw = market_data_v3.get("ath_mc") or market_data_v3.get("all_time_high_mc") or market_data_v3.get("ath_market_cap")
                        if ath_price_raw is not None or ath_mc_raw is not None:
                            logger.info(f"[ATH] Found ATH in market-data: price={ath_price_raw}, mc={ath_mc_raw}")
                            # Store for use in price_history
                            if not hasattr(self, "_ath_from_market_data"):
                                self._ath_from_market_data = {}
                            self._ath_from_market_data[f"{chain}:{address}"] = {
                                "ath_price": ath_price_raw,
                                "ath_mc": ath_mc_raw,
                            }
                        
                        # Update market data with richer v3 data if available
                        if hasattr(self.provider, "_parse_market_v3"):
                            try:
                                market_v3 = self.provider._parse_market_v3(market_data_v3)
                                # Merge v3 market data (prefer v3 for price changes, volumes, etc.)
                                if market_v3.price_usd > 0:
                                    market.price_usd = market_v3.price_usd
                                if market_v3.price_change_1h is not None:
                                    market.price_change_1h = market_v3.price_change_1h
                                if market_v3.price_change_24h is not None:
                                    market.price_change_24h = market_v3.price_change_24h
                                if market_v3.volume_24h is not None:
                                    market.volume_24h = market_v3.volume_24h
                                if market_v3.buy_24h is not None:
                                    market.buy_24h = market_v3.buy_24h
                                if market_v3.sell_24h is not None:
                                    market.sell_24h = market_v3.sell_24h
                                if market_v3.unique_wallets_24h is not None:
                                    market.unique_wallets_24h = market_v3.unique_wallets_24h
                                # Copy unique wallet metrics for short-term tracking (always set if available, even if 0)
                                market.unique_wallets_1m = market_v3.unique_wallets_1m
                                market.unique_wallets_1m_change_percent = market_v3.unique_wallets_1m_change_percent
                                market.unique_wallets_5m = market_v3.unique_wallets_5m
                                market.unique_wallets_5m_change_percent = market_v3.unique_wallets_5m_change_percent
                                market.unique_wallets_1h = market_v3.unique_wallets_1h
                                market.unique_wallets_1h_change_percent = market_v3.unique_wallets_1h_change_percent
                                logger.info(f"[Market] Updated market data with v3 market-data endpoint - Unique wallets: 1m={market.unique_wallets_1m}, 5m={market.unique_wallets_5m}, 1h={market.unique_wallets_1h}")
                            except Exception as e:
                                logger.debug(f"[Market] Failed to parse v3 market data: {e}")
                        
                        # Fallback: parse unique wallet data directly from raw response if parsing failed
                        if market.unique_wallets_1m is None:
                            uw_1m_raw = market_data_v3.get("unique_wallet_1m")
                            uw_1m_change_raw = market_data_v3.get("unique_wallet_1m_change_percent")
                            if uw_1m_raw is not None:
                                market.unique_wallets_1m = int(uw_1m_raw)
                                if uw_1m_change_raw is not None:
                                    try:
                                        market.unique_wallets_1m_change_percent = Decimal(str(uw_1m_change_raw))
                                    except (ValueError, TypeError):
                                        pass
                                logger.info(f"[Market] Set unique_wallets_1m from raw data: {market.unique_wallets_1m}")
                        
                        if market.unique_wallets_5m is None:
                            uw_5m_raw = market_data_v3.get("unique_wallet_5m")
                            uw_5m_change_raw = market_data_v3.get("unique_wallet_5m_change_percent")
                            if uw_5m_raw is not None:
                                market.unique_wallets_5m = int(uw_5m_raw)
                                if uw_5m_change_raw is not None:
                                    try:
                                        market.unique_wallets_5m_change_percent = Decimal(str(uw_5m_change_raw))
                                    except (ValueError, TypeError):
                                        pass
                                logger.info(f"[Market] Set unique_wallets_5m from raw data: {market.unique_wallets_5m}")
                        
                        if market.unique_wallets_1h is None:
                            uw_1h_raw = market_data_v3.get("unique_wallet_1h")
                            uw_1h_change_raw = market_data_v3.get("unique_wallet_1h_change_percent")
                            if uw_1h_raw is not None:
                                market.unique_wallets_1h = int(uw_1h_raw)
                                if uw_1h_change_raw is not None:
                                    try:
                                        market.unique_wallets_1h_change_percent = Decimal(str(uw_1h_change_raw))
                                    except (ValueError, TypeError):
                                        pass
                                logger.info(f"[Market] Set unique_wallets_1h from raw data: {market.unique_wallets_1h}")
                except Exception as e:
                    logger.debug(f"[Market] Failed to get v3 market-data: {e}")
            
            # Fetch trade-data with frames for unique wallet and holder count tracking (1m, 5m, 1h)
            if hasattr(self.provider, "get_token_trade_data"):
                try:
                    trade_data = await self.provider.get_token_trade_data(chain, address, frames="1m,5m,1h")
                    if isinstance(trade_data, dict):
                        logger.info(f"[Trade-data] Received trade-data response with keys: {list(trade_data.keys())[:10]}")
                        
                        # Parse unique wallet data from trade-data (this endpoint has unique_wallet fields)
                        # Direct fields: unique_wallet_1m, unique_wallet_5m, unique_wallet_1h
                        uw_1m_raw = trade_data.get("unique_wallet_1m")
                        uw_1m_change_raw = trade_data.get("unique_wallet_1m_change_percent")
                        if uw_1m_raw is not None:
                            market.unique_wallets_1m = int(uw_1m_raw)
                            if uw_1m_change_raw is not None:
                                try:
                                    market.unique_wallets_1m_change_percent = Decimal(str(uw_1m_change_raw))
                                except (ValueError, TypeError):
                                    pass
                            logger.info(f"[Trade-data] Set unique_wallets_1m: {market.unique_wallets_1m} (change: {market.unique_wallets_1m_change_percent})")
                        
                        uw_5m_raw = trade_data.get("unique_wallet_5m")
                        uw_5m_change_raw = trade_data.get("unique_wallet_5m_change_percent")
                        if uw_5m_raw is not None:
                            market.unique_wallets_5m = int(uw_5m_raw)
                            if uw_5m_change_raw is not None:
                                try:
                                    market.unique_wallets_5m_change_percent = Decimal(str(uw_5m_change_raw))
                                except (ValueError, TypeError):
                                    pass
                            logger.info(f"[Trade-data] Set unique_wallets_5m: {market.unique_wallets_5m} (change: {market.unique_wallets_5m_change_percent})")
                        
                        uw_1h_raw = trade_data.get("unique_wallet_1h")
                        uw_1h_change_raw = trade_data.get("unique_wallet_1h_change_percent")
                        if uw_1h_raw is not None:
                            market.unique_wallets_1h = int(uw_1h_raw)
                            if uw_1h_change_raw is not None:
                                try:
                                    market.unique_wallets_1h_change_percent = Decimal(str(uw_1h_change_raw))
                                except (ValueError, TypeError):
                                    pass
                            logger.info(f"[Trade-data] Set unique_wallets_1h: {market.unique_wallets_1h} (change: {market.unique_wallets_1h_change_percent})")
                        
                        # Extract buy_5m for dead token detection (check both flat and nested structures)
                        buy_5m_raw = trade_data.get("buy_5m")
                        if buy_5m_raw is not None:
                            try:
                                market.buy_5m = int(buy_5m_raw)
                                logger.info(f"[Trade-data] Set buy_5m from flat structure: {market.buy_5m}")
                            except (ValueError, TypeError):
                                pass
                        
                        # Parse holder count data from trade-data response
                        # Response structure: { "holder_1m": count, "holder_1m_change_percent": change, ... }
                        # Or may be nested in frames: { "frames": { "1m": { "holder": count, "holder_change_percent": change }, ... } }
                        frames_data = trade_data.get("frames", {})
                        if frames_data:
                            # Nested structure: frames.1m.holder, frames.5m.holder, frames.1h.holder
                            # Also check for unique_wallet fields in nested structure
                            for frame_key, frame_data in frames_data.items():
                                if isinstance(frame_data, dict):
                                    # Parse unique wallet data from nested frames
                                    if frame_key == "1m":
                                        uw_val = frame_data.get("unique_wallet")
                                        uw_change = frame_data.get("unique_wallet_change_percent")
                                        if uw_val is not None and market.unique_wallets_1m is None:
                                            market.unique_wallets_1m = int(uw_val)
                                            if uw_change is not None:
                                                try:
                                                    market.unique_wallets_1m_change_percent = Decimal(str(uw_change))
                                                except (ValueError, TypeError):
                                                    pass
                                    elif frame_key == "5m":
                                        uw_val = frame_data.get("unique_wallet")
                                        uw_change = frame_data.get("unique_wallet_change_percent")
                                        if uw_val is not None and market.unique_wallets_5m is None:
                                            market.unique_wallets_5m = int(uw_val)
                                            if uw_change is not None:
                                                try:
                                                    market.unique_wallets_5m_change_percent = Decimal(str(uw_change))
                                                except (ValueError, TypeError):
                                                    pass
                                    elif frame_key == "1h":
                                        uw_val = frame_data.get("unique_wallet")
                                        uw_change = frame_data.get("unique_wallet_change_percent")
                                        if uw_val is not None and market.unique_wallets_1h is None:
                                            market.unique_wallets_1h = int(uw_val)
                                            if uw_change is not None:
                                                try:
                                                    market.unique_wallets_1h_change_percent = Decimal(str(uw_change))
                                                except (ValueError, TypeError):
                                                    pass
                                    
                                    # Parse holder count data from nested frames
                                    holder_count = frame_data.get("holder")
                                    holder_change = frame_data.get("holder_change_percent") or frame_data.get("holder_change")
                                    
                                    if frame_key == "1m" and holder_count is not None:
                                        market.holder_count_1m = int(holder_count)
                                        if holder_change is not None:
                                            try:
                                                market.holder_count_1m_change_percent = Decimal(str(holder_change))
                                            except (ValueError, TypeError):
                                                pass
                                    elif frame_key == "5m":
                                        if holder_count is not None:
                                            market.holder_count_5m = int(holder_count)
                                            if holder_change is not None:
                                                try:
                                                    market.holder_count_5m_change_percent = Decimal(str(holder_change))
                                                except (ValueError, TypeError):
                                                    pass
                                        # Also extract buy_5m from nested frames if not already set
                                        if market.buy_5m is None:
                                            buy_5m_frame = frame_data.get("buy")
                                            if buy_5m_frame is not None:
                                                try:
                                                    market.buy_5m = int(buy_5m_frame)
                                                    logger.info(f"[Trade-data] Set buy_5m from nested frames: {market.buy_5m}")
                                                except (ValueError, TypeError):
                                                    pass
                                    elif frame_key == "1h" and holder_count is not None:
                                        market.holder_count_1h = int(holder_count)
                                        if holder_change is not None:
                                            try:
                                                market.holder_count_1h_change_percent = Decimal(str(holder_change))
                                            except (ValueError, TypeError):
                                                pass
                        else:
                            # Flat structure: holder_1m, holder_5m (or holder_15m as fallback), holder_1h
                            holder_1m = trade_data.get("holder_1m")
                            holder_5m = trade_data.get("holder_5m") or trade_data.get("holder_15m")  # Try 5m first, fallback to 15m
                            holder_1h = trade_data.get("holder_1h")
                            
                            if holder_1m is not None:
                                market.holder_count_1m = int(holder_1m)
                                change_1m = trade_data.get("holder_1m_change_percent") or trade_data.get("holder_1m_change")
                                if change_1m is not None:
                                    try:
                                        market.holder_count_1m_change_percent = Decimal(str(change_1m))
                                    except (ValueError, TypeError):
                                        pass
                                logger.info(f"[Holders] Set holder_count_1m from raw data: {market.holder_count_1m}")
                            
                            if holder_5m is not None:
                                market.holder_count_5m = int(holder_5m)
                                change_5m = trade_data.get("holder_5m_change_percent") or trade_data.get("holder_15m_change_percent") or trade_data.get("holder_5m_change") or trade_data.get("holder_15m_change")
                                if change_5m is not None:
                                    try:
                                        market.holder_count_5m_change_percent = Decimal(str(change_5m))
                                    except (ValueError, TypeError):
                                        pass
                                logger.info(f"[Holders] Set holder_count_5m from raw data: {market.holder_count_5m}")
                            
                            if holder_1h is not None:
                                market.holder_count_1h = int(holder_1h)
                                change_1h = trade_data.get("holder_1h_change_percent") or trade_data.get("holder_1h_change")
                                if change_1h is not None:
                                    try:
                                        market.holder_count_1h_change_percent = Decimal(str(change_1h))
                                    except (ValueError, TypeError):
                                        pass
                                logger.info(f"[Holders] Set holder_count_1h from raw data: {market.holder_count_1h}")
                            
                            # Extract buy_5m from flat structure if not already set from nested frames
                            if market.buy_5m is None:
                                buy_5m_raw = trade_data.get("buy_5m")
                                if buy_5m_raw is not None:
                                    try:
                                        market.buy_5m = int(buy_5m_raw)
                                        logger.info(f"[Trade-data] Set buy_5m from flat structure: {market.buy_5m}")
                                    except (ValueError, TypeError):
                                        pass
                        
                        logger.info(f"[Holders] Updated holder counts from trade-data: 1m={market.holder_count_1m}, 5m={market.holder_count_5m}, 1h={market.holder_count_1h}, buy_5m={market.buy_5m}")
                except Exception as e:
                    logger.debug(f"[Holders] Failed to get trade-data holder counts: {e}")
            
            # Store total holder count in overview
            # Priority: 1) From v3 market-data, 2) From holders API, 3) From overview API, 4) Fallback to list length
            if holder_count is None and overview and overview.holder_count is not None:
                # Use holder count from overview endpoint if available
                holder_count = overview.holder_count
                logger.info(f"[Holders] Using holder count from overview: {holder_count}")
            
            if holder_count is not None and overview:
                overview.holder_count = holder_count
                logger.info(f"[Holders] Stored total holder count: {holder_count}")
            elif overview:
                logger.debug(f"[Holders] No total count available, using list length: {len(holders) if holders else 0}")
        
        # ═══════════════════════════════════════════════════════════════════════
        # PUMPFUN SCANNER EXTENSIONS (Solana only; skipped in quick mode)
        # ═══════════════════════════════════════════════════════════════════════
        
        creation = None
        token_age_seconds = None
        dev = None
        dev_history = None
        price_history = None
        first_buyers = []
        first_buyers_summary = None
        snipers = None
        bonding_curve = None
        smart_money = None
        health = None
        
        if not quick and isinstance(self.provider, BirdeyeProvider):
            # ═══════════════════════════════════════════════════════════════
            # PARALLEL BATCH 1: Creation + First Buyers + Forensics (independent)
            # ═══════════════════════════════════════════════════════════════
            logger.info(f"Fetching extended data (parallel batch 1)")
            
            async def safe_fetch(coro, name: str, default=None):
                """Wrapper to catch errors without failing entire batch."""
                try:
                    return await asyncio.wait_for(coro, timeout=8.0)
                except asyncio.TimeoutError:
                    logger.debug(f"{name} timed out")
                    return default
                except Exception as e:
                    logger.debug(f"{name} failed: {e}")
                    return default
            
            # Start forensics early if available (runs in parallel with everything)
            forensics_task = None
            if self.forensics:
                forensics_task = asyncio.create_task(
                    safe_fetch(
                        self.forensics.analyze_launch(
                            token_address=address,
                            creator_address=None,  # We'll update later if available
                            total_supply=overview.total_supply,
                        ),
                        "forensics",
                    )
                )
            
            # Creation: from meme_info (Solana PumpFun) or fetch via get_token_creation
            creation = None
            creation_task = None
            if meme_info is not None:
                creation = TokenCreation(
                    tx_hash=meme_info.creation_tx_hash or "",
                    block_time=datetime.fromtimestamp(meme_info.creation_time, tz=timezone.utc),
                    creator_address=meme_info.creator or "",
                    slot=meme_info.creation_slot,
                )
            else:
                creation_task = asyncio.create_task(
                    safe_fetch(
                        self.provider.get_token_creation(chain, address),
                        "creation",
                    )
                )
            creation_result = creation if creation is not None else await creation_task
            first_buyers_result = await safe_fetch(
                self.provider.get_first_buyers(
                    chain,
                    address,
                    limit=50,
                    creation=creation_result,
                    creation_future=creation_task,
                ),
                "first_buyers",
                default=[],
            )
            creation = creation_result
            first_buyers = first_buyers_result or []

            # Resolve creator: token_security > meme_info.creator > creation.creator_address
            creator_address = None
            if security and (getattr(security, "creator_address", None) or "").strip():
                creator_address = (security.creator_address or "").strip()
            elif meme_info and (meme_info.creator or "").strip():
                creator_address = (meme_info.creator or "").strip()
            elif creation and (creation.creator_address or "").strip():
                creator_address = creation.creator_address.strip()

            if creation and creation.block_time:
                now = datetime.now(timezone.utc)
                block_time = creation.block_time
                if block_time.tzinfo is None:
                    block_time = block_time.replace(tzinfo=timezone.utc)
                token_age_seconds = int((now - block_time).total_seconds())
            elif meme_info is not None:
                now = datetime.now(timezone.utc)
                token_age_seconds = int(now.timestamp() - meme_info.creation_time)
            
            # Dev analysis: prefer token_security (creatorAddress, creatorBalance, creatorPercentage) for Solana
            if creator_address:
                has_security_dev = (
                    security
                    and (security.creator_balance is not None or security.creator_percentage is not None)
                )
                if has_security_dev:
                    # Build dev from GET /defi/token_security — correct for Solana
                    tok_bal = (security.creator_balance or Decimal("0")) if security.creator_balance is not None else Decimal("0")
                    tok_pct = (security.creator_percentage or Decimal("0")) if security.creator_percentage is not None else Decimal("0")
                    sold_all = tok_bal == 0 or float(tok_pct) < 0.01
                    sol_bal = await safe_fetch(
                        self._get_native_sol_balance(creator_address),
                        "dev_sol_balance",
                    )
                    # Try to get initial percentage from security data (creatorPercentage might be initial)
                    # For PumpFun, creatorPercentage is typically the initial allocation
                    initial_pct = tok_pct  # Default to current if we can't determine initial
                    if security and security.creator_percentage is not None:
                        # creatorPercentage from token_security might be initial allocation
                        initial_pct = security.creator_percentage
                    
                    dev = DevAnalysis(
                        address=creator_address,
                        token_balance=tok_bal,
                        token_percentage=tok_pct,
                        initial_percentage=initial_pct if initial_pct != tok_pct or tok_pct > 0 else None,
                        sol_balance=Decimal(str(sol_bal)) if sol_bal is not None and sol_bal > 0 else None,
                        sold_all=sold_all,
                        is_active=True,
                    )
                    dev_history = await safe_fetch(
                        self.provider.get_dev_history(
                            chain=chain,
                            dev_address=creator_address,
                            current_token=address,
                        ),
                        "dev_history",
                    )
                else:
                    logger.info(f"Fetching dev data (creator={creator_address[:8]}...) — no security dev data, using balance API")
                    dev_result, dev_history_result = await asyncio.gather(
                        safe_fetch(
                            self._analyze_dev_wallet(
                                chain=chain,
                                token_address=address,
                                creator_address=creator_address,
                                total_supply=overview.total_supply,
                            ),
                            "dev_analysis",
                        ),
                        safe_fetch(
                            self.provider.get_dev_history(
                                chain=chain,
                                dev_address=creator_address,
                                current_token=address,
                            ),
                            "dev_history",
                        ),
                    )
                    dev = dev_result
                    dev_history = dev_history_result
            
            # Process first buyers
            if first_buyers:
                try:
                    first_buyers = await self._update_first_buyer_statuses(
                        chain=chain,
                        token_address=address,
                        first_buyers=first_buyers,
                        total_supply=overview.total_supply,
                    )
                except Exception as e:
                    logger.debug(f"First buyer status update skipped: {e}")
                # Fresh wallet: Birdeye first-funded (Solana) — wallet age < 24h = fresh
                try:
                    await self._update_fresh_wallet_from_first_funded(chain, first_buyers)
                except Exception as e:
                    logger.debug(f"Fresh wallet (first-funded) update skipped: {e}")
                first_buyers_summary = build_first_buyers_summary(first_buyers)
                
                # Set dev initial_percentage from first buyers if dev is in the list (before forensics)
                if dev and creator_address and overview.total_supply:
                    creator_lower = creator_address.lower()
                    for buyer in first_buyers:
                        if buyer.address and buyer.address.lower() == creator_lower:
                            # Found dev in first buyers - use their initial percentage
                            if buyer.initial_percentage is not None:
                                dev.initial_percentage = buyer.initial_percentage
                            elif buyer.amount_tokens and overview.total_supply > 0:
                                dev.initial_percentage = (buyer.amount_tokens / overview.total_supply) * 100
                            break
            
            # ═══════════════════════════════════════════════════════════════
            # HELIUS FORENSICS - Collect results (was running in parallel)
            # ═══════════════════════════════════════════════════════════════
            bundles = {}
            forensics_result = None
            
            if forensics_task:
                try:
                    forensics_result = await forensics_task
                    
                    if forensics_result:
                        # ═══════════════════════════════════════════════════════════════
                        # MERGE FORENSICS INTO FIRST BUYERS
                        # Update the Birdeye first_buyers with Helius sniper/fresh data
                        # ═══════════════════════════════════════════════════════════════
                        sniper_addrs = set(forensics_result.sniper_wallets)
                        fresh_addrs = set(forensics_result.fresh_wallets)
                        bundled_addrs = set(forensics_result.bundled_wallets)
                        
                        merged_count = 0
                        for fb in first_buyers:
                            if fb.address in sniper_addrs:
                                fb.is_block_zero = True
                                merged_count += 1
                            if fb.address in fresh_addrs:
                                fb.is_fresh_wallet = True
                        
                        logger.info(
                            f"[Forensics] Merged: {merged_count} snipers, "
                            f"{len(fresh_addrs)} fresh wallets into first_buyers"
                        )
                        
                        # Store bundle groups for display
                        bundles = forensics_result.bundle_groups
                        
                        # Build sniper analysis from UPDATED first_buyers (exclude creator from sniper count)
                        snipers = build_sniper_analysis(first_buyers, bundles, creator_address=creator_address)
                        
                        logger.info(
                            f"Forensics: {snipers.block_zero_count} snipers ({float(snipers.block_zero_percentage):.1f}%), "
                            f"{snipers.bundled_wallets} bundled ({float(snipers.bundled_percentage):.1f}%), "
                            f"{snipers.fresh_wallet_count} fresh ({float(snipers.fresh_wallet_percentage):.1f}%), "
                            f"insider: {snipers.insider_level}"
                        )
                        
                        # Rebuild first_buyers_summary with updated flags
                        first_buyers_summary = build_first_buyers_summary(first_buyers)
                        
                        # Calculate dev's initial percentage from first buyers if dev is in the list
                        if dev and creator_address and first_buyers and overview.total_supply:
                            creator_lower = creator_address.lower()
                            for buyer in first_buyers:
                                if buyer.address and buyer.address.lower() == creator_lower:
                                    # Found dev in first buyers - use their initial percentage
                                    if buyer.initial_percentage is not None:
                                        dev.initial_percentage = buyer.initial_percentage
                                    elif buyer.amount_tokens and overview.total_supply > 0:
                                        dev.initial_percentage = (buyer.amount_tokens / overview.total_supply) * 100
                                    break
                        
                        # If dev initial_percentage still not set, try to get from security creator_percentage
                        # (which might represent initial allocation for PumpFun tokens)
                        if dev and dev.initial_percentage is None and security and security.creator_percentage is not None:
                            dev.initial_percentage = security.creator_percentage
                        
                        # Use forensics dev data if available
                        if forensics_result.dev_sold_all:
                            if dev:
                                dev.sold_all = True
                                dev.token_percentage = Decimal("0")
                        elif forensics_result.dev_holding_percentage > 0:
                            if dev:
                                dev.token_percentage = Decimal(str(forensics_result.dev_holding_percentage))
                        
                except asyncio.TimeoutError:
                    logger.warning("Forensics timed out, using fallback")
                except Exception as e:
                    logger.warning(f"Forensics failed: {e}")
                
                # Build sniper analysis with bundle data (fallback or enhancement)
                if snipers is None:
                    snipers = build_sniper_analysis(first_buyers, bundles, creator_address=creator_address)
            
            # Build price history (Launch MC, ATH from OHLCV max high or Birdeye price stats)
            creation_ts = None
            if creation and creation.block_time:
                creation_ts = int(creation.block_time.timestamp())
            elif meme_info is not None and getattr(meme_info, "creation_time", None) is not None:
                creation_ts = int(meme_info.creation_time)
            price_history = await self._build_price_history(
                chain=chain,
                address=address,
                current_mc=market.market_cap,
                current_price=market.price_usd,
                creation_ts=creation_ts,
            )
            
            # Detect bonding curve status (from address suffix)
            bonding_curve = self._detect_bonding_curve(address)
            
            # Smart money tracking (optional)
            if self.smart_money:
                try:
                    smart_money = await asyncio.wait_for(
                        self.smart_money.analyze(
                            chain=chain,
                            token_address=address,
                            total_supply=overview.total_supply,
                        ),
                        timeout=3.0
                    )
                except (asyncio.TimeoutError, Exception) as e:
                    logger.debug(f"Smart money analysis skipped: {e}")
            
            # Check token health (optional, with timeout)
            try:
                health = await asyncio.wait_for(
                    self.provider.get_token_health(chain, address),
                    timeout=3.0
                )
            except (asyncio.TimeoutError, Exception) as e:
                logger.debug(f"Health check skipped: {e}")
        else:
            # Quick/initial scan: set age from meme_info so caption shows it
            if meme_info is not None:
                now = datetime.now(timezone.utc)
                token_age_seconds = int(now.timestamp() - meme_info.creation_time)
        
        # Calculate scores (with PumpFun extensions)
        scores = await self.scoring.calculate(
            overview=overview,
            market=market,
            security=security,
            holders=holders,
            social=social,
            dev=dev,
            snipers=snipers,
            first_buyers_summary=first_buyers_summary,
        )
        
        # Build response
        response = ScanResponse(
            # Core data
            overview=overview,
            market=market,
            security=security,
            holders=holders,
            social=social,
            # PumpFun extensions
            creation=creation,
            token_age_seconds=token_age_seconds,
            meme_info=meme_info,
            dev=dev,
            dev_history=dev_history,
            price_history=price_history,
            first_buyers=first_buyers[:20],  # Include top 20 for First 20 Buyers view
            first_buyers_summary=first_buyers_summary,
            snipers=snipers,
            bonding_curve=bonding_curve,
            smart_money=smart_money,
            health=health,
            # Scoring & metadata
            scores=scores,
            chain=chain,
            address=address,
            scanned_at=datetime.utcnow(),
            cached=False,
            quick_scan=quick,
        )
        
        # Cache the response (if cache is available)
        # Use short TTL (30 seconds) to ensure data stays fresh
        # Cache is cleared on bot startup, so restarts always get fresh data
        if self.cache and not force_fresh:
            await self.cache.set(
                cache_key,
                response.model_dump(mode="json"),
                ttl=30,  # 30 seconds - short TTL for fresh data
            )
            
            # Set rate limit key
            rate_key = f"rate:{chain}:{address}"
            await self.cache.set(rate_key, "1", ttl=self.cooldown_seconds)
        
        # Save to history (async, don't block response)
        if user_id is not None:
            await self._save_history(
                user_id=user_id,
                chat_id=chat_id or 0,
                chain=chain,
                address=address,
                token_name=overview.name,
                token_symbol=overview.symbol,
                overall_score=float(scores.overall_score),
                scores=scores.model_dump(mode="json"),
            )
        
        return response

    async def scan_fast(
        self,
        chain: str,
        address: str,
    ) -> ScanResponse:
        """
        Fast first paint: only token overview + market + security + social (~1–2s).
        Single Birdeye meme/detail or token_overview + supplement. No holders, snipers, forensics.
        Use for initial card; run full scan in background and update message when done.
        """
        logger.info(f"[Fast] Fetching market data for {chain}:{address}")
        meme_info = None
        if chain == "solana" and hasattr(self.provider, "get_token_meme_detail"):
            meme_result = await self.provider.get_token_meme_detail(chain, address)
            if meme_result is not None:
                overview, market, meme_info = meme_result
                gather_tasks = [
                    self.provider.get_token_security(chain, address),
                    self.provider.get_token_social(chain, address),
                ]
                if hasattr(self.provider, "get_token_market_supplement"):
                    gather_tasks.append(self.provider.get_token_market_supplement(chain, address))
                gather_results = await asyncio.gather(*gather_tasks, return_exceptions=False)
                security, social = gather_results[0], gather_results[1]
                supplement = gather_results[2] if len(gather_results) > 2 else {}
                if isinstance(supplement, dict) and supplement:
                    if supplement.get("volume_24h") is not None:
                        market.volume_24h = supplement["volume_24h"]
                    if supplement.get("buy_24h") is not None:
                        market.buy_24h = supplement["buy_24h"]
                    if supplement.get("sell_24h") is not None:
                        market.sell_24h = supplement["sell_24h"]
                    if supplement.get("price_change_24h") is not None:
                        market.price_change_24h = supplement["price_change_24h"]
                    if supplement.get("price_change_1h") is not None:
                        market.price_change_1h = supplement["price_change_1h"]
                    if supplement.get("unique_wallets_24h") is not None:
                        market.unique_wallets_24h = supplement["unique_wallets_24h"]
        if meme_info is None:
            if hasattr(self.provider, "get_token_overview_and_market"):
                (overview, market), security, social = await asyncio.gather(
                    self.provider.get_token_overview_and_market(chain, address),
                    self.provider.get_token_security(chain, address),
                    self.provider.get_token_social(chain, address),
                    return_exceptions=False,
                )
            else:
                overview, market, security, social = await asyncio.gather(
                    self.provider.get_token_overview(chain, address),
                    self.provider.get_token_market(chain, address),
                    self.provider.get_token_security(chain, address),
                    self.provider.get_token_social(chain, address),
                    return_exceptions=False,
                )
        token_age_seconds = None
        if meme_info is not None:
            now = datetime.now(timezone.utc)
            token_age_seconds = int(now.timestamp() - meme_info.creation_time)
        scores = await self.scoring.calculate(
            overview=overview,
            market=market,
            security=security,
            holders=[],
            social=social,
            dev=None,
            snipers=None,
            first_buyers_summary=None,
        )
        return ScanResponse(
            overview=overview,
            market=market,
            security=security,
            holders=[],
            social=social,
            creation=None,
            token_age_seconds=token_age_seconds,
            meme_info=meme_info,
            dev=None,
            dev_history=None,
            price_history=None,
            first_buyers=[],
            first_buyers_summary=None,
            snipers=None,
            bonding_curve=None,
            smart_money=None,
            health=None,
            scores=scores,
            chain=chain,
            address=address,
            scanned_at=datetime.utcnow(),
            cached=False,
            quick_scan=True,
        )

    async def _analyze_dev_wallet(
        self,
        chain: str,
        token_address: str,
        creator_address: str,
        total_supply: Decimal | None,
    ) -> DevAnalysis | None:
        """
        Analyze the dev/creator wallet.
        Uses Wallet - Tokens Balance v2 (POST) first for reliable live balance;
        falls back to v1 (GET) if v2 is unavailable.
        """
        if not creator_address or not isinstance(self.provider, BirdeyeProvider):
            return None
        
        try:
            # Prefer v2 token balance (POST /wallet/v2/token-balance) for reliable live balance
            token_balance: Decimal | None = None
            if hasattr(self.provider, "get_wallet_token_balance_v2"):
                token_balance = await self.provider.get_wallet_token_balance_v2(
                    chain=chain,
                    wallet=creator_address,
                    token_address=token_address,
                )
            if token_balance is None:
                token_balance = await self.provider.get_wallet_token_balance(
                    chain=chain,
                    wallet=creator_address,
                    token_address=token_address,
                )
            token_balance = token_balance or Decimal("0")
            
            # Calculate percentage
            token_percentage = Decimal("0")
            if total_supply and total_supply > 0:
                token_percentage = (token_balance / total_supply) * 100
            
            # Fetch SOL balance for dev (whale/sizing display)
            sol_bal = None
            try:
                sol_bal = await self._get_native_sol_balance(creator_address)
            except Exception:
                pass
            
            return DevAnalysis(
                address=creator_address,
                token_balance=token_balance,
                token_percentage=token_percentage,
                initial_percentage=None,  # Will be set later from first_buyers or security data
                sol_balance=Decimal(str(sol_bal)) if sol_bal is not None and sol_bal > 0 else None,
                sold_all=token_balance == 0,
                is_active=True,
            )
            
        except Exception as e:
            logger.warning(f"Failed to analyze dev wallet: {e}")
            return None

    async def _get_native_sol_balance(self, addr: str) -> float:
        """
        Get native SOL balance for a wallet (lamports -> SOL).
        Prefer Helius getBalance; Birdeye token_balance is WSOL and often 0.
        """
        try:
            if self.forensics and getattr(self.forensics, "helius", None):
                bal = await asyncio.wait_for(
                    self.forensics.helius.get_balance(addr),
                    timeout=3.0,
                )
                return float(bal)
            if hasattr(self.provider, "get_wallet_sol_balance"):
                return await asyncio.wait_for(
                    self.provider.get_wallet_sol_balance(addr),
                    timeout=3.0,
                )
        except Exception:
            pass
        return 0.0

    async def _enrich_holders_sol_balance(
        self, holders: list[TokenHolder], max_holders: int = 20
    ) -> list[TokenHolder]:
        """
        Fetch native SOL balance for each holder (for whale classification by wallet SOL).
        Limits to max_holders to avoid excessive API calls (Holders tab shows 20).
        """
        sem = asyncio.Semaphore(5)
        to_enrich = holders[:max_holders]

        async def get_sol(addr: str) -> float:
            async with sem:
                return await self._get_native_sol_balance(addr)

        tasks = [get_sol(h.address) for h in to_enrich]
        sol_balances = await asyncio.gather(*tasks)
        enriched = [
            h.model_copy(update={"sol_balance": sol_balances[i]})
            for i, h in enumerate(to_enrich)
        ]
        return enriched + holders[max_holders:]

    async def _update_first_buyer_statuses(
        self,
        chain: str,
        token_address: str,
        first_buyers: list,
        total_supply: Decimal | None,
    ) -> list:
        """Update first buyers with their current holdings AND PnL (parallel with timeout)."""
        # Normalize total_supply so we can always compute initial_percentage (for summary)
        if total_supply is None or total_supply == 0:
            total_supply = Decimal("1000000000")  # 1 billion default for PumpFun
            logger.info(f"[FirstBuyers] Using default supply: {total_supply}")
        else:
            logger.info(f"[FirstBuyers] total_supply = {total_supply}")

        # When not Birdeye we can't fetch current balance; still set initial_percentage for summary
        if not isinstance(self.provider, BirdeyeProvider):
            for b in first_buyers:
                if b.amount_tokens and b.amount_tokens > 0 and total_supply and total_supply > 0:
                    b.initial_percentage = (b.amount_tokens / total_supply) * 100
            return first_buyers
        
        updated_count = 0
        error_count = 0
        
        async def update_single_buyer(buyer):
            """Update a single buyer's status with 3s timeout."""
            nonlocal updated_count, error_count
            try:
                current_balance = await asyncio.wait_for(
                    self.provider.get_wallet_token_balance(
                        chain=chain,
                        wallet=buyer.address,
                        token_address=token_address,
                    ),
                    timeout=3.0  # 3 second timeout per call
                )
                
                buyer.current_balance = current_balance
                
                # Log first few for debugging
                if updated_count < 3:
                    logger.info(f"[FirstBuyers] {buyer.address[:8]}: balance={current_balance}, supply={total_supply}")
                
                # Calculate percentage
                if total_supply and total_supply > 0:
                    buyer.current_percentage = (current_balance / total_supply) * 100
                    # Set initial % from amount_tokens (initial buy size)
                    if buyer.amount_tokens and buyer.amount_tokens > 0:
                        buyer.initial_percentage = (buyer.amount_tokens / total_supply) * 100
                
                # Determine status
                if current_balance == 0:
                    buyer.status = "exit"
                elif buyer.amount_tokens and current_balance > buyer.amount_tokens:
                    buyer.status = "add"
                elif buyer.amount_tokens and current_balance < buyer.amount_tokens:
                    buyer.status = "partial"
                else:
                    buyer.status = "hold"
                
                updated_count += 1
                    
            except asyncio.TimeoutError:
                error_count += 1
                logger.debug(f"Timeout getting balance for {buyer.address[:8]}...")
            except Exception as e:
                error_count += 1
                logger.debug(f"Error getting balance for {buyer.address[:8]}: {e}")
        
        # Run all checks in parallel (limit to first 10 for speed; Holders tab shows "First 10 Buyers")
        buyers_to_check = first_buyers[:10]
        tasks = [update_single_buyer(buyer) for buyer in buyers_to_check]
        
        try:
            # Overall timeout of 15 seconds for all parallel calls
            await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), timeout=15.0)
        except asyncio.TimeoutError:
            logger.warning("First buyer status update timed out overall")
        
        # Set initial_percentage for all first buyers (from amount_tokens at buy)
        if total_supply and total_supply > 0:
            for b in first_buyers:
                if b.amount_tokens and b.amount_tokens > 0:
                    b.initial_percentage = (b.amount_tokens / total_supply) * 100
        
        logger.info(f"First buyer status update: {updated_count} updated, {error_count} errors")
        
        # ═══════════════════════════════════════════════════════════════
        # PNL & SOL BALANCE - Per-token PnL first (Birdeye list_wallet), then wallet-level for Smart Money
        # ═══════════════════════════════════════════════════════════════
        try:
            # 1) Per-token PnL (Birdeye /trader/v2/pnl/list_wallet) — up to 50 wallets in one call
            if hasattr(self.provider, "get_wallet_pnl_for_token") and chain.lower() in ("solana", "sol"):
                pnl_wallets_list = [b.address for b in first_buyers[:20]]
                if pnl_wallets_list:
                    try:
                        token_pnl = await asyncio.wait_for(
                            self.provider.get_wallet_pnl_for_token(chain, token_address, pnl_wallets_list),
                            timeout=10.0,
                        )
                        for buyer in first_buyers[:20]:
                            if buyer.address in token_pnl:
                                p = token_pnl[buyer.address]
                                buyer.pnl_realized_usd = p.get("realized_pnl_usd")
                                buyer.pnl_sold_usd = p.get("total_sell_amount")
                    except asyncio.TimeoutError:
                        logger.debug("[PnL/token] list_wallet timed out")
                    except Exception as e:
                        logger.debug(f"[PnL/token] list_wallet failed: {e}")

            # 2) Wallet-level PnL + SOL balance (for Smart Money / Whale; don't overwrite per-token realized)
            pnl_wallets = [
                b.address for b in first_buyers[:10]
                if b.status in ("hold", "add", "partial")
            ]
            if pnl_wallets:
                logger.info(f"[PnL] Fetching PnL for {len(pnl_wallets)} wallets...")
                pnl_data = await asyncio.wait_for(
                    self.provider.get_wallets_pnl_batch(pnl_wallets, duration="30d"),
                    timeout=10.0,
                )
                
                # Also fetch native SOL balances in parallel (Helius when available)
                async def get_sol_balance(wallet: str) -> tuple[str, float]:
                    bal = await self._get_native_sol_balance(wallet)
                    return (wallet, bal)
                
                sol_tasks = [get_sol_balance(w) for w in pnl_wallets]
                sol_results = await asyncio.wait_for(
                    asyncio.gather(*sol_tasks, return_exceptions=True),
                    timeout=10.0,
                )
                
                sol_balances = {}
                for result in sol_results:
                    if isinstance(result, tuple):
                        sol_balances[result[0]] = result[1]
                
                # Update buyers with PnL and SOL data
                smart_money_count = 0
                whale_count = 0
                
                for buyer in first_buyers[:10]:
                    # SOL balance
                    if buyer.address in sol_balances:
                        buyer.sol_balance = sol_balances[buyer.address]
                        if buyer.sol_balance and buyer.sol_balance >= 10:
                            buyer.is_whale = True
                            whale_count += 1
                    
                    # PnL data (wallet-level; don't overwrite per-token pnl_realized_usd)
                    if buyer.address in pnl_data:
                        pnl = pnl_data[buyer.address]
                        buyer.pnl_win_rate = pnl.get("win_rate", 0)
                        buyer.pnl_total_trades = pnl.get("total_trades", 0)
                        if buyer.pnl_realized_usd is None:
                            buyer.pnl_realized_usd = pnl.get("realized_profit_usd", 0)
                        buyer.pnl_realized_pct = pnl.get("realized_profit_pct", 0)
                        
                        # Flag as smart money if high win rate OR significant profits
                        if (buyer.pnl_win_rate and buyer.pnl_win_rate > 0.6 and 
                            buyer.pnl_total_trades and buyer.pnl_total_trades >= 5):
                            buyer.is_smart_money = True
                            smart_money_count += 1
                        elif (buyer.pnl_realized_usd and buyer.pnl_realized_usd > 1000):
                            buyer.is_smart_money = True
                            smart_money_count += 1
                
                if smart_money_count > 0:
                    logger.info(f"[SmartMoney] Found {smart_money_count} high-PnL wallets")
                if whale_count > 0:
                    logger.info(f"[Whales] Found {whale_count} wallets with 10+ SOL")
                    
        except asyncio.TimeoutError:
            logger.warning("[PnL] Fetch timed out")
        except Exception as e:
            logger.warning(f"[PnL] Fetch failed: {e}")
        
        return first_buyers

    async def _update_fresh_wallet_from_first_funded(
        self,
        chain: str,
        first_buyers: list,
    ) -> None:
        """
        Set is_fresh_wallet from Birdeye first-funded (Solana only).
        POST /wallet/v2/tx/first-funded for first 20 buyer addresses; wallet age < 24h = fresh.
        Forensics can still add/override fresh flags later.
        """
        if chain != "solana" or not first_buyers:
            return
        if not hasattr(self.provider, "get_wallets_first_funded"):
            return
        # First 20 buyers (same as "Top 20" / first 20 buyers display)
        addresses = [b.address for b in first_buyers[:20] if getattr(b, "address", None)]
        if not addresses:
            return
        try:
            data = await asyncio.wait_for(
                self.provider.get_wallets_first_funded(chain=chain, wallets=addresses),
                timeout=15.0,
            )
        except asyncio.TimeoutError:
            logger.debug("[Fresh] First-funded request timed out")
            return
        except Exception as e:
            logger.debug(f"[Fresh] First-funded failed: {e}")
            return
        if not data:
            return
        now_ts = datetime.now(timezone.utc).timestamp()
        fresh_threshold_seconds = 24 * 3600  # 24h
        fresh_count = 0
        for buyer in first_buyers[:20]:
            addr = getattr(buyer, "address", None)
            if not addr or addr not in data:
                continue
            entry = data.get(addr)
            if not isinstance(entry, dict):
                continue
            block_ts = entry.get("block_unix_time") or entry.get("blockUnixTime")
            if block_ts is None:
                continue
            try:
                first_ts = int(block_ts) if isinstance(block_ts, (int, float)) else None
            except (TypeError, ValueError):
                continue
            if first_ts is None:
                continue
            age_seconds = now_ts - first_ts
            if age_seconds < fresh_threshold_seconds:
                buyer.is_fresh_wallet = True
                fresh_count += 1
        if fresh_count > 0:
            logger.info(f"[Fresh] Birdeye first-funded: {fresh_count}/{min(20, len(first_buyers))} wallets < 24h old")

    async def _build_price_history(
        self,
        chain: str,
        address: str,
        current_mc: Decimal | None,
        current_price: Decimal | None = None,
        creation_ts: int | None = None,
    ) -> PriceHistory | None:
        """
        Build price history with launch MC and ATH.
        ATH: Priority 1) From Birdeye market-data endpoint if available
             2) From OHLCV (GET /defi/ohlcv) max "h" from all available history
             3) Fallback to price-stats high (7d/24h).
        """
        import time as time_module

        # Default PumpFun launch MC (placeholder; no Birdeye launch API)
        launch_mc = Decimal("4000") if address.endswith("pump") else None
        current_multiplier = (current_mc / launch_mc) if (launch_mc and current_mc and launch_mc > 0) else None

        ath_price = None
        ath_mc = None
        from_ath_percentage = None
        current = current_price if current_price is not None else None

        # Option 1: Check if we got ATH from market-data endpoint (most reliable)
        ath_cache_key = f"{chain}:{address}"
        if hasattr(self, "_ath_from_market_data") and ath_cache_key in self._ath_from_market_data:
            ath_data = self._ath_from_market_data[ath_cache_key]
            ath_price_raw = ath_data.get("ath_price")
            ath_mc_raw = ath_data.get("ath_mc")
            if ath_price_raw is not None:
                try:
                    ath_price = Decimal(str(ath_price_raw))
                    if ath_mc_raw is not None:
                        try:
                            ath_mc = Decimal(str(ath_mc_raw))
                        except (ValueError, TypeError):
                            pass
                    if ath_mc is None and current_mc and current and current > 0 and ath_price > 0:
                        # Calculate ATH MC from ATH price if MC not provided
                        ath_mc = ath_price * (current_mc / current)
                    if ath_price and current and current > 0:
                        from_ath_percentage = (current - ath_price) / ath_price * Decimal("100")
                    logger.info(f"[ATH] Using ATH from market-data: price={ath_price}, mc={ath_mc}")
                except (ValueError, TypeError) as e:
                    logger.debug(f"[ATH] Failed to parse ATH from market-data: {e}")

        # Option 2: ATH from OHLCV (try to get all available history)
        if ath_price is None and current is not None and current > 0:
            try:
                time_to = int(time_module.time())
                # Try to get OHLCV data - use longer timeframes for older tokens to get more history
                # Start with 1H candles (can cover more history), fallback to 15m for new tokens
                timeframe = "1H"  # Use 1H to get more historical coverage
                time_from = creation_ts if creation_ts else None
                
                # If no creation time, try to get as much history as possible
                # Birdeye OHLCV can go back quite far, so try without time_from for maximum coverage
                candles = []
                if time_from:
                    candles = await asyncio.wait_for(
                        self.provider.get_ohlcv_range(
                            chain=chain,
                            address=address,
                            time_from=time_from,
                            time_to=time_to,
                            timeframe=timeframe,
                        ),
                        timeout=5.0,
                    )
                else:
                    # Try to get OHLCV without time_from to get all available history
                    # Use get_ohlcv with a large limit instead
                    try:
                        candles = await asyncio.wait_for(
                            self.provider.get_ohlcv(chain, address, timeframe=timeframe, limit=1000),
                            timeout=5.0,
                        )
                    except Exception:
                        pass
                
                if candles:
                    # Find the highest price across all candles
                    highs = []
                    for c in candles:
                        h = c.get("h")
                        if h is not None:
                            try:
                                highs.append(float(h))
                            except (ValueError, TypeError):
                                pass
                    
                    if highs:
                        high = Decimal(str(max(highs)))
                        if high and high > 0:
                            ath_price = high
                            from_ath_percentage = (current - high) / high * Decimal("100")
                            # Improved ATH MC calculation: use the market cap at the time of ATH if available
                            # Otherwise, estimate using current supply ratio
                            if current_mc and current > 0:
                                # Try to find the market cap at ATH time from candles
                                ath_candle = None
                                for c in candles:
                                    if c.get("h") == max(highs):
                                        ath_candle = c
                                        break
                                
                                # If we have market cap data in the candle, use it
                                if ath_candle and ath_candle.get("mc"):
                                    try:
                                        ath_mc = Decimal(str(ath_candle["mc"]))
                                    except (ValueError, TypeError):
                                        ath_mc = high * (current_mc / current)
                                else:
                                    # Fallback: estimate using price ratio (assumes supply hasn't changed much)
                                    ath_mc = high * (current_mc / current)
                            logger.info(f"[ATH] Calculated from OHLCV: price={ath_price}, mc={ath_mc}")
            except (asyncio.TimeoutError, Exception) as e:
                logger.debug(f"ATH from OHLCV skipped: {e}")

        # Fallback: ATH from price-stats (7d/24h high)
        if ath_price is None:
            try:
                stats = await self.provider.get_price_stats(chain, address, timeframes="24h,7d")
                if stats and stats.get("high") is not None:
                    high = Decimal(str(stats["high"]))
                    current = current or Decimal(str(stats.get("price", 0) or 0))
                    if high and high > 0:
                        ath_price = high
                        from_ath_percentage = (current - high) / high * Decimal("100")
                        if current_mc and current and current > 0:
                            ath_mc = high * (current_mc / current)
            except Exception as e:
                logger.debug(f"ATH from price stats skipped: {e}")

        if ath_mc is None and current_mc is not None:
            ath_mc = current_mc
        if from_ath_percentage is None:
            from_ath_percentage = Decimal("0")

        return PriceHistory(
            launch_mc=launch_mc,
            current_multiplier=current_multiplier,
            ath_price=ath_price,
            ath_mc=ath_mc,
            ath_multiplier=(ath_mc / launch_mc) if (launch_mc and ath_mc and launch_mc > 0) else None,
            from_ath_percentage=from_ath_percentage,
        )

    def _detect_bonding_curve(self, address: str) -> BondingCurveStatus:
        """Detect if token is still on bonding curve or migrated."""
        # PumpFun addresses end with "pump"
        if address.endswith("pump"):
            return BondingCurveStatus(
                is_graduated=False,
                platform="pump",
            )
        else:
            # Assume migrated to Raydium if not pump address
            return BondingCurveStatus(
                is_graduated=True,
                platform="raydium",
            )

    async def _save_history(
        self,
        user_id: int,
        chat_id: int,
        chain: str,
        address: str,
        token_name: str,
        token_symbol: str,
        overall_score: float,
        scores: dict[str, Any],
    ) -> None:
        """Save scan to history table and update trending."""
        try:
            query = """
                INSERT INTO scan_history 
                (user_id, chat_id, chain, address, token_name, token_symbol, overall_score, scores)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            """
            # Serialize scores for JSONB (asyncpg expects str in some setups)
            scores_json = json.dumps(scores) if isinstance(scores, dict) else scores
            await self.db_pool.execute(
                query,
                user_id, chat_id, chain, address,
                token_name, token_symbol, overall_score,
                scores_json,
            )
            
            # Update trending tokens (non-blocking)
            if self.trending:
                try:
                    await self.trending.record_scan(
                        chain=chain,
                        address=address,
                        token_name=token_name,
                        token_symbol=token_symbol,
                        user_id=user_id,
                        chat_id=chat_id,
                    )
                except Exception as e:
                    logger.debug(f"Trending update failed (non-critical): {e}")
        except Exception as e:
            # Don't fail the scan if history save fails
            logger.error(f"Failed to save scan history: {e}")
