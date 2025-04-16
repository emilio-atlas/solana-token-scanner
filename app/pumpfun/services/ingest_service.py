"""
Pump.fun Ingest Service.

Orchestrates the ingestion of new Pump.fun tokens from either:
- Helius WebSocket (logsSubscribe + transaction decode), or
- Birdeye WebSocket (SUBSCRIBE_TOKEN_NEW_LISTING, for testing).
Handles token creation, deployer tracking, and queuing for early buyer tracking.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Set
from dataclasses import dataclass, field

from app.database.connection import DatabasePool
from app.providers.helius import HeliusProvider
from app.providers.birdeye import BirdeyeProvider
from app.pumpfun.websocket import HeliusWebSocket, create_helius_websocket
from app.pumpfun.birdeye_websocket import BirdeyeWebSocket, create_birdeye_websocket
from app.pumpfun.decoder import PumpfunDecoder, CreateEventData
from app.pumpfun.config import get_pumpfun_settings
from app.pumpfun.models import PumpfunToken, DeployerStats
from app.pumpfun.services.metadata_service import MetadataService, get_metadata_service


logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class IngestStats:
    """Statistics for the ingest service."""
    
    started_at: Optional[datetime] = None
    tokens_ingested: int = 0
    tokens_failed: int = 0
    metadata_fetched: int = 0
    metadata_with_image: int = 0
    metadata_with_socials: int = 0
    deployers_seen: int = 0
    unique_deployers: Set[str] = field(default_factory=set)
    last_token_at: Optional[datetime] = None


# ═══════════════════════════════════════════════════════════════════════════════
# INGEST SERVICE
# ═══════════════════════════════════════════════════════════════════════════════

class IngestService:
    """
    Service for ingesting new Pump.fun tokens.
    
    Responsibilities:
    1. Connect to Helius WebSocket
    2. Detect new token mints
    3. Decode token metadata
    4. Store tokens in database
    5. Track deployer statistics
    6. Queue tokens for early buyer tracking
    
    Usage:
        service = IngestService(db_pool, helius_provider)
        
        # Set callback for new tokens
        service.on_new_token = my_handler
        
        # Start ingestion
        await service.start()
    """
    
    def __init__(
        self,
        db_pool: DatabasePool,
        helius_provider: Optional[HeliusProvider] = None,
        helius_api_key: Optional[str] = None,
        birdeye_provider: Optional[BirdeyeProvider] = None,
    ):
        """
        Initialize the ingest service.
        
        Args:
            db_pool: Database connection pool
            helius_provider: Optional HeliusProvider for transaction fetching
            helius_api_key: Helius API key (uses settings if not provided)
            birdeye_provider: Optional BirdeyeProvider for metadata when using Birdeye WebSocket
        """
        self.db_pool = db_pool
        self.helius = helius_provider
        self.birdeye_provider = birdeye_provider
        self.settings = get_pumpfun_settings()
        
        # Get API key
        self._api_key = helius_api_key or self.settings.helius_api_key
        if not self._api_key and helius_provider:
            self._api_key = helius_provider.api_key
        
        # WebSocket client (Helius or Birdeye when use_birdeye_websocket)
        self._ws: Optional[HeliusWebSocket] = None
        self._birdeye_ws: Optional[BirdeyeWebSocket] = None
        
        # Metadata service
        self._metadata_service: MetadataService = get_metadata_service()
        
        # Statistics
        self.stats = IngestStats()
        
        # Callbacks
        self.on_new_token: Optional[callable] = None
        
        # Running state
        self._running = False
        self._task: Optional[asyncio.Task] = None
        
        # Recent tokens (for deduplication)
        self._recent_mints: Set[str] = set()
        self._recent_mints_lock = asyncio.Lock()
    
    # ═══════════════════════════════════════════════════════════════════════════
    # LIFECYCLE
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def start(self) -> None:
        """Start the ingest service (Helius or Birdeye WebSocket per config)."""
        if self._running:
            logger.warning("Ingest service already running")
            return
        
        use_birdeye = self.settings.use_birdeye_websocket and (self.settings.birdeye_api_key or "").strip()
        if use_birdeye:
            if not self.settings.birdeye_api_key:
                raise ValueError("PUMPFUN_BIRDEYE_API_KEY is required when PUMPFUN_USE_BIRDEYE_WEBSOCKET=true")
            logger.info("Starting Pump.fun ingest service (Birdeye WebSocket)...")
        else:
            if not self._api_key:
                raise ValueError("Helius API key is required")
            logger.info("Starting Pump.fun ingest service (Helius WebSocket)...")
        
        self._running = True
        self.stats = IngestStats(started_at=datetime.utcnow())
        
        if use_birdeye:
            self._birdeye_ws = create_birdeye_websocket(
                api_key=self.settings.birdeye_api_key,
                on_listing=self._handle_birdeye_listing,
                sources=["pump_dot_fun"],
            )
            self._task = asyncio.create_task(self._birdeye_ws.connect())
        else:
            self._ws = create_helius_websocket(
                api_key=self._api_key,
                on_create=self._handle_create_event,
            )
            self._task = asyncio.create_task(self._ws.connect())
        
        logger.info("Pump.fun ingest service started")
    
    async def stop(self) -> None:
        """Stop the ingest service."""
        if not self._running:
            return
        
        logger.info("Stopping Pump.fun ingest service...")
        
        self._running = False
        
        if self._ws:
            await self._ws.disconnect()
        if self._birdeye_ws:
            await self._birdeye_ws.disconnect()
        
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        
        logger.info("Pump.fun ingest service stopped")
    
    # ═══════════════════════════════════════════════════════════════════════════
    # EVENT HANDLERS
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def _handle_birdeye_listing(
        self,
        mint: str,
        name: str,
        symbol: str,
        liquidity: str,
        decimals: int,
        timestamp: datetime,
    ) -> None:
        """Handle a new token listing from Birdeye WebSocket (no tx decode)."""
        try:
            async with self._recent_mints_lock:
                if mint in self._recent_mints:
                    logger.debug("Duplicate mint ignored (Birdeye): %s...", mint[:16])
                    return
                self._recent_mints.add(mint)
                if len(self._recent_mints) > 10000:
                    self._recent_mints = set(list(self._recent_mints)[-5000:])
            await self._process_birdeye_listing(mint, name, symbol, timestamp)
        except Exception as e:
            logger.error("Error handling Birdeye listing: %s", e, exc_info=True)
            self.stats.tokens_failed += 1
    
    async def _process_birdeye_listing(
        self,
        mint: str,
        name: str,
        symbol: str,
        created_at: datetime,
    ) -> None:
        """Insert token from Birdeye listing; resolve creator+curve so pipeline (buyer tracker, shortlist, scouts) works."""
        creator = "BIRDEYE_SOURCE"
        curve_address: Optional[str] = None
        uri: Optional[str] = None
        token_id = await self._insert_token_birdeye(mint, name, symbol, uri, creator, curve_address, created_at)
        if not token_id:
            return
        self.stats.tokens_ingested += 1
        self.stats.last_token_at = created_at

        # Resolve creator and bonding curve from Birdeye so buyer tracker + shortlist + scouts work
        if self.birdeye_provider:
            resolved_creator, resolved_curve = await self.birdeye_provider.get_token_creation_and_curve_for_ingest(
                "solana", mint
            )
            if resolved_creator or resolved_curve:
                creator = resolved_creator or creator
                curve_address = resolved_curve
                await self._update_token_creator_curve(mint, creator, curve_address)
                if resolved_creator and resolved_creator != "BIRDEYE_SOURCE":
                    await self._update_deployer_stats(resolved_creator, created_at)

        logger.info(
            "New token (Birdeye): %s (%s) mint=%s... creator=%s curve=%s",
            symbol,
            (name or "")[:30],
            mint[:16],
            creator[:16] if creator else "?",
            "yes" if curve_address else "no",
        )
        if self.on_new_token:
            token = PumpfunToken(
                id=token_id,
                mint=mint,
                name=name or None,
                symbol=symbol or None,
                uri=uri,
                creator=creator,
                curve_address=curve_address,
                created_at=created_at,
            )
            await self.on_new_token(token)

        # Fetch metadata from Birdeye (description, image, socials) for pipeline scoring
        if self.birdeye_provider:
            asyncio.create_task(self._fetch_and_store_metadata_birdeye(mint))
    
    async def _handle_create_event(
        self,
        signature: str,
        logs: List[str],
        raw_value: Optional[dict]
    ) -> None:
        """
        Handle a Create event from the WebSocket.
        
        This is called for every new token mint on Pump.fun.
        """
        try:
            # Fetch full transaction for decoding
            if not self.helius:
                logger.warning("HeliusProvider not available, cannot decode transaction")
                return
            
            # Get parsed transaction (with retry - tx may not be indexed immediately)
            # Helius needs time to index transactions after WebSocket notification
            transaction = None
            retry_delays = [0.5, 1.0, 2.0, 3.0, 5.0]  # Total max wait: ~11.5s
            
            for attempt, delay in enumerate(retry_delays):
                # Wait before fetching (transaction needs to be indexed)
                await asyncio.sleep(delay)
                
                transaction = await self.helius.get_transaction(signature)
                if transaction:
                    logger.debug(f"Fetched transaction on attempt {attempt + 1}: {signature[:16]}...")
                    break
            
            if not transaction:
                logger.warning(f"Could not fetch transaction after {len(retry_delays)} attempts: {signature[:16]}...")
                self.stats.tokens_failed += 1
                return
            
            # Decode the Create instruction
            event = PumpfunDecoder.decode_transaction(transaction)
            
            if not event or not isinstance(event, CreateEventData):
                # Log some diagnostic info
                logs_in_tx = transaction.get("meta", {}).get("logMessages", [])
                create_logs = [l for l in logs_in_tx if "Create" in l]
                logger.warning(
                    f"Could not decode Create event: {signature[:16]}... "
                    f"(logs with 'Create': {create_logs[:3]})"
                )
                self.stats.tokens_failed += 1
                return
            
            # Check for duplicate (in-memory dedup)
            async with self._recent_mints_lock:
                if event.mint in self._recent_mints:
                    logger.debug(f"Duplicate mint ignored: {event.mint[:16]}...")
                    return
                self._recent_mints.add(event.mint)
                
                # Cleanup old entries
                if len(self._recent_mints) > 10000:
                    # Keep only the last 5000
                    self._recent_mints = set(list(self._recent_mints)[-5000:])
            
            # Process the new token
            await self._process_new_token(event, signature)
            
        except Exception as e:
            logger.error(f"Error handling Create event: {e}", exc_info=True)
            self.stats.tokens_failed += 1
    
    async def _process_new_token(
        self,
        event: CreateEventData,
        tx_signature: str
    ) -> None:
        """
        Process a new token creation event.
        
        1. Store token in database
        2. Update deployer statistics
        3. Notify callbacks
        """
        now = datetime.utcnow()
        
        try:
            # Insert token into database
            token_id = await self._insert_token(event, tx_signature, now)
            
            if token_id:
                self.stats.tokens_ingested += 1
                self.stats.last_token_at = now
                
                logger.info(
                    f"New token: {event.symbol} ({event.name[:30]}...) "
                    f"mint={event.mint[:16]}... creator={event.creator[:16]}..."
                )
                
                # Update deployer stats
                await self._update_deployer_stats(event.creator, now)
                
                # Track unique deployers
                if event.creator not in self.stats.unique_deployers:
                    self.stats.unique_deployers.add(event.creator)
                    self.stats.deployers_seen = len(self.stats.unique_deployers)
                
                # Spawn background task to fetch metadata (non-blocking)
                if event.uri:
                    asyncio.create_task(
                        self._fetch_and_store_metadata(event.mint, event.uri)
                    )
                
                # Notify callback
                if self.on_new_token:
                    token = PumpfunToken(
                        id=token_id,
                        mint=event.mint,
                        name=event.name,
                        symbol=event.symbol,
                        uri=event.uri,
                        creator=event.creator,
                        curve_address=event.bonding_curve,
                        created_at=now,
                    )
                    await self.on_new_token(token)
            
        except Exception as e:
            logger.error(f"Error processing new token: {e}", exc_info=True)
            self.stats.tokens_failed += 1
    
    # ═══════════════════════════════════════════════════════════════════════════
    # METADATA FETCHING
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def _fetch_and_store_metadata(self, mint: str, uri: str) -> None:
        """
        Fetch metadata from URI and store in database.
        
        This runs as a background task to not block token ingestion.
        """
        try:
            metadata = await self._metadata_service.fetch_metadata(uri)
            
            # Update database
            if metadata.fetch_error:
                await self.db_pool.execute(
                    """
                    UPDATE pf_tokens SET
                        metadata_fetched = TRUE,
                        metadata_error = $2,
                        updated_at = NOW()
                    WHERE mint = $1
                    """,
                    mint,
                    metadata.fetch_error[:255],
                )
                logger.debug(f"Metadata fetch failed for {mint[:16]}...: {metadata.fetch_error}")
            else:
                await self.db_pool.execute(
                    """
                    UPDATE pf_tokens SET
                        description = $2,
                        image_url = $3,
                        twitter = $4,
                        telegram = $5,
                        website = $6,
                        discord = $7,
                        metadata_fetched = TRUE,
                        metadata_error = NULL,
                        updated_at = NOW()
                    WHERE mint = $1
                    """,
                    mint,
                    metadata.description[:2000] if metadata.description else None,
                    metadata.image,
                    metadata.twitter,
                    metadata.telegram,
                    metadata.website,
                    metadata.discord,
                )
                logger.debug(
                    f"Metadata fetched for {mint[:16]}...: "
                    f"img={'yes' if metadata.has_image else 'no'}, "
                    f"socials={metadata.social_count}"
                )
                
        except Exception as e:
            logger.error(f"Error fetching metadata for {mint[:16]}...: {e}")
    
    async def _fetch_and_store_metadata_birdeye(self, mint: str) -> None:
        """
        Fetch metadata (description, image, socials) from Birdeye REST and store.
        Used for Birdeye-sourced tokens that have no on-chain URI.
        One Birdeye token_overview call per token.
        """
        if not self.birdeye_provider:
            return
        try:
            meta = await self.birdeye_provider.get_token_metadata_for_ingest("solana", mint)
            if not meta:
                await self.db_pool.execute(
                    """
                    UPDATE pf_tokens SET metadata_fetched = TRUE, metadata_error = $2, updated_at = NOW()
                    WHERE mint = $1
                    """,
                    mint,
                    "Birdeye token_overview failed"[:255],
                )
                return
            # Truncate to DB column limits (varchar 255 for url/socials, 2000 for description)
            desc = meta.get("description")
            desc = (desc[:2000] if desc else None)
            img = meta.get("image_url")
            img = (img[:500] if img else None)
            def _s255(s):
                return (s[:255] if s else None)
            await self.db_pool.execute(
                """
                UPDATE pf_tokens SET
                    description = $2, image_url = $3, twitter = $4, telegram = $5,
                    website = $6, discord = $7, metadata_fetched = TRUE, metadata_error = NULL, updated_at = NOW()
                WHERE mint = $1
                """,
                mint,
                desc,
                img,
                _s255(meta.get("twitter")),
                _s255(meta.get("telegram")),
                _s255(meta.get("website")),
                _s255(meta.get("discord")),
            )
            logger.debug(
                "Birdeye metadata for %s...: img=%s socials=%s",
                mint[:16],
                "yes" if meta.get("image_url") else "no",
                sum(1 for k in ("twitter", "telegram", "website", "discord") if meta.get(k)),
            )
        except Exception as e:
            logger.error("Error fetching Birdeye metadata for %s...: %s", mint[:16], e)
            try:
                await self.db_pool.execute(
                    "UPDATE pf_tokens SET metadata_fetched = TRUE, metadata_error = $2, updated_at = NOW() WHERE mint = $1",
                    mint,
                    str(e)[:255],
                )
            except Exception:
                pass
    
    # ═══════════════════════════════════════════════════════════════════════════
    # DATABASE OPERATIONS
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def _insert_token(
        self,
        event: CreateEventData,
        tx_signature: str,
        created_at: datetime
    ) -> Optional[int]:
        """Insert a new token into the database."""
        return await self._insert_token_birdeye(
            event.mint,
            event.name,
            event.symbol,
            event.uri,
            event.creator,
            event.bonding_curve,
            created_at,
        )
    
    async def _update_token_creator_curve(
        self,
        mint: str,
        creator: str,
        curve_address: Optional[str],
    ) -> None:
        """Update creator and curve_address for a token (e.g. after resolving from Birdeye)."""
        try:
            await self.db_pool.execute(
                """
                UPDATE pf_tokens SET creator = $2, curve_address = $3, updated_at = NOW()
                WHERE mint = $1
                """,
                mint,
                creator,
                curve_address,
            )
        except Exception as e:
            logger.error("Error updating creator/curve for %s...: %s", mint[:16], e)

    async def _insert_token_birdeye(
        self,
        mint: str,
        name: str,
        symbol: str,
        uri: Optional[str],
        creator: str,
        curve_address: Optional[str],
        created_at: datetime,
    ) -> Optional[int]:
        """Insert a new token (used by both Helius decode and Birdeye listing)."""
        query = """
            INSERT INTO pf_tokens (mint, name, symbol, uri, creator, curve_address, created_at)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            ON CONFLICT (mint) DO NOTHING
            RETURNING id
        """
        try:
            result = await self.db_pool.fetchrow(
                query,
                mint,
                name[:255] if name else None,
                symbol[:50] if symbol else None,
                uri,
                creator,
                curve_address,
                created_at,
            )
            return result["id"] if result else None
        except Exception as e:
            logger.error("Error inserting token: %s", e)
            return None
    
    async def _update_deployer_stats(
        self,
        wallet: str,
        deploy_time: datetime
    ) -> None:
        """Update deployer statistics for a wallet."""
        query = """
            INSERT INTO pf_deployer_stats (wallet, deploys_1h, deploys_24h, deploys_7d, deploys_total, last_deploy)
            VALUES ($1, 1, 1, 1, 1, $2)
            ON CONFLICT (wallet) DO UPDATE SET
                deploys_1h = pf_deployer_stats.deploys_1h + 1,
                deploys_24h = pf_deployer_stats.deploys_24h + 1,
                deploys_7d = pf_deployer_stats.deploys_7d + 1,
                deploys_total = pf_deployer_stats.deploys_total + 1,
                last_deploy = $2,
                updated_at = NOW()
        """
        
        try:
            await self.db_pool.execute(query, wallet, deploy_time)
        except Exception as e:
            logger.error(f"Error updating deployer stats: {e}")
    
    async def get_deployer_stats(self, wallet: str) -> Optional[DeployerStats]:
        """Get deployer statistics for a wallet."""
        query = """
            SELECT * FROM pf_deployer_stats WHERE wallet = $1
        """
        
        try:
            row = await self.db_pool.fetchrow(query, wallet)
            if row:
                return DeployerStats(**dict(row))
            return None
        except Exception as e:
            logger.error(f"Error getting deployer stats: {e}")
            return None
    
    async def is_deployer_blacklisted(self, wallet: str) -> bool:
        """Check if a deployer is blacklisted."""
        query = """
            SELECT is_blacklisted FROM pf_deployer_stats WHERE wallet = $1
        """
        
        try:
            result = await self.db_pool.fetchval(query, wallet)
            return result is True
        except Exception as e:
            logger.error(f"Error checking blacklist: {e}")
            return False
    
    # ═══════════════════════════════════════════════════════════════════════════
    # STATISTICS
    # ═══════════════════════════════════════════════════════════════════════════
    
    def get_stats(self) -> dict:
        """Get ingest service statistics."""
        ws_stats = self._ws.get_stats() if self._ws else {}
        birdeye_stats = self._birdeye_ws.get_stats() if self._birdeye_ws else {}
        return {
            "running": self._running,
            "started_at": self.stats.started_at.isoformat() if self.stats.started_at else None,
            "tokens_ingested": self.stats.tokens_ingested,
            "tokens_failed": self.stats.tokens_failed,
            "deployers_seen": self.stats.deployers_seen,
            "last_token_at": self.stats.last_token_at.isoformat() if self.stats.last_token_at else None,
            "websocket": ws_stats,
            "birdeye_websocket": birdeye_stats if self._birdeye_ws else None,
        }
    
    # ═══════════════════════════════════════════════════════════════════════════
    # MAINTENANCE
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def cleanup_old_data(self) -> int:
        """
        Clean up old data from the database.
        
        Returns:
            Number of records deleted
        """
        settings = self.settings
        deleted = 0
        
        try:
            # Delete old tokens
            token_cutoff = datetime.utcnow() - timedelta(days=settings.token_retention_days)
            result = await self.db_pool.execute(
                "DELETE FROM pf_tokens WHERE created_at < $1 AND is_shortlisted = false",
                token_cutoff
            )
            deleted += int(result.split()[-1]) if result else 0
            
            # Reset time-windowed counters for deployer stats
            await self.db_pool.execute("""
                UPDATE pf_deployer_stats SET
                    deploys_1h = 0
                WHERE last_deploy < NOW() - INTERVAL '1 hour'
            """)
            
            await self.db_pool.execute("""
                UPDATE pf_deployer_stats SET
                    deploys_24h = 0
                WHERE last_deploy < NOW() - INTERVAL '24 hours'
            """)
            
            logger.info(f"Cleanup completed: {deleted} records deleted")
            
        except Exception as e:
            logger.error(f"Error during cleanup: {e}")
        
        return deleted
