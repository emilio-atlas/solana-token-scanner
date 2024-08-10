"""
Birdeye API provider implementation.

Birdeye is the primary data source for Solana tokens.
Also supports EVM chains (Ethereum, Base, etc.).

Extended for Ultimate PumpFun Scanner with:
- Token creation info
- Wallet balances
- Transaction history for first buyers/snipers
"""

import asyncio
import json
import logging
import time
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

import aiohttp
from tenacity import retry, stop_after_attempt, wait_exponential

from app.models.token import (
    TokenOverview,
    TokenMarket,
    TokenSecurity,
    TokenHolder,
    TokenSocial,
    TokenCreation,
    TokenHealth,
    MemeTokenInfo,
    FirstBuyer,
    DevHistory,
    DevToken,
)
from app.providers.base import TokenProvider
from app.core.exceptions import ProviderError, TokenNotFoundError


logger = logging.getLogger(__name__)


class BirdeyeProvider(TokenProvider):
    """
    Birdeye API implementation.
    
    Docs: https://docs.birdeye.so/
    
    Supported chains:
    - solana
    - ethereum
    - arbitrum
    - avalanche
    - bsc
    - optimism
    - polygon
    - base
    - zksync
    - sui
    """

    BASE_URL = "https://public-api.birdeye.so"
    
    SUPPORTED_CHAINS = [
        "solana",
        "ethereum",
        "arbitrum", 
        "avalanche",
        "bsc",
        "optimism",
        "polygon",
        "base",
        "zksync",
        "sui",
    ]

    # Limit concurrent requests so multiple groups scanning don't hammer the API
    MAX_CONCURRENT_REQUESTS = 5

    def __init__(self, api_key: str):
        """
        Initialize Birdeye provider.
        
        Args:
            api_key: Birdeye API key
        """
        self.api_key = api_key
        self._session: aiohttp.ClientSession | None = None
        self._request_semaphore = asyncio.Semaphore(self.MAX_CONCURRENT_REQUESTS)

    @property
    def supported_chains(self) -> list[str]:
        """Return supported blockchain identifiers."""
        return self.SUPPORTED_CHAINS

    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create aiohttp session."""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers={
                    "X-API-KEY": self.api_key,
                    "Accept": "application/json",
                }
            )
        return self._session

    async def close(self) -> None:
        """Close the HTTP session."""
        if self._session and not self._session.closed:
            await self._session.close()

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
    )
    async def _request(
        self,
        endpoint: str,
        chain: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Make a request to Birdeye API.
        
        Args:
            endpoint: API endpoint path
            chain: Blockchain for x-chain header
            params: Query parameters
            
        Returns:
            JSON response data
            
        Raises:
            ProviderError: Request failed
            TokenNotFoundError: Token not found
        """
        session = await self._get_session()
        url = f"{self.BASE_URL}{endpoint}"
        
        headers = {"x-chain": chain}
        
        logger.debug(f"Birdeye request: {url} chain={chain} params={params}")
        
        try:
            async with self._request_semaphore:
                async with session.get(url, params=params, headers=headers, timeout=aiohttp.ClientTimeout(total=10)) as response:
                    # Check content type before parsing JSON
                    content_type = response.headers.get('Content-Type', '')
                    if 'application/json' not in content_type:
                        logger.warning(f"Birdeye returned non-JSON response: {content_type}")
                        raise ProviderError(f"Birdeye API returned non-JSON response")
                    
                    data = await response.json()
                    
                    if response.status == 404:
                        raise TokenNotFoundError(f"Token not found on {chain}")
                    
                    if response.status == 429:
                        logger.warning("Birdeye rate limit (429) - will retry with backoff")
                        raise ProviderError("Birdeye rate limit (429)")
                    
                    if response.status != 200:
                        error_msg = data.get("message", "Unknown error")
                        raise ProviderError(f"Birdeye API error: {error_msg}")
                    
                    if not data.get("success", False):
                        raise ProviderError(f"Birdeye returned error: {data}")
                    
                    return data.get("data", {})
                
        except aiohttp.ContentTypeError as e:
            logger.warning(f"Birdeye returned invalid content type: {e}")
            raise ProviderError(f"Birdeye API returned invalid response")
        except aiohttp.ClientError as e:
            logger.error(f"Birdeye request failed: {e}")
            raise ProviderError(f"Failed to connect to Birdeye: {e}")
        except asyncio.TimeoutError:
            logger.warning(f"Birdeye request timed out: {endpoint}")
            raise ProviderError(f"Birdeye API request timed out")

    async def _request_post(
        self,
        endpoint: str,
        chain: str,
        json_body: dict[str, Any],
    ) -> Any:
        """
        Make a POST request to Birdeye API (e.g. wallet/v2/token-balance).
        Returns response data (same as _request).
        """
        session = await self._get_session()
        url = f"{self.BASE_URL}{endpoint}"
        headers = {"x-chain": chain, "Content-Type": "application/json"}
        logger.debug(f"Birdeye POST: {url} chain={chain} body_keys={list(json_body.keys())}")
        try:
            async with self._request_semaphore:
                async with session.post(url, json=json_body, headers=headers, timeout=aiohttp.ClientTimeout(total=10)) as response:
                    content_type = response.headers.get("Content-Type", "")
                    if "application/json" not in content_type:
                        logger.warning(f"Birdeye returned non-JSON response: {content_type}")
                        raise ProviderError("Birdeye API returned non-JSON response")
                    data = await response.json()
                    if response.status != 200:
                        error_msg = data.get("message", "Unknown error")
                        raise ProviderError(f"Birdeye API error: {error_msg}")
                    if not data.get("success", False):
                        raise ProviderError(f"Birdeye returned error: {data}")
                    return data.get("data")
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            logger.warning(f"Birdeye POST failed: {e}")
            raise ProviderError(f"Birdeye API request failed: {e}")

    async def get_token_overview(
        self, 
        chain: str, 
        address: str
    ) -> TokenOverview:
        """Fetch basic token information from Birdeye."""
        data = await self._request(
            "/defi/token_overview",
            chain=chain,
            params={"address": address},
        )
        return self._parse_overview(address, chain, data)

    async def get_token_market(
        self, 
        chain: str, 
        address: str
    ) -> TokenMarket:
        """Fetch market data from Birdeye."""
        data = await self._request(
            "/defi/token_overview",
            chain=chain,
            params={"address": address},
        )
        return self._parse_market(data)
    
    async def get_token_market_data_v3(
        self,
        chain: str,
        address: str,
        frames: str | None = None,
    ) -> dict[str, Any]:
        """
        Fetch market data from Birdeye v3 endpoint.
        
        This endpoint includes rich market data:
        - holder: Total holder count
        - unique_wallet_1m, unique_wallet_history_1m, unique_wallet_1m_change_percent
        - Price changes for multiple timeframes
        - Trade counts, buy/sell ratios, volumes
        
        Args:
            chain: Blockchain identifier
            address: Token address
            frames: Optional comma-separated timeframes (e.g., "1m,15m,1h")
                    Supports: 1m-1440m, 5s-3600s (multiples of 5s), 1h/2h/4h/8h/24h
                    Up to 8 intervals
        
        Response structure: {"data": {...}, "success": true}
        Returns the "data" dict with market data.
        """
        try:
            params = {"address": address}
            if frames:
                params["frames"] = frames
            
            response = await self._request(
                "/defi/v3/token/market-data",
                chain=chain,
                params=params,
            )
            # _request already extracts the "data" field, so response is the data dict
            if isinstance(response, dict):
                # Log unique wallet fields for debugging
                uw_1m = response.get("unique_wallet_1m")
                uw_5m = response.get("unique_wallet_5m")
                uw_1h = response.get("unique_wallet_1h")
                if uw_1m is not None or uw_5m is not None or uw_1h is not None:
                    logger.info(f"[Market-v3] Found unique wallet data: 1m={uw_1m}, 5m={uw_5m}, 1h={uw_1h}")
                return response
            return {}
        except Exception as e:
            logger.warning(f"Failed to get v3 market data: {e}")
            return {}

    def _parse_overview(self, address: str, chain: str, data: dict) -> TokenOverview:
        """Parse token_overview response into TokenOverview."""
        # Check for holder count in various possible field names
        holder_count = (
            data.get("holderCount") or
            data.get("holder_count") or
            data.get("holders") or
            data.get("totalHolders") or
            data.get("total_holders") or
            None
        )
        if holder_count is not None:
            try:
                holder_count = int(holder_count)
            except (ValueError, TypeError):
                holder_count = None
        
        return TokenOverview(
            address=address,
            chain=chain,
            name=data.get("name", "Unknown"),
            symbol=data.get("symbol", "???"),
            decimals=data.get("decimals", 9),
            logo_uri=data.get("logoURI"),
            total_supply=self._to_decimal(data.get("supply")),
            circulating_supply=self._to_decimal(data.get("circulatingSupply")),
            holder_count=holder_count,
        )

    def _parse_market(self, data: dict) -> TokenMarket:
        """Parse token_overview response into TokenMarket."""
        return TokenMarket(
            price_usd=self._to_decimal(data.get("price", 0)),
            price_change_24h=self._to_decimal(data.get("priceChange24hPercent")),
            price_change_1h=self._to_decimal(data.get("priceChange1hPercent")),
            market_cap=self._to_decimal(data.get("mc")),
            fully_diluted_valuation=self._to_decimal(data.get("fdv")),
            volume_24h=self._to_decimal(data.get("v24hUSD")),
            liquidity_usd=self._to_decimal(data.get("liquidity")),
            buy_24h=data.get("buy24h"),
            sell_24h=data.get("sell24h"),
            unique_wallets_24h=data.get("uniqueWallet24h"),
        )
    
    def _parse_market_v3(self, data: dict) -> TokenMarket:
        """
        Parse v3 market-data response into TokenMarket.
        
        The v3 endpoint provides richer data including:
        - holder count
        - unique wallet metrics for different timeframes
        - price changes for multiple intervals
        """
        # Extract price (current)
        price = self._to_decimal(data.get("price", 0))
        
        # Extract price changes (prefer 1h/24h if available, fallback to 1m/15m)
        price_change_1h = None
        price_change_24h = None
        
        # Check for 1h timeframe data
        if "price_change_1h_percent" in data:
            price_change_1h = self._to_decimal(data.get("price_change_1h_percent"))
        elif "price_change_1m_percent" in data:
            # Use 1m as approximation if 1h not available
            price_change_1h = self._to_decimal(data.get("price_change_1m_percent"))
        
        # Check for 24h timeframe data
        if "price_change_24h_percent" in data:
            price_change_24h = self._to_decimal(data.get("price_change_24h_percent"))
        
        # Market cap and FDV (may need to calculate from price * supply if not provided)
        market_cap = self._to_decimal(data.get("market_cap", 0))
        fdv = self._to_decimal(data.get("fdv", 0))
        
        # Volume (use 1h or 15m data if 24h not available)
        volume_24h = self._to_decimal(data.get("volume_24h_usd", 0))
        if volume_24h == 0:
            # Fallback to 15m volume * 96 (approximate 24h)
            volume_15m_usd = data.get("volume_15m_usd")
            if volume_15m_usd:
                volume_24h = self._to_decimal(volume_15m_usd) * Decimal("96")
        
        # Liquidity
        liquidity_usd = self._to_decimal(data.get("liquidity", 0))
        
        # Trading activity (use 1h or 15m data if 24h not available)
        buy_24h = data.get("buy_24h")
        sell_24h = data.get("sell_24h")
        if buy_24h is None:
            # Fallback: use 15m data * 96 (approximate)
            buy_15m = data.get("buy_15m")
            if buy_15m:
                buy_24h = int(buy_15m * 96)
        if sell_24h is None:
            sell_15m = data.get("sell_15m")
            if sell_15m:
                sell_24h = int(sell_15m * 96)
        
        # Unique wallets (use 1h or 15m if 24h not available)
        unique_wallets_24h = data.get("unique_wallet_24h")
        if unique_wallets_24h is None:
            # Fallback: use 1m or 15m data
            unique_wallets_1m = data.get("unique_wallet_1m")
            unique_wallets_15m = data.get("unique_wallet_15m")
            if unique_wallets_15m:
                unique_wallets_24h = unique_wallets_15m  # Approximate
            elif unique_wallets_1m:
                unique_wallets_24h = unique_wallets_1m  # Rough estimate
        
        # Extract unique wallet metrics for short-term tracking (1m, 5m, 1h)
        # API provides: unique_wallet_1m, unique_wallet_1m_change_percent, etc.
        unique_wallets_1m = data.get("unique_wallet_1m")
        unique_wallets_1m_change = None
        uw_1m_change_raw = data.get("unique_wallet_1m_change_percent")
        if uw_1m_change_raw is not None:
            try:
                unique_wallets_1m_change = self._to_decimal(uw_1m_change_raw)
            except Exception:
                pass
        
        unique_wallets_5m = data.get("unique_wallet_5m")
        unique_wallets_5m_change = None
        uw_5m_change_raw = data.get("unique_wallet_5m_change_percent")
        if uw_5m_change_raw is not None:
            try:
                unique_wallets_5m_change = self._to_decimal(uw_5m_change_raw)
            except Exception:
                pass
        
        unique_wallets_1h = data.get("unique_wallet_1h")
        unique_wallets_1h_change = None
        uw_1h_change_raw = data.get("unique_wallet_1h_change_percent")
        if uw_1h_change_raw is not None:
            try:
                unique_wallets_1h_change = self._to_decimal(uw_1h_change_raw)
            except Exception:
                pass
        
        return TokenMarket(
            price_usd=price,
            price_change_24h=price_change_24h,
            price_change_1h=price_change_1h,
            market_cap=market_cap if market_cap > 0 else None,
            fully_diluted_valuation=fdv if fdv > 0 else None,
            volume_24h=volume_24h if volume_24h > 0 else None,
            liquidity_usd=liquidity_usd if liquidity_usd > 0 else None,
            buy_24h=buy_24h,
            sell_24h=sell_24h,
            unique_wallets_24h=unique_wallets_24h,
            unique_wallets_1m=unique_wallets_1m,
            unique_wallets_1m_change_percent=unique_wallets_1m_change,
            unique_wallets_5m=unique_wallets_5m,
            unique_wallets_5m_change_percent=unique_wallets_5m_change,
            unique_wallets_1h=unique_wallets_1h,
            unique_wallets_1h_change_percent=unique_wallets_1h_change,
        )

    async def get_token_overview_and_market(
        self,
        chain: str,
        address: str,
    ) -> tuple[TokenOverview, TokenMarket]:
        """
        Fetch token overview and market in a single API call.
        Uses GET /defi/token_overview once; returns both models.
        Saves one Birdeye call per scan.
        """
        data = await self._request(
            "/defi/token_overview",
            chain=chain,
            params={"address": address},
        )
        overview = self._parse_overview(address, chain, data)
        market = self._parse_market(data)
        return overview, market

    async def get_token_metadata_for_ingest(
        self,
        chain: str,
        address: str,
    ) -> dict[str, Any] | None:
        """
        Fetch token metadata (description, logo, socials) in one API call.
        For use when ingesting from Birdeye WebSocket (no on-chain URI).
        Returns dict with keys: description, image_url, twitter, telegram, website, discord.
        Returns None on error or if token not found.
        """
        try:
            data = await self._request(
                "/defi/token_overview",
                chain=chain,
                params={"address": address},
            )
            extensions = data.get("extensions") or {}
            return {
                "description": (data.get("description") or "")[:2000] or None,
                "image_url": data.get("logoURI"),
                "twitter": extensions.get("twitter"),
                "telegram": extensions.get("telegram"),
                "website": extensions.get("website"),
                "discord": extensions.get("discord"),
            }
        except (ProviderError, TokenNotFoundError, Exception):
            return None

    async def get_token_creation_and_curve_for_ingest(
        self,
        chain: str,
        address: str,
    ) -> tuple[Optional[str], Optional[str]]:
        """
        Fetch creator and bonding curve address for a token (e.g. from Birdeye WebSocket).
        Used so the pipeline (buyer tracker, shortlist, scouts) can run.
        - Creator: from get_token_creation (owner/creator).
        - Curve: first LP/market from get_token_lp_addresses (pump.fun bonding curve).
        Returns (creator, curve_address); either may be None on error or if not found.
        """
        try:
            creation_task = self.get_token_creation(chain, address)
            lp_task = self.get_token_lp_addresses(chain, address)
            creation, lp_addresses = await asyncio.gather(creation_task, lp_task)
            creator = (creation.creator_address or "").strip() if creation else None
            curve_address = lp_addresses[0] if lp_addresses else None
            return (creator or None, curve_address)
        except Exception:
            return (None, None)

    async def get_token_meme_detail(
        self,
        chain: str,
        address: str,
    ) -> tuple[TokenOverview, TokenMarket, MemeTokenInfo] | None:
        """
        Fetch meme token detail for Solana (e.g. PumpFun).
        Uses GET /defi/v3/token/meme/detail/single — returns overview, market, and meme_info
        (creation_time, graduated_time, progress_percent, source, creator).
        EVM uses different endpoints; call this for Solana only.
        Returns None if token is not a meme token or on error (fallback to overview+market).
        """
        if chain != "solana":
            return None
        try:
            data = await self._request(
                "/defi/v3/token/meme/detail/single",
                chain=chain,
                params={"address": address},
            )
        except (ProviderError, TokenNotFoundError):
            return None
        # meme_info.source = Birdeye API designation (e.g. pump_dot_fun, bonkswap, meteora_dynamic_bonding_curve)
        meme_raw = data.get("meme_info")
        if not meme_raw or not isinstance(meme_raw, dict):
            return None
        # Parse overview from meme detail (different keys: logo_uri, total_supply, circulating_supply)
        addr = data.get("address") or address
        overview = TokenOverview(
            address=addr,
            chain=chain,
            name=data.get("name", "Unknown"),
            symbol=data.get("symbol", "???"),
            decimals=data.get("decimals", 9),
            logo_uri=data.get("logo_uri"),
            total_supply=self._to_decimal(data.get("total_supply")),
            circulating_supply=self._to_decimal(data.get("circulating_supply")),
        )
        market = TokenMarket(
            price_usd=self._to_decimal(data.get("price", 0)),
            price_change_24h=None,
            price_change_1h=None,
            market_cap=self._to_decimal(data.get("market_cap")),
            fully_diluted_valuation=self._to_decimal(data.get("fdv")),
            volume_24h=None,
            liquidity_usd=self._to_decimal(data.get("liquidity")),
            buy_24h=None,
            sell_24h=None,
            unique_wallets_24h=None,
        )
        created_at = meme_raw.get("created_at") or {}
        if isinstance(created_at, dict):
            creation_slot = created_at.get("slot")
            creation_tx_hash = created_at.get("tx_hash")
        else:
            creation_slot = None
            creation_tx_hash = None
        creation_time = meme_raw.get("creation_time")
        if creation_time is None and isinstance(created_at, dict):
            creation_time = created_at.get("block_time")
        if creation_time is None:
            return None
        # source: exact API value per Birdeye Supported meme sources (pump_dot_fun, bonkswap, etc.)
        meme_info = MemeTokenInfo(
            source=(meme_raw.get("source") or "unknown").strip(),
            creation_time=int(creation_time),
            creator=(meme_raw.get("creator") or "").strip() or None,
            graduated=bool(meme_raw.get("graduated", False)),
            graduated_time=meme_raw.get("graduated_time"),
            progress_percent=meme_raw.get("progress_percent"),
            creation_slot=creation_slot,
            creation_tx_hash=creation_tx_hash,
        )
        return overview, market, meme_info

    async def get_token_market_supplement(
        self,
        chain: str,
        address: str,
    ) -> dict[str, Any]:
        """
        Fetch volume, buy/sell, and price-change from token_overview.
        Used when market came from meme/detail (which doesn't return these).
        Returns dict with volume_24h, buy_24h, sell_24h, price_change_24h, price_change_1h, unique_wallets_24h.
        """
        try:
            data = await self._request(
                "/defi/token_overview",
                chain=chain,
                params={"address": address},
            )
            return {
                "volume_24h": self._to_decimal(data.get("v24hUSD")),
                "buy_24h": data.get("buy24h"),
                "sell_24h": data.get("sell24h"),
                "price_change_24h": self._to_decimal(data.get("priceChange24hPercent")),
                "price_change_1h": self._to_decimal(data.get("priceChange1hPercent")),
                "unique_wallets_24h": data.get("uniqueWallet24h"),
            }
        except Exception as e:
            logger.debug(f"Market supplement failed: {e}")
            return {}

    async def get_token_health(
        self,
        chain: str,
        address: str
    ) -> TokenHealth:
        """
        Check token health/status based on trading activity.
        
        Uses /defi/v3/token/trade-data/single to get:
        - Last trade time
        - Volume and liquidity
        - Active trading status
        
        Infers rugged/dead/abandoned status from metrics.
        
        Args:
            chain: Blockchain
            address: Token address
            
        Returns:
            TokenHealth with status indicators
        """
        try:
            data = await self._request(
                "/defi/v3/token/trade-data/single",
                chain=chain,
                params={"address": address},
            )
            
            # Extract key metrics
            last_trade_time = data.get("last_trade_unix_time", 0)
            liquidity = self._to_decimal(data.get("liquidity")) or Decimal("0")
            volume_24h = self._to_decimal(data.get("volume_24h_usd")) or Decimal("0")
            trades_24h = data.get("trade_24h", 0) or 0
            unique_wallets = data.get("unique_wallet_24h", 0) or 0
            
            # Calculate hours since last trade
            hours_since_trade = None
            if last_trade_time and last_trade_time > 0:
                hours_since_trade = (time.time() - last_trade_time) / 3600
            
            # Infer status flags
            is_active = True
            is_dead = False
            is_rugged = False
            is_abandoned = False
            status_message = None
            
            # Determine if this might be a PumpFun bonding curve token
            # PumpFun tokens on bonding curve don't have traditional LP
            # We check based on address pattern (ends in "pump")
            is_pumpfun = address.lower().endswith("pump")
            
            # Check for dead token (no activity) - applies to all chains
            if hours_since_trade and hours_since_trade > 48:
                # No trades in 48+ hours = dead
                is_dead = True
                is_active = False
                if hours_since_trade >= 168:  # 7+ days
                    status_message = "💀 DEAD - No trades in 7+ days"
                else:
                    days = hours_since_trade / 24
                    status_message = f"💀 DEAD - No trades in {days:.0f}d"
            
            elif hours_since_trade and hours_since_trade > 24:
                if volume_24h < 50:
                    is_dead = True
                    is_active = False
                    status_message = "💀 DEAD - No activity in 24h+"
            
            # Check for rugged - only for non-PumpFun tokens with LP
            # PumpFun bonding curve tokens can't be "rugged" in the traditional sense
            elif not is_pumpfun and liquidity < 100 and liquidity > 0:
                # Has some liquidity but very low = likely rugged
                is_rugged = True
                is_active = False
                status_message = "🚨 RUGGED - Liquidity pulled"
            
            # Check for abandoned (some activity but dying)
            elif hours_since_trade and hours_since_trade > 12:
                if trades_24h < 5:
                    is_abandoned = True
                    status_message = "👻 Low activity - Dying"
            
            # Check for very low activity warning
            elif trades_24h < 3 and unique_wallets < 2:
                status_message = "⚠️ Very low trading activity"
            
            return TokenHealth(
                last_trade_unix_time=last_trade_time if last_trade_time else None,
                last_trade_hours_ago=hours_since_trade,
                liquidity=liquidity,
                volume_24h=volume_24h,
                trades_24h=trades_24h,
                unique_wallets_24h=unique_wallets,
                is_active=is_active,
                is_dead=is_dead,
                is_rugged=is_rugged,
                is_abandoned=is_abandoned,
                status_message=status_message,
            )
            
        except Exception as e:
            logger.warning(f"Failed to get token health: {e}")
            # Return default healthy status on error
            return TokenHealth(
                is_active=True,
                status_message=None,
            )

    async def get_token_trade_data(
        self,
        chain: str,
        address: str,
        frames: str = "1m,15m,1h",
        ui_amount_mode: str = "scaled",
    ) -> dict[str, Any]:
        """
        Fetch trade data with multiple timeframes for holder count tracking.
        
        Uses GET /defi/v3/token/trade-data/single with frames parameter.
        Returns holder count data for different timeframes (1m, 15m, 1h).
        
        Args:
            chain: Blockchain identifier
            address: Token address
            frames: Comma-separated timeframes (e.g., "1m,15m,1h")
            ui_amount_mode: UI amount mode (scaled or raw) - Solana only
            
        Returns:
            Dict with trade data including holder counts per timeframe
        """
        try:
            params = {
                "address": address,
                "frames": frames,
            }
            if chain == "solana":
                params["ui_amount_mode"] = ui_amount_mode
            
            data = await self._request(
                "/defi/v3/token/trade-data/single",
                chain=chain,
                params=params,
            )
            
            return data if isinstance(data, dict) else {}
            
        except Exception as e:
            logger.warning(f"Failed to get trade data: {e}")
            return {}

    async def get_token_security(
        self, 
        chain: str, 
        address: str
    ) -> TokenSecurity:
        """Fetch security data from Birdeye."""
        try:
            data = await self._request(
                "/defi/token_security",
                chain=chain,
                params={"address": address},
            )
            
            # ═══════════════════════════════════════════════════════════════
            # BIRDEYE RESPONSE PARSING
            # Note: top10HolderPercent is returned as DECIMAL (0.52 = 52%)
            #       creatorPercentage is returned as DECIMAL (0.05 = 5%)
            # We convert to actual percentage (* 100)
            # ═══════════════════════════════════════════════════════════════
            
            # Parse top10 holder percentage (convert from decimal to %)
            top10_raw = data.get("top10HolderPercent") or data.get("top10UserPercent")
            top10_pct = None
            if top10_raw is not None:
                try:
                    top10_pct = Decimal(str(top10_raw)) * 100  # 0.52 -> 52%
                except:
                    top10_pct = None
            
            # Parse creator percentage (convert from decimal to %)
            creator_pct_raw = data.get("creatorPercentage")
            creator_pct = None
            if creator_pct_raw is not None:
                try:
                    creator_pct = Decimal(str(creator_pct_raw)) * 100  # 0.05 -> 5%
                except:
                    creator_pct = None
            
            # Solana response format
            if chain == "solana":
                return TokenSecurity(
                    mint_authority=None,  # Not directly provided
                    freeze_authority=data.get("freezeAuthority"),
                    is_mint_revoked=None,  # Check if mintable
                    is_freeze_revoked=data.get("freezeable") is False or data.get("freezeAuthority") is None,
                    creator_address=data.get("creatorAddress"),
                    creator_balance=self._to_decimal(data.get("creatorBalance")),
                    creator_percentage=creator_pct,
                    top_10_holder_percentage=top10_pct,
                    is_mutable=data.get("mutableMetadata"),
                    has_transfer_fee=data.get("transferFeeEnable"),
                )
            else:
                # EVM response format
                return TokenSecurity(
                    mint_authority=None,
                    freeze_authority=None,
                    is_mint_revoked=data.get("isMintable") == "0",
                    is_freeze_revoked=True,  # EVM doesn't have freeze
                    creator_address=data.get("creatorAddress"),
                    creator_balance=self._to_decimal(data.get("creatorBalance")),
                    creator_percentage=creator_pct,
                    top_10_holder_percentage=None,  # Not in EVM response
                    is_mutable=None,
                    has_transfer_fee=None,
                )
        except Exception as e:
            logger.warning(f"Failed to get security: {e}")
            # Return empty security object
            return TokenSecurity(
                creator_address=None,
            )

    async def get_token_lp_addresses(
        self,
        chain: str,
        address: str,
    ) -> list[str]:
        """
        Fetch LP/pool addresses for a token from Birdeye markets endpoint.
        
        These addresses should be EXCLUDED from holder concentration calculations.
        
        Returns:
            List of LP/pool addresses (market addresses where this token trades)
        """
        try:
            data = await self._request(
                "/defi/v2/markets",
                chain=chain,
                params={
                    "address": address,
                    "time_frame": "24h",
                    "sort_type": "desc",
                    "sort_by": "liquidity",
                    "limit": 10,  # Get top 10 markets
                },
            )
            
            lp_addresses = []
            items = data.get("items", []) if isinstance(data, dict) else []
            
            for item in items:
                # The "address" field is the LP/pool address
                market_address = item.get("address")
                if market_address:
                    lp_addresses.append(market_address)
                    
                    # Log for debugging
                    name = item.get("name", "Unknown")
                    liquidity = item.get("liquidity", 0)
                    logger.debug(f"[Markets] Found LP: {market_address[:8]}... ({name}, liq=${liquidity:,.0f})")
            
            if lp_addresses:
                logger.info(f"[Markets] Found {len(lp_addresses)} LP addresses for exclusion")
            
            return lp_addresses
            
        except Exception as e:
            logger.warning(f"Failed to get token markets/LP addresses: {e}")
            return []

    async def get_token_holders(
        self, 
        chain: str, 
        address: str,
        limit: int = 10,
        total_supply: Decimal | None = None
    ) -> tuple[list[TokenHolder], int | None]:
        """
        Fetch top token holders from Birdeye.
        
        NOTE: This endpoint only supports Solana.
        For EVM chains, returns empty list.
        
        Args:
            total_supply: If provided, percentages are calculated against this.
                         For PumpFun tokens, this is typically 1 billion.
        """
        # Holder endpoint only supports Solana
        if chain != "solana":
            logger.warning(f"Holder endpoint not supported for {chain}, returning empty")
            return []
        
        try:
            data = await self._request(
                "/defi/v3/token/holder",
                chain=chain,
                params={"address": address, "limit": limit},
            )
            
            holders = []
            items = data.get("items", []) if isinstance(data, dict) else []
            
            # Log all available keys in response for debugging
            if isinstance(data, dict):
                logger.info(f"[Holders] API response keys: {list(data.keys())}")
                # Log full response structure for debugging (first time)
                # Log response structure (excluding items array to avoid spam)
                response_meta = {k: str(type(v).__name__) + (f" (len={len(v)})" if isinstance(v, (list, dict)) else "") for k, v in data.items() if k != 'items'}
                logger.debug(f"[Holders] API response metadata: {response_meta}")
            
            # Extract total holder count from API response if available
            # Try multiple possible field names (checking common pagination/metadata fields)
            total_holders = (
                data.get("total") or 
                data.get("totalHolders") or 
                data.get("total_holders") or
                data.get("totalCount") or
                data.get("count") or
                data.get("holderCount") or
                data.get("totalItems") or
                data.get("total_items") or
                data.get("totalResults") or
                data.get("total_results") or
                None
            )
            if total_holders is not None:
                logger.info(f"[Holders] Total holders from API: {total_holders}")
            else:
                logger.warning(f"[Holders] No total count found in API response. Available keys: {list(data.keys()) if isinstance(data, dict) else 'not a dict'}. Using list length ({len(items)}) as fallback.")
            
            # Use total supply if provided, otherwise default to 1 billion (PumpFun standard)
            supply_for_pct = total_supply or Decimal("1000000000")
            logger.info(f"[Holders] Using supply {supply_for_pct} for percentage calculation")
            
            for item in items:
                balance = self._to_decimal(item.get("ui_amount", 0))
                
                # Calculate percentage against TOTAL SUPPLY (not sum of holders)
                pct = Decimal("0")
                if supply_for_pct > 0 and balance:
                    pct = (balance / supply_for_pct) * 100
                
                holders.append(TokenHolder(
                    address=item.get("owner", ""),
                    balance=balance or Decimal("0"),
                    percentage=pct,
                    is_contract=None,  # Not provided in v3
                    label=None,  # Not provided in v3
                ))
            
            # Log first few for debugging
            for i, h in enumerate(holders[:3]):
                logger.info(f"[Holders] #{i+1}: {h.address[:8]}... bal={h.balance}, pct={h.percentage:.2f}%")
            
            # Return holders list and total count
            total_count = int(total_holders) if total_holders is not None else None
            return holders, total_count
            
        except Exception as e:
            logger.warning(f"Failed to get holders: {e}")
            return [], None

    async def get_token_social(
        self, 
        chain: str, 
        address: str
    ) -> TokenSocial | None:
        """Fetch social data from token overview."""
        try:
            data = await self._request(
                "/defi/token_overview",
                chain=chain,
                params={"address": address},
            )
            
            extensions = data.get("extensions", {}) or {}
            
            return TokenSocial(
                website=extensions.get("website"),
                twitter=extensions.get("twitter"),
                telegram=extensions.get("telegram"),
                discord=extensions.get("discord"),
            )
        except Exception:
            return None

    @staticmethod
    def _to_decimal(value: Any) -> Decimal | None:
        """Safely convert value to Decimal."""
        if value is None:
            return None
        try:
            return Decimal(str(value))
        except Exception:
            return None

    @staticmethod
    def _to_float(value: Any) -> float:
        """Safely convert value to float (0 if None/invalid)."""
        if value is None:
            return 0.0
        try:
            return float(value)
        except Exception:
            return 0.0

    # ═══════════════════════════════════════════════════════════════════════════
    # OHLCV / CHART DATA
    # ═══════════════════════════════════════════════════════════════════════════

    async def get_ohlcv(
        self,
        chain: str,
        address: str,
        timeframe: str = "1m",
        limit: int = 20,
    ) -> list[dict]:
        """
        Fetch OHLCV candlestick data for chart display.
        
        Args:
            chain: Blockchain name
            address: Token address
            timeframe: Candle interval ("1m", "5m", "15m", "1H", etc.)
            limit: Number of candles to fetch (max 1000)
            
        Returns:
            List of OHLCV dicts with keys: o, h, l, c, v, unixTime
        """
        try:
            import time as time_module
            
            # Calculate time range (fetch last N candles)
            time_to = int(time_module.time())
            
            # Calculate time_from based on timeframe
            timeframe_seconds = {
                "1m": 60,
                "3m": 180,
                "5m": 300,
                "15m": 900,
                "30m": 1800,
                "1H": 3600,
                "2H": 7200,
                "4H": 14400,
                "1D": 86400,
                "1W": 604800,
            }
            
            seconds_per_candle = timeframe_seconds.get(timeframe, 60)
            time_from = time_to - (limit * seconds_per_candle)
            
            data = await self._request(
                "/defi/ohlcv",
                chain=chain,
                params={
                    "address": address,
                    "type": timeframe,
                    "time_from": time_from,
                    "time_to": time_to,
                    "currency": "usd",
                },
            )
            
            if not data:
                return []
            
            items = data.get("items", [])
            
            # Return last N candles
            if len(items) > limit:
                items = items[-limit:]
            
            # Log sample data for debugging
            if items:
                sample = items[-1]  # Last candle
                logger.info(f"[OHLCV] {len(items)} candles, last: o={sample.get('o')}, h={sample.get('h')}, l={sample.get('l')}, c={sample.get('c')}")
            
            return items
            
        except Exception as e:
            logger.warning(f"Failed to get OHLCV: {e}")
            return []

    async def get_ohlcv_range(
        self,
        chain: str,
        address: str,
        time_from: int,
        time_to: int,
        timeframe: str = "1H",
    ) -> list[dict]:
        """
        Fetch OHLCV candles for a time range (e.g. creation to now).
        Birdeye GET /defi/ohlcv — used for ATH: max candle "h" (high) = ATH price.
        Max 1000 items; use 1H or 1D for long ranges.
        """
        try:
            data = await self._request(
                "/defi/ohlcv",
                chain=chain,
                params={
                    "address": address,
                    "type": timeframe,
                    "time_from": time_from,
                    "time_to": time_to,
                    "currency": "usd",
                },
            )
            if not data:
                return []
            items = data.get("items", [])
            return items if isinstance(items, list) else []
        except Exception as e:
            logger.debug(f"OHLCV range failed for {address}: {e}")
            return []

    async def get_price_stats(
        self,
        chain: str,
        address: str,
        timeframes: str = "24h,7d",
    ) -> dict[str, Any] | None:
        """
        Fetch price stats (current price, high, low, % change) by timeframe.
        Birdeye GET /defi/v3/price/stats/single — used for ATH (use high from longest timeframe).

        Timeframes: 1m, 5m, 30m, 1h, 2h, 4h, 8h, 24h, 2d, 3d, 7d.
        Returns the best available stats (prefer 7d high as ATH proxy), or None on error.
        """
        try:
            data = await self._request(
                "/defi/v3/price/stats/single",
                chain=chain,
                params={
                    "address": address,
                    "list_timeframe": timeframes,
                },
            )
            if not data or not data.get("data"):
                return None
            # Response: data = [ { "address", "data": [ { "time_frame", "price", "high", "low", "price_change_percent" } ] } ]
            items = data["data"] if isinstance(data["data"], list) else []
            if not items:
                return None
            first = items[0]
            frames = first.get("data") or []
            if not frames:
                return None
            # Prefer longest timeframe for ATH (e.g. 7d); fallback to first
            order = ("7d", "3d", "2d", "24h", "8h", "4h", "2h", "1h", "30m", "5m", "1m")
            best = None
            for tf in order:
                for f in frames:
                    if f.get("time_frame") == tf and f.get("high") is not None:
                        best = f
                        break
                if best:
                    break
            if best is None:
                best = frames[0]
            return best
        except Exception as e:
            logger.debug(f"Price stats failed for {address}: {e}")
            return None

    # ═══════════════════════════════════════════════════════════════════════════
    # PUMPFUN SCANNER EXTENSIONS
    # ═══════════════════════════════════════════════════════════════════════════

    async def get_token_creation(
        self,
        chain: str,
        address: str
    ) -> TokenCreation | None:
        """
        Fetch token creation info from Birdeye.
        
        NOTE: This endpoint only supports Solana.
        
        Returns:
            TokenCreation with creator address and timestamp, or None
        """
        if chain != "solana":
            logger.debug(f"Token creation endpoint not supported for {chain}")
            return None
        
        try:
            data = await self._request(
                "/defi/token_creation_info",
                chain=chain,
                params={"address": address},
            )
            
            if not data:
                return None
            
            # Parse block time
            block_time = None
            if data.get("blockHumanTime"):
                try:
                    block_time = datetime.fromisoformat(
                        data["blockHumanTime"].replace("Z", "+00:00")
                    )
                except Exception:
                    pass
            elif data.get("blockUnixTime"):
                block_time = datetime.fromtimestamp(data["blockUnixTime"])
            
            if not block_time:
                block_time = datetime.utcnow()
            
            slot = data.get("slot") or data.get("blockNumber")
            
            # Birdeye returns "owner" (creator); try alternate keys for indexing quirks
            creator = (
                (data.get("owner") or "").strip()
                or (data.get("creator") or "").strip()
                or (data.get("deployer") or "").strip()
            )
            logger.debug(f"Token creation info: slot={slot}, block_time={block_time}, owner={creator[:16] if creator else 'empty'}...")
            
            return TokenCreation(
                tx_hash=data.get("txHash", ""),
                block_time=block_time,
                creator_address=creator,
                slot=slot,
            )
            
        except Exception as e:
            logger.warning(f"Failed to get token creation info: {e}")
            return None

    async def get_wallet_token_balance(
        self,
        chain: str,
        wallet: str,
        token_address: str,
    ) -> Decimal:
        """
        Get a wallet's balance for a specific token.
        
        NOTE: This endpoint only supports Solana.
        
        Returns:
            Token balance (0 if not found or error)
        """
        if chain != "solana":
            return Decimal("0")
        
        try:
            data = await self._request(
                "/v1/wallet/token_balance",
                chain=chain,
                params={
                    "wallet": wallet,
                    "token_address": token_address,
                },
            )
            
            # Debug log the raw response
            logger.debug(f"[WalletBalance] {wallet[:8]}: raw={data}")
            
            # Try different field names that Birdeye might use
            balance = data.get("uiAmount") or data.get("balance") or data.get("amount") or 0
            result = self._to_decimal(balance) or Decimal("0")
            
            return result
            
        except Exception as e:
            logger.debug(f"Failed to get wallet token balance: {e}")
            return Decimal("0")

    async def get_wallet_token_balance_v2(
        self,
        chain: str,
        wallet: str,
        token_address: str,
    ) -> Decimal | None:
        """
        Get a wallet's balance for a specific token via Wallet - Tokens Balance (v2).
        POST /wallet/v2/token-balance — more reliable for new tokens than v1.
        Returns None on error so caller can fall back to v1.
        """
        if chain != "solana":
            return None
        # Try schema from examples first (wallet + token_addresses); fallback to required "wallets" + "token_address"
        for body in (
            {"wallet": wallet, "token_addresses": [token_address]},
            {"wallets": [wallet], "token_address": token_address},
        ):
            try:
                data = await self._request_post(
                    "/wallet/v2/token-balance",
                    chain=chain,
                    json_body=body,
                )
                if not data or not isinstance(data, list) or len(data) == 0:
                    logger.debug(f"[WalletBalanceV2] {wallet[:8]}: no data for token")
                    return Decimal("0")
                item = data[0]
                balance = item.get("amount") or item.get("balance") or 0
                result = self._to_decimal(balance) or Decimal("0")
                logger.debug(f"[WalletBalanceV2] {wallet[:8]}: amount={result}")
                return result
            except Exception as e:
                logger.debug(f"Wallet v2 token balance (body={list(body.keys())}) failed: {e}")
                continue
        return None

    async def get_wallets_first_funded(
        self,
        chain: str,
        wallets: list[str],
    ) -> dict[str, dict]:
        """
        Get first-funded tx time for up to 50 wallets (Solana only).
        POST /wallet/v2/tx/first-funded — used for "fresh wallet" detection:
        wallet age = (now - block_unix_time); fresh if age < 24h.
        Returns dict wallet_address -> {block_unix_time, tx_hash, ...} or {} on error.
        """
        if chain != "solana" or not wallets:
            return {}
        wallets = [w.strip() for w in wallets if w and w.strip()][:50]
        if not wallets:
            return {}
        try:
            data = await self._request_post(
                "/wallet/v2/tx/first-funded",
                chain=chain,
                json_body={"wallets": wallets},
            )
            if not data or not isinstance(data, dict):
                return {}
            return data
        except Exception as e:
            logger.debug(f"First-funded request failed: {e}")
            return {}

    async def get_token_transactions(
        self,
        chain: str,
        address: str,
        limit: int = 100,
        tx_type: str = "swap",
    ) -> list[dict[str, Any]]:
        """
        Fetch token transactions using V3 endpoint.
        
        Uses /defi/v3/token/txs which supports tx_type filtering.
        
        Args:
            chain: Blockchain
            address: Token address
            limit: Max transactions to fetch (max 100)
            tx_type: Transaction type - swap, buy, sell, add, remove, all
            
        Returns:
            List of transaction dicts (newest first from API)
        """
        try:
            data = await self._request(
                "/defi/v3/token/txs",
                chain=chain,
                params={
                    "address": address,
                    "limit": min(limit, 100),
                    "tx_type": tx_type,
                    "sort_by": "block_unix_time",
                    "sort_type": "desc",  # V3 only supports desc
                },
            )
            
            return data.get("items", []) if isinstance(data, dict) else []
            
        except Exception as e:
            logger.warning(f"Failed to get token transactions: {e}")
            return []

    async def get_token_txs_chronological(
        self,
        chain: str,
        address: str,
        limit: int = 50,
        offset: int = 0,
        ui_amount_mode: str = "scaled",
    ) -> list[dict[str, Any]]:
        """
        Fetch token transactions in chronological order (oldest first) for genesis/first-buyer analysis.
        
        Uses GET /defi/txs/token with sort_type=asc and tx_type=swap so we get the
        earliest swaps first, matching GMGN-style "First Buyers" (excludes Add Liquidity/Mint).
        
        Args:
            chain: Blockchain (x-chain header)
            address: Token address
            limit: Max items (1-50 per request)
            offset: Pagination offset (0-9999, offset+limit <= 10000)
            ui_amount_mode: raw | scaled (Solana only; ignored on EVM)
            
        Returns:
            List of transaction dicts (oldest first). Each item has owner, to, from,
            blockUnixTime, txHash, txType, side, etc.
        """
        try:
            params = {
                "address": address,
                "tx_type": "swap",
                "sort_type": "asc",
                "limit": min(max(1, limit), 50),
                "offset": min(max(0, offset), 9999),
            }
            if chain == "solana":
                params["ui_amount_mode"] = ui_amount_mode
            data = await self._request(
                "/defi/txs/token",
                chain=chain,
                params=params,
            )
            items = data.get("items", []) if isinstance(data, dict) else []
            return items
        except Exception as e:
            logger.warning(f"Failed to get token txs chronological: {e}")
            return []

    async def get_token_txs_recent(
        self,
        chain: str,
        address: str,
        limit: int = 200,
        ui_amount_mode: str = "scaled",
    ) -> list[dict[str, Any]]:
        """
        Fetch most recent token transactions (newest first from API) for 1s chart reconstruction.
        Returns list sorted by blockUnixTime asc (oldest first) for micro_chart.
        Paginates to get up to `limit` txs (max 200 for speed).
        """
        try:
            all_items: list[dict[str, Any]] = []
            offset = 0
            page_limit = 50
            while len(all_items) < min(limit, 200):
                params = {
                    "address": address,
                    "tx_type": "swap",
                    "sort_type": "desc",
                    "limit": page_limit,
                    "offset": offset,
                }
                if chain == "solana":
                    params["ui_amount_mode"] = ui_amount_mode
                data = await self._request("/defi/txs/token", chain=chain, params=params)
                items = data.get("items", []) if isinstance(data, dict) else []
                if not items:
                    break
                all_items.extend(items)
                if len(items) < page_limit:
                    break
                offset += page_limit
                if offset >= 10000:
                    break
            # Sort asc by time for 1s bucket building
            all_items.sort(key=lambda t: (t.get("blockUnixTime") or t.get("block_unix_time") or 0))
            return all_items[:limit]
        except Exception as e:
            logger.warning(f"Failed to get token txs recent: {e}")
            return []

    async def get_first_buyers(
        self,
        chain: str,
        address: str,
        limit: int = 50,
        creation: TokenCreation | None = None,
        creation_future: asyncio.Task | None = None,
    ) -> list[FirstBuyer]:
        """
        Analyze first (genesis) buyers of a token, matching GMGN-style "First Buyers".
        
        Uses GET /defi/txs/token with sort_type=asc and tx_type=swap so we get the
        oldest swaps first (genesis buyers). Excludes Add Liquidity/Mint; validates
        blockUnixTime against token_creation_info; secondary sort by tx_hash for
        consistent order when timestamps tie.
        
        Args:
            chain: Blockchain (x-chain header)
            address: Token address
            limit: Number of first buyers to analyze
            creation: Optional TokenCreation (avoids duplicate API call)
            creation_future: Optional asyncio.Task for get_token_creation (await when needed; keeps parallel with scan)
            
        Returns:
            List of FirstBuyer objects (oldest first)
        """
        if creation is None and creation_future is not None:
            creation = await creation_future
        elif creation is None:
            creation = await self.get_token_creation(chain, address)
        creation_slot = creation.slot if creation else None
        creation_time = creation.block_time.timestamp() if creation and creation.block_time else None
        logger.info(f"First buyers: creation_slot={creation_slot}, creation_time={creation_time}")

        # Fetch chronological swaps (oldest first) via GET /defi/txs/token
        all_items: list[dict[str, Any]] = []
        offset = 0
        page_limit = 50
        while len(all_items) < 200:  # cap total fetches
            page = await self.get_token_txs_chronological(
                chain=chain,
                address=address,
                limit=page_limit,
                offset=offset,
            )
            if not page:
                break
            all_items.extend(page)
            if len(page) < page_limit:
                break
            offset += page_limit
            if offset + page_limit > 10000:
                break

        if not all_items:
            return []

        # Normalize field names: GET /defi/txs/token uses camelCase (blockUnixTime, txHash, uiAmount)
        # Secondary sort by blockUnixTime then tx_hash for consistent order
        def sort_key(tx: dict) -> tuple[int | float, str]:
            t = tx.get("block_unix_time") or tx.get("blockUnixTime") or 0
            h = tx.get("tx_hash") or tx.get("txHash") or ""
            return (t, h)

        all_items.sort(key=sort_key)

        # Derive creation_time/slot from the first buy in this list (same endpoint = correct sniper reference)
        # The first swap (side=buy, to=token) is the creation buy; use it when creation is missing
        if creation_time is None or creation_slot is None:
            for tx in all_items:
                if (tx.get("side") or "").lower() != "buy":
                    continue
                to_t = tx.get("to") or {}
                if (to_t.get("address") or "").strip().lower() != address.lower():
                    continue
                if creation_time is None:
                    bt = tx.get("block_unix_time") or tx.get("blockUnixTime")
                    if bt is not None:
                        creation_time = int(bt) if isinstance(bt, (int, float)) else None
                if creation_slot is None:
                    slot = tx.get("slot") or tx.get("blockNumber") or tx.get("block_number")
                    if slot is not None:
                        creation_slot = int(slot) if isinstance(slot, (int, float)) else None
                break
            logger.info(f"First buyers: creation from first tx -> creation_time={creation_time}, creation_slot={creation_slot}")

        first_buyers: list[FirstBuyer] = []
        seen_wallets: set[str] = set()

        for tx in all_items:
            owner = tx.get("owner", "")
            if not owner or owner in seen_wallets:
                continue

            # GET /defi/txs/token: "to" = what they received, "from" = what they spent
            to_token = tx.get("to", {})
            from_token = tx.get("from", {})
            to_address = (to_token.get("address") or "").strip()
            if not to_address:
                continue
            if to_address.lower() != address.lower():
                continue

            # Only count as buyer when they received the token (swap buy side)
            side = (tx.get("side") or "").lower()
            if side == "sell":
                continue

            seen_wallets.add(owner)

            # Amount received (token): support uiAmount (GET /defi/txs/token) and ui_amount (V3)
            amount_tokens = self._to_decimal(
                to_token.get("uiAmount") or to_token.get("ui_amount")
            ) or Decimal("0")

            # Native spent (SOL / ETH): from_token symbol
            amount_sol = None
            from_sym = (from_token.get("symbol") or "").upper()
            if from_sym in ("SOL", "ETH", "BNB", "AVAX"):
                amount_sol = self._to_decimal(
                    from_token.get("uiAmount") or from_token.get("ui_amount")
                )

            amount_usd = self._to_decimal(tx.get("volume_usd") or tx.get("volumeUsd"))

            block_time = tx.get("block_unix_time") or tx.get("blockUnixTime")
            timestamp = (
                datetime.fromtimestamp(block_time) if block_time else datetime.utcnow()
            )
            block_number = tx.get("slot") or tx.get("blockNumber") or tx.get("block_number")
            tx_hash = tx.get("tx_hash") or tx.get("txHash") or ""

            # Block 0 sniper = bought in same block as creation or within 1–2 slots (~1 sec on Solana)
            # Previously used 60s or creation_slot+10 which overcounted (first-minute buyers ≠ block 0)
            is_block_zero = False
            try:
                if creation_slot is not None and block_number is not None:
                    c_slot = int(creation_slot)
                    b_slot = int(block_number)
                    # Same block or next 2 slots only (~0–1 second)
                    is_block_zero = c_slot <= b_slot <= c_slot + 2
                elif creation_time is not None and block_time is not None:
                    time_diff = block_time - creation_time
                    # Fallback: no slot; use tight 5s window (not 60s)
                    is_block_zero = 0 <= time_diff < 5
            except (TypeError, ValueError):
                pass

            first_buyers.append(
                FirstBuyer(
                    address=owner,
                    tx_hash=tx_hash,
                    timestamp=timestamp,
                    amount_tokens=amount_tokens,
                    amount_sol=amount_sol,
                    amount_usd=amount_usd,
                    block_number=block_number,
                    is_block_zero=is_block_zero,
                    status="unknown",
                )
            )
            if len(first_buyers) >= limit:
                break

        sniper_count = sum(1 for b in first_buyers if b.is_block_zero)
        logger.info(
            f"First buyers: {len(first_buyers)} (chronological swap), {sniper_count} snipers"
        )
        return first_buyers

    async def get_top_traders(
        self,
        chain: str,
        address: str,
        time_frame: str = "24h",
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """
        Get top traders for a token.
        
        Returns:
            List of trader dicts with volume, trades, etc.
        """
        try:
            data = await self._request(
                "/defi/v2/tokens/top_traders",
                chain=chain,
                params={
                    "address": address,
                    "time_frame": time_frame,
                    "sort_type": "desc",
                    "sort_by": "volume",
                    "limit": min(limit, 10),
                },
            )
            
            return data.get("items", []) if isinstance(data, dict) else []
            
        except Exception as e:
            logger.warning(f"Failed to get top traders: {e}")
            return []

    async def get_wallet_transactions(
        self,
        chain: str,
        wallet: str,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """
        Get recent transactions for a wallet.
        
        Used for bundle detection - checking funding sources.
        
        Returns:
            List of transaction dicts
        """
        if chain != "solana":
            return []
        
        try:
            data = await self._request(
                "/v1/wallet/tx_list",
                chain=chain,
                params={
                    "wallet": wallet,
                    "limit": min(limit, 100),
                },
            )
            
            if isinstance(data, dict):
                return data.get("items", data.get("solana", []))
            return []
            
        except Exception as e:
            logger.debug(f"Failed to get wallet transactions: {e}")
            return []

    async def detect_bundled_wallets(
        self,
        chain: str,
        wallets: list[str],
    ) -> dict[str, list[str]]:
        """
        Detect bundled wallets (funded from same source).
        
        Checks first few transactions of each wallet to find common funding sources.
        
        Args:
            chain: Blockchain
            wallets: List of wallet addresses to check
            
        Returns:
            Dict mapping funding source -> list of wallets funded by it
        """
        if chain != "solana":
            return {}
        
        # Track funding sources
        funding_sources: dict[str, list[str]] = {}
        
        # Only check first 10 wallets to avoid API hammering
        for wallet in wallets[:10]:
            try:
                txs = await self.get_wallet_transactions(chain, wallet, limit=5)
                
                # Look for incoming SOL transfers (funding)
                for tx in txs:
                    # Check if this is an incoming transfer
                    from_addr = tx.get("from", tx.get("source", ""))
                    if from_addr and from_addr != wallet:
                        if from_addr not in funding_sources:
                            funding_sources[from_addr] = []
                        if wallet not in funding_sources[from_addr]:
                            funding_sources[from_addr].append(wallet)
                        break  # Only check first funder
                        
            except Exception as e:
                logger.debug(f"Failed to check wallet {wallet[:8]}: {e}")
                continue
        
        # Filter to only sources that funded multiple wallets (bundles)
        bundles = {
            source: funded 
            for source, funded in funding_sources.items() 
            if len(funded) >= 2
        }
        
        return bundles

    async def get_dev_history(
        self,
        chain: str,
        dev_address: str,
        current_token: str,
    ) -> DevHistory | None:
        """
        Look up other tokens created by this developer.
        
        NOTE: This feature is disabled for speed - the wallet/token_list 
        endpoint is too slow and unreliable. Returns None.
        
        TODO: Re-enable when we have Helius integration for faster lookups.
        """
        # DISABLED FOR SPEED - This endpoint is too slow
        # Re-enable when we have a faster data source
        return None
        
        if chain != "solana":
            return None
        
        try:
            # Get tokens in dev's wallet (they might hold their own tokens)
            data = await self._request(
                "/v1/wallet/token_list",
                chain=chain,
                params={"wallet": dev_address},
            )
            
            tokens_in_wallet = data if isinstance(data, list) else data.get("items", [])
            
            dev_tokens: list[DevToken] = []
            
            # Check each token to see if this dev created it
            for token_data in tokens_in_wallet[:10]:  # Limit API calls
                token_addr = token_data.get("address", "")
                
                if not token_addr or token_addr == current_token:
                    continue
                
                # Check if this dev created this token
                creation = await self.get_token_creation(chain, token_addr)
                
                if creation and creation.creator_address == dev_address:
                    # This is a token created by the dev
                    try:
                        overview = await self.get_token_overview(chain, token_addr)
                        market = await self.get_token_market(chain, token_addr)
                        
                        # Determine status based on liquidity/MC
                        mc = float(market.market_cap or 0)
                        if mc < 1000:
                            status = "dead"
                        elif mc < 10000:
                            status = "dying"
                        else:
                            status = "alive"
                        
                        dev_tokens.append(DevToken(
                            address=token_addr,
                            name=overview.name,
                            symbol=overview.symbol,
                            created_at=creation.block_time,
                            status=status,
                            current_mc=market.market_cap,
                        ))
                    except Exception:
                        # Token might not exist anymore
                        dev_tokens.append(DevToken(
                            address=token_addr,
                            status="rugged",
                        ))
            
            if not dev_tokens:
                return None
            
            # Calculate statistics
            alive = sum(1 for t in dev_tokens if t.status == "alive")
            dead = sum(1 for t in dev_tokens if t.status in ("dead", "dying"))
            rugged = sum(1 for t in dev_tokens if t.status == "rugged")
            
            # Calculate trust score
            total = len(dev_tokens)
            if total > 0:
                success_rate = alive / total
                trust_score = int(success_rate * 100)
                
                # Penalize for rugs
                trust_score -= rugged * 20
                trust_score = max(0, min(100, trust_score))
            else:
                trust_score = 50  # Neutral
            
            return DevHistory(
                dev_address=dev_address,
                total_tokens=len(dev_tokens),
                tokens=dev_tokens[:5],  # Only include first 5
                alive_count=alive,
                dead_count=dead,
                rugged_count=rugged,
                is_serial_rugger=rugged >= 2,
                trust_score=trust_score,
            )
            
        except Exception as e:
            logger.warning(f"Failed to get dev history: {e}")
            return None

    # ═══════════════════════════════════════════════════════════════════════════
    # WALLET PNL TRACKING - Smart Money Detection
    # ═══════════════════════════════════════════════════════════════════════════

    async def get_wallet_pnl(
        self,
        wallet: str,
        duration: str = "30d",
    ) -> dict | None:
        """
        Get wallet PnL summary to identify smart money.
        
        Args:
            wallet: Wallet address
            duration: Time period (all, 90d, 30d, 7d, 24h)
            
        Returns:
            Dict with PnL stats: win_rate, realized_profit, total_trades
        """
        try:
            data = await self._request(
                "/wallet/v2/pnl/summary",
                chain="solana",
                params={
                    "wallet": wallet,
                    "duration": duration,
                },
            )
            
            logger.debug(f"[PnL] Raw response for {wallet[:8]}: {data}")
            
            if not data:
                logger.debug(f"[PnL] No data for {wallet[:8]}")
                return None
            
            # Handle different response structures
            summary = data.get("summary", data)
            counts = summary.get("counts", {})
            pnl = summary.get("pnl", {})
            
            result = {
                "total_trades": counts.get("total_trade", 0) or counts.get("totalTrade", 0),
                "total_win": counts.get("total_win", 0) or counts.get("totalWin", 0),
                "total_loss": counts.get("total_loss", 0) or counts.get("totalLoss", 0),
                "win_rate": counts.get("win_rate", 0) or counts.get("winRate", 0),
                "realized_profit_usd": pnl.get("realized_profit_usd", 0) or pnl.get("realizedProfitUsd", 0),
                "realized_profit_pct": pnl.get("realized_profit_percent", 0) or pnl.get("realizedProfitPercent", 0),
                "unrealized_usd": pnl.get("unrealized_usd", 0) or pnl.get("unrealizedUsd", 0),
                "total_pnl_usd": pnl.get("total_usd", 0) or pnl.get("totalUsd", 0),
            }
            
            # Check if we got any meaningful data
            if result["total_trades"] > 0 or result["realized_profit_usd"] != 0:
                logger.debug(f"[PnL] {wallet[:8]}: {result['total_trades']} trades, ${result['realized_profit_usd']:.0f}")
                return result
            
            return None
            
        except Exception as e:
            logger.warning(f"[PnL] Failed for {wallet[:8]}: {e}")
            return None
    
    async def get_wallet_sol_balance(self, wallet: str) -> float:
        """Get SOL balance for a wallet."""
        try:
            data = await self._request(
                "/v1/wallet/token_balance",
                chain="solana",
                params={
                    "wallet": wallet,
                    "token_address": "So11111111111111111111111111111111111111112",  # Wrapped SOL
                },
            )
            
            balance = data.get("uiAmount") or data.get("balance") or 0
            return float(balance)
        except Exception as e:
            logger.debug(f"[SOL] Failed for {wallet[:8]}: {e}")
            return 0.0

    async def get_wallets_pnl_batch(
        self,
        wallets: list[str],
        duration: str = "30d",
        max_concurrent: int = 5,
    ) -> dict[str, dict]:
        """
        Get PnL for multiple wallets in parallel.
        
        Args:
            wallets: List of wallet addresses
            duration: Time period
            max_concurrent: Max concurrent requests
            
        Returns:
            Dict mapping wallet -> PnL data
        """
        results = {}
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def fetch_one(wallet: str):
            async with semaphore:
                pnl = await self.get_wallet_pnl(wallet, duration)
                if pnl:
                    results[wallet] = pnl
        
        await asyncio.gather(
            *[fetch_one(w) for w in wallets],
            return_exceptions=True,
        )
        
        logger.info(f"[PnL] Fetched PnL for {len(results)}/{len(wallets)} wallets")
        return results

    async def get_wallet_pnl_for_token(
        self,
        chain: str,
        token_address: str,
        wallets: list[str],
    ) -> dict[str, dict]:
        """
        Per-token, per-wallet PnL (Birdeye PnL API Combo).
        GET /trader/v2/pnl/list_wallet — up to 50 wallets in one call.
        Returns realized_pnl_usd, unrealized_pnl_usd, total_sell_amount, holding for this token.
        """
        if not wallets or chain.lower() not in ("solana", "sol"):
            return {}
        # API allows up to 50 wallets; comma-separated
        wallets_str = ",".join(wallets[:50])
        try:
            data = await self._request(
                "/trader/v2/pnl/list_wallet",
                chain=chain,
                params={
                    "token_address": token_address,
                    "wallets": wallets_str,
                },
            )
            if not data:
                return {}
            # Response: data may be list of items keyed by wallet, or dict wallet -> {...}
            raw = data.get("data", data)
            result = {}
            if isinstance(raw, list):
                for item in raw:
                    addr = item.get("wallet") or item.get("owner")
                    if addr:
                        result[addr] = {
                            "realized_pnl_usd": self._to_float(item.get("realized_pnl_usd") or item.get("realizedPnlUsd")),
                            "unrealized_pnl_usd": self._to_float(item.get("unrealized_pnl_usd") or item.get("unrealizedPnlUsd")),
                            "total_sell_amount": self._to_float(item.get("total_sell_amount") or item.get("totalSellAmount")),
                            "holding": self._to_decimal(item.get("holding")),
                        }
            elif isinstance(raw, dict):
                for addr, item in raw.items():
                    if isinstance(item, dict):
                        result[addr] = {
                            "realized_pnl_usd": self._to_float(item.get("realized_pnl_usd") or item.get("realizedPnlUsd")),
                            "unrealized_pnl_usd": self._to_float(item.get("unrealized_pnl_usd") or item.get("unrealizedPnlUsd")),
                            "total_sell_amount": self._to_float(item.get("total_sell_amount") or item.get("totalSellAmount")),
                            "holding": self._to_decimal(item.get("holding")),
                        }
            if result:
                logger.info(f"[PnL/token] Fetched per-token PnL for {len(result)}/{len(wallets)} wallets")
            return result
        except Exception as e:
            logger.warning(f"[PnL/token] list_wallet failed: {e}")
            return {}
