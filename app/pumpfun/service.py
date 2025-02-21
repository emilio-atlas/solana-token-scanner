"""
Pump.fun Main Service (Orchestrator).

The main entry point for the Pump.fun trend detection module.
Orchestrates all sub-services and manages the processing pipeline.

Supports a separate database for performance isolation.
If PUMPFUN_DATABASE_URL is set, uses its own connection pool.
Otherwise, falls back to the main app's database pool.
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional

from telegram import Bot

from app.database.connection import DatabasePool
from app.providers.helius import HeliusProvider
from app.providers.birdeye import BirdeyeProvider
from app.pumpfun.config import get_pumpfun_settings
from app.pumpfun.models import PumpfunToken, EarlyBuysSummary
from app.pumpfun.services.ingest_service import IngestService
from app.pumpfun.services.buyer_tracker import BuyerTracker
from app.pumpfun.services.shortlist_engine import ShortlistEngine
from app.pumpfun.services.enrichment_service import EnrichmentService
from app.pumpfun.services.embedding_service import EmbeddingService
from app.pumpfun.services.alert_service import AlertService


logger = logging.getLogger(__name__)


class PumpfunService:
    """
    Main Pump.fun trend detection service.
    
    Orchestrates the complete pipeline:
    1. Ingest new tokens from Helius WebSocket
    2. Track early buyers for each token
    3. Score and shortlist tokens using heuristics
    4. Enrich shortlisted tokens with Birdeye data
    5. Cluster tokens for narrative detection
    6. Send alerts for high-scoring tokens and trending clusters
    
    Usage:
        service = PumpfunService(
            db_pool=db_pool,
            helius_provider=helius,
            birdeye_provider=birdeye,
            telegram_bot=bot,
        )
        await service.start()
        
        # ... later
        await service.stop()
    """
    
    def __init__(
        self,
        db_pool: Optional[DatabasePool],
        helius_provider: HeliusProvider,
        birdeye_provider: BirdeyeProvider,
        telegram_bot: Optional[Bot] = None,
    ):
        """
        Initialize the Pump.fun service.
        
        Args:
            db_pool: Database connection pool (fallback if PUMPFUN_DATABASE_URL not set)
            helius_provider: Helius RPC provider
            birdeye_provider: Birdeye API provider
            telegram_bot: Optional Telegram bot for alerts
        """
        self.helius = helius_provider
        self.birdeye = birdeye_provider
        self.bot = telegram_bot
        self.settings = get_pumpfun_settings()
        
        # Database - use separate pool if PUMPFUN_DATABASE_URL is set
        self._owns_db_pool = False
        self._fallback_db_pool = db_pool
        self.db_pool: Optional[DatabasePool] = None  # Initialized in start()
        
        # Sub-services (initialized in start() after DB is ready)
        self.ingest: Optional[IngestService] = None
        self.buyer_tracker: Optional[BuyerTracker] = None
        self.shortlist_engine: Optional[ShortlistEngine] = None
        self.enrichment: Optional[EnrichmentService] = None
        self.embedding: Optional[EmbeddingService] = None
        self.alerts: Optional[AlertService] = None
        
        # State
        self._running = False
        self._maintenance_task: Optional[asyncio.Task] = None
    
    def _setup_callbacks(self) -> None:
        """Set up callbacks between services."""
        
        # When a new token is ingested, start tracking early buyers
        self.ingest.on_new_token = self._on_new_token
        
        # When early buyer tracking completes, run shortlist scoring
        self.buyer_tracker.on_early_buys_complete = self._on_early_buys_complete
        
        # When a token is shortlisted, enrich and cluster it
        self.shortlist_engine.on_shortlisted = self._on_token_shortlisted
        
        # When a cluster is trending, send alert
        self.embedding.on_narrative_detected = self._on_narrative_detected
    
    # ═══════════════════════════════════════════════════════════════════════════
    # DATABASE MANAGEMENT
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def _init_database(self) -> None:
        """Initialize database connection."""
        if self.settings.database_url:
            # Use separate database for pumpfun
            logger.info("Connecting to separate Pump.fun database...")
            self.db_pool = DatabasePool(self.settings.database_url)
            await self.db_pool.connect()
            self._owns_db_pool = True
            logger.info("Connected to Pump.fun database")
        else:
            # Fall back to main database
            logger.info("Using main database for Pump.fun (PUMPFUN_DATABASE_URL not set)")
            self.db_pool = self._fallback_db_pool
            self._owns_db_pool = False
    
    async def _close_database(self) -> None:
        """Close database connection if we own it."""
        if self._owns_db_pool and self.db_pool:
            logger.info("Disconnecting from Pump.fun database...")
            await self.db_pool.disconnect()
            self.db_pool = None
    
    def _init_services(self) -> None:
        """Initialize sub-services after database is ready."""
        self.ingest = IngestService(
            self.db_pool,
            self.helius,
            birdeye_provider=self.birdeye,
        )
        self.buyer_tracker = BuyerTracker(self.db_pool, self.helius)
        self.shortlist_engine = ShortlistEngine(self.db_pool)
        self.enrichment = EnrichmentService(self.db_pool, self.birdeye)
        self.embedding = EmbeddingService(self.db_pool)
        self.alerts = AlertService(self.db_pool, self.bot)
        
        # Wire up callbacks
        self._setup_callbacks()
    
    # ═══════════════════════════════════════════════════════════════════════════
    # LIFECYCLE
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def start(self) -> None:
        """Start the Pump.fun service."""
        if self._running:
            logger.warning("Pump.fun service already running")
            return
        
        if not self.settings.enabled:
            logger.info("Pump.fun module is disabled")
            return
        
        logger.info("Starting Pump.fun service...")
        
        # Initialize database connection
        await self._init_database()
        
        if not self.db_pool:
            logger.error("No database available for Pump.fun service")
            return
        
        # Initialize sub-services
        self._init_services()
        
        self._running = True
        
        # Initialize embedding model (lazy load)
        # await self.embedding.initialize()  # Uncomment when ready
        
        # Start sub-services
        await self.ingest.start()
        await self.buyer_tracker.start()
        
        # Start maintenance task
        self._maintenance_task = asyncio.create_task(self._maintenance_loop())
        
        logger.info("Pump.fun service started")
    
    async def stop(self) -> None:
        """Stop the Pump.fun service."""
        if not self._running:
            return
        
        logger.info("Stopping Pump.fun service...")
        self._running = False
        
        # Stop sub-services
        if self.ingest:
            await self.ingest.stop()
        if self.buyer_tracker:
            await self.buyer_tracker.stop()
        
        # Stop maintenance
        if self._maintenance_task:
            self._maintenance_task.cancel()
            try:
                await self._maintenance_task
            except asyncio.CancelledError:
                pass
        
        # Close database if we own it
        await self._close_database()
        
        logger.info("Pump.fun service stopped")
    
    # ═══════════════════════════════════════════════════════════════════════════
    # CALLBACKS (Pipeline)
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def _on_new_token(self, token: PumpfunToken) -> None:
        """Handle a newly ingested token."""
        logger.debug(f"New token: {token.symbol} ({token.mint[:16]}...)")
        
        # Start tracking early buyers
        await self.buyer_tracker.watch_token(token)
    
    async def _on_early_buys_complete(
        self,
        mint: str,
        summary: EarlyBuysSummary
    ) -> None:
        """Handle completion of early buyer tracking."""
        logger.debug(
            f"Early buys complete for {mint[:16]}...: "
            f"{summary.unique_buyers} buyers, {summary.scout_count} scouts"
        )
        
        # Get token from DB
        token = await self._get_token(mint)
        if not token:
            logger.warning(f"Token not found: {mint}")
            return
        
        # Run shortlist scoring
        result = await self.shortlist_engine.evaluate_token(token, summary)
        
        logger.info(
            f"Shortlist result for {token.symbol}: "
            f"score={result.total_score}, shortlisted={result.is_shortlisted}"
        )
    
    async def _on_token_shortlisted(self, result) -> None:
        """Handle a shortlisted token."""
        logger.info(f"Token shortlisted: {result.mint[:16]}... (score: {result.total_score})")
        
        # Get full token data
        token = await self._get_token(result.mint)
        if not token:
            return
        
        # Get early buys summary for alert
        early_buys = await self.buyer_tracker.get_early_buys_summary(result.mint)
        
        # Send token alert
        await self.alerts.alert_token(token, result, early_buys)
        
        # Enrich with Birdeye data
        await self.enrichment.enrich_token(token)
        
        # Assign to cluster (if embedding service initialized)
        try:
            if self.embedding.stats.model_loaded:
                assignment = await self.embedding.assign_to_cluster(token)
                logger.debug(
                    f"Cluster assignment: {result.mint[:16]}... -> "
                    f"cluster {assignment.cluster_id} (sim: {assignment.similarity_score:.3f})"
                )
        except Exception as e:
            logger.warning(f"Clustering failed: {e}")
    
    async def _on_narrative_detected(self, cluster) -> None:
        """Handle a trending cluster (narrative detection)."""
        logger.info(f"Narrative detected: {cluster.label} (tokens: {cluster.token_count})")
        
        # Get tokens in cluster
        tokens = await self.embedding.get_cluster_tokens(cluster.id, limit=10)
        
        # Send cluster alert
        await self.alerts.alert_cluster(cluster, tokens)
    
    # ═══════════════════════════════════════════════════════════════════════════
    # HELPERS
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def _get_token(self, mint: str) -> Optional[PumpfunToken]:
        """Get token from database."""
        query = "SELECT * FROM pf_tokens WHERE mint = $1"
        
        try:
            row = await self.db_pool.fetchrow(query, mint)
            if row:
                return PumpfunToken(**dict(row))
            return None
        except Exception as e:
            logger.error(f"Error getting token: {e}")
            return None
    
    # ═══════════════════════════════════════════════════════════════════════════
    # MAINTENANCE
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def _maintenance_loop(self) -> None:
        """Periodic maintenance tasks."""
        while self._running:
            try:
                # Run every 10 minutes
                await asyncio.sleep(600)
                
                if not self._running:
                    break
                
                logger.debug("Running maintenance tasks...")
                
                # Reset time-windowed counters
                await self.buyer_tracker.reset_time_windows()
                
                # Check for trending clusters
                if self.embedding.stats.model_loaded:
                    await self.embedding.check_trending_clusters()
                
                # Cleanup old data (once per hour would be better)
                # await self.ingest.cleanup_old_data()
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Maintenance error: {e}")
    
    # ═══════════════════════════════════════════════════════════════════════════
    # STATISTICS
    # ═══════════════════════════════════════════════════════════════════════════
    
    def get_stats(self) -> dict:
        """Get combined statistics from all services."""
        return {
            "running": self._running,
            "ingest": self.ingest.get_stats(),
            "buyer_tracker": self.buyer_tracker.get_stats(),
            "shortlist_engine": self.shortlist_engine.get_stats(),
            "enrichment": self.enrichment.get_stats(),
            "embedding": self.embedding.get_stats(),
            "alerts": self.alerts.get_stats(),
        }
