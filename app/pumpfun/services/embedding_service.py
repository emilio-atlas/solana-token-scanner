"""
Pump.fun Embedding Service.

Generates text embeddings for token names and manages semantic clustering
to detect narrative/theme trends.
"""

import asyncio
import logging
import pickle
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass

import numpy as np

from app.database.connection import DatabasePool
from app.pumpfun.config import get_pumpfun_settings
from app.pumpfun.models import PumpfunToken, Cluster, TokenCluster


logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class ClusterAssignment:
    """Result of cluster assignment."""
    
    mint: str
    cluster_id: Optional[int]
    cluster_label: Optional[str]
    similarity_score: float
    is_new_cluster: bool


@dataclass
class EmbeddingStats:
    """Statistics for the embedding service."""
    
    tokens_embedded: int = 0
    clusters_created: int = 0
    tokens_clustered: int = 0
    model_loaded: bool = False


# ═══════════════════════════════════════════════════════════════════════════════
# EMBEDDING SERVICE
# ═══════════════════════════════════════════════════════════════════════════════

class EmbeddingService:
    """
    Service for generating embeddings and managing semantic clusters.
    
    Uses sentence-transformers with a fast, small model (BAAI/bge-small-en-v1.5)
    to generate 384-dimensional embeddings for token names.
    
    Clustering strategy:
    - If similarity to existing cluster centroid >= threshold, join cluster
    - Otherwise, create a new cluster
    - Cluster labels can be auto-generated or manually assigned
    
    Usage:
        service = EmbeddingService(db_pool)
        await service.initialize()
        
        assignment = await service.assign_to_cluster(token)
    """
    
    def __init__(self, db_pool: DatabasePool):
        """
        Initialize the embedding service.
        
        Args:
            db_pool: Database connection pool
        """
        self.db_pool = db_pool
        self.settings = get_pumpfun_settings()
        
        # Model (lazy loaded)
        self._model = None
        self._model_lock = asyncio.Lock()
        
        # Cluster cache (centroid vectors)
        self._cluster_cache: Dict[int, np.ndarray] = {}
        self._cache_lock = asyncio.Lock()
        
        # Statistics
        self.stats = EmbeddingStats()
        
        # Callbacks
        self.on_cluster_created: Optional[callable] = None
        self.on_narrative_detected: Optional[callable] = None
    
    # ═══════════════════════════════════════════════════════════════════════════
    # INITIALIZATION
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def initialize(self) -> None:
        """Initialize the embedding model and load cluster cache."""
        await self._load_model()
        await self._load_cluster_cache()
        logger.info("Embedding service initialized")
    
    async def _load_model(self) -> None:
        """Load the sentence transformer model."""
        async with self._model_lock:
            if self._model is not None:
                return
            
            try:
                # Import here to avoid loading at module level
                from sentence_transformers import SentenceTransformer
                
                model_name = self.settings.embedding_model
                logger.info(f"Loading embedding model: {model_name}")
                
                # Load model (this runs in executor to not block event loop)
                loop = asyncio.get_event_loop()
                self._model = await loop.run_in_executor(
                    None,
                    lambda: SentenceTransformer(model_name)
                )
                
                self.stats.model_loaded = True
                logger.info(f"Embedding model loaded: {model_name}")
                
            except ImportError:
                logger.error(
                    "sentence-transformers not installed. "
                    "Run: pip install sentence-transformers"
                )
                raise
            except Exception as e:
                logger.error(f"Failed to load embedding model: {e}")
                raise
    
    async def _load_cluster_cache(self) -> None:
        """Load cluster centroids from database into memory."""
        async with self._cache_lock:
            query = """
                SELECT id, centroid_vector
                FROM pf_clusters
                WHERE is_active = true AND centroid_vector IS NOT NULL
            """
            
            try:
                rows = await self.db_pool.fetch(query)
                
                for row in rows:
                    cluster_id = row["id"]
                    centroid_bytes = row["centroid_vector"]
                    
                    if centroid_bytes:
                        centroid = pickle.loads(centroid_bytes)
                        self._cluster_cache[cluster_id] = centroid
                
                logger.info(f"Loaded {len(self._cluster_cache)} cluster centroids")
                
            except Exception as e:
                logger.error(f"Error loading cluster cache: {e}")
    
    # ═══════════════════════════════════════════════════════════════════════════
    # EMBEDDING GENERATION
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def generate_embedding(self, text: str) -> np.ndarray:
        """
        Generate embedding for a text string.
        
        Args:
            text: Text to embed (typically token name + symbol)
            
        Returns:
            Numpy array of shape (384,)
        """
        if self._model is None:
            await self._load_model()
        
        # Run embedding in executor
        loop = asyncio.get_event_loop()
        embedding = await loop.run_in_executor(
            None,
            lambda: self._model.encode(text, normalize_embeddings=True)
        )
        
        self.stats.tokens_embedded += 1
        return embedding
    
    async def generate_embeddings_batch(
        self,
        texts: List[str]
    ) -> List[np.ndarray]:
        """
        Generate embeddings for multiple texts.
        
        Args:
            texts: List of texts to embed
            
        Returns:
            List of embedding arrays
        """
        if self._model is None:
            await self._load_model()
        
        loop = asyncio.get_event_loop()
        embeddings = await loop.run_in_executor(
            None,
            lambda: self._model.encode(texts, normalize_embeddings=True)
        )
        
        self.stats.tokens_embedded += len(texts)
        return list(embeddings)
    
    def _get_token_text(self, token: PumpfunToken) -> str:
        """Get text representation of a token for embedding."""
        name = token.name or ""
        symbol = token.symbol or ""
        return f"{name} {symbol}".strip()
    
    # ═══════════════════════════════════════════════════════════════════════════
    # CLUSTERING
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def assign_to_cluster(
        self,
        token: PumpfunToken
    ) -> ClusterAssignment:
        """
        Assign a token to the most similar cluster or create a new one.
        
        Args:
            token: Token to cluster
            
        Returns:
            ClusterAssignment with cluster info
        """
        # Generate embedding
        text = self._get_token_text(token)
        if not text:
            return ClusterAssignment(
                mint=token.mint,
                cluster_id=None,
                cluster_label=None,
                similarity_score=0.0,
                is_new_cluster=False,
            )
        
        embedding = await self.generate_embedding(text)
        
        # Find best matching cluster
        best_cluster_id, best_similarity = await self._find_best_cluster(embedding)
        
        threshold = self.settings.cluster_similarity_threshold
        
        if best_similarity >= threshold and best_cluster_id is not None:
            # Join existing cluster
            await self._add_to_cluster(token.mint, best_cluster_id, best_similarity)
            
            cluster_label = await self._get_cluster_label(best_cluster_id)
            
            self.stats.tokens_clustered += 1
            
            return ClusterAssignment(
                mint=token.mint,
                cluster_id=best_cluster_id,
                cluster_label=cluster_label,
                similarity_score=best_similarity,
                is_new_cluster=False,
            )
        else:
            # Create new cluster
            cluster_id = await self._create_cluster(token, embedding)
            
            self.stats.clusters_created += 1
            self.stats.tokens_clustered += 1
            
            if self.on_cluster_created:
                await self.on_cluster_created(cluster_id, token)
            
            return ClusterAssignment(
                mint=token.mint,
                cluster_id=cluster_id,
                cluster_label=text[:50],  # Use token name as initial label
                similarity_score=1.0,
                is_new_cluster=True,
            )
    
    async def _find_best_cluster(
        self,
        embedding: np.ndarray
    ) -> Tuple[Optional[int], float]:
        """Find the cluster with highest similarity to the embedding."""
        async with self._cache_lock:
            if not self._cluster_cache:
                return None, 0.0
            
            best_id = None
            best_sim = 0.0
            
            for cluster_id, centroid in self._cluster_cache.items():
                # Cosine similarity (embeddings are normalized)
                similarity = float(np.dot(embedding, centroid))
                
                if similarity > best_sim:
                    best_sim = similarity
                    best_id = cluster_id
            
            return best_id, best_sim
    
    async def _create_cluster(
        self,
        token: PumpfunToken,
        embedding: np.ndarray
    ) -> int:
        """Create a new cluster with the token as the initial centroid."""
        # Serialize embedding
        centroid_bytes = pickle.dumps(embedding)
        
        # Create cluster
        query = """
            INSERT INTO pf_clusters (label, centroid_vector, token_count, last_token_at)
            VALUES ($1, $2, 1, NOW())
            RETURNING id
        """
        
        label = self._get_token_text(token)[:100]
        
        try:
            cluster_id = await self.db_pool.fetchval(query, label, centroid_bytes)
            
            # Add to cache
            async with self._cache_lock:
                self._cluster_cache[cluster_id] = embedding
            
            # Add token-cluster mapping
            await self._add_to_cluster(token.mint, cluster_id, 1.0)
            
            logger.info(f"Created new cluster {cluster_id}: {label}")
            
            return cluster_id
            
        except Exception as e:
            logger.error(f"Error creating cluster: {e}")
            raise
    
    async def _add_to_cluster(
        self,
        mint: str,
        cluster_id: int,
        similarity: float
    ) -> None:
        """Add a token to an existing cluster."""
        # Insert mapping
        mapping_query = """
            INSERT INTO pf_token_clusters (mint, cluster_id, similarity_score)
            VALUES ($1, $2, $3)
            ON CONFLICT (mint) DO UPDATE SET
                cluster_id = $2,
                similarity_score = $3,
                assigned_at = NOW()
        """
        
        # Update cluster stats
        update_query = """
            UPDATE pf_clusters
            SET token_count = token_count + 1,
                last_token_at = NOW(),
                updated_at = NOW()
            WHERE id = $1
        """
        
        try:
            await self.db_pool.execute(mapping_query, mint, cluster_id, similarity)
            await self.db_pool.execute(update_query, cluster_id)
        except Exception as e:
            logger.error(f"Error adding token to cluster: {e}")
    
    async def _get_cluster_label(self, cluster_id: int) -> Optional[str]:
        """Get the label for a cluster."""
        query = "SELECT label FROM pf_clusters WHERE id = $1"
        
        try:
            return await self.db_pool.fetchval(query, cluster_id)
        except Exception as e:
            logger.error(f"Error getting cluster label: {e}")
            return None
    
    # ═══════════════════════════════════════════════════════════════════════════
    # NARRATIVE DETECTION
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def check_trending_clusters(self) -> List[Cluster]:
        """
        Check for clusters that are trending (gaining tokens rapidly).
        
        Returns clusters that meet the trending criteria:
        - >= 4 tokens added in last hour
        - >= 2 shortlisted tokens
        """
        query = """
            SELECT c.*,
                   COUNT(DISTINCT tc.mint) FILTER (
                       WHERE t.created_at > NOW() - INTERVAL '1 hour'
                   ) as tokens_1h,
                   COUNT(DISTINCT tc.mint) FILTER (
                       WHERE t.is_shortlisted = true 
                       AND t.created_at > NOW() - INTERVAL '1 hour'
                   ) as shortlisted_1h
            FROM pf_clusters c
            LEFT JOIN pf_token_clusters tc ON c.id = tc.cluster_id
            LEFT JOIN pf_tokens t ON tc.mint = t.mint
            WHERE c.is_active = true
            GROUP BY c.id
            HAVING COUNT(DISTINCT tc.mint) FILTER (
                WHERE t.created_at > NOW() - INTERVAL '1 hour'
            ) >= $1
            AND COUNT(DISTINCT tc.mint) FILTER (
                WHERE t.is_shortlisted = true 
                AND t.created_at > NOW() - INTERVAL '1 hour'
            ) >= $2
            ORDER BY tokens_1h DESC
        """
        
        min_tokens = self.settings.cluster_alert_min_tokens
        min_shortlisted = self.settings.cluster_alert_min_shortlisted
        
        try:
            rows = await self.db_pool.fetch(query, min_tokens, min_shortlisted)
            
            trending = []
            for row in rows:
                cluster = Cluster(**{
                    k: v for k, v in dict(row).items()
                    if k in Cluster.__annotations__
                })
                trending.append(cluster)
            
            # Notify callback for new trending clusters
            if trending and self.on_narrative_detected:
                for cluster in trending:
                    await self.on_narrative_detected(cluster)
            
            return trending
            
        except Exception as e:
            logger.error(f"Error checking trending clusters: {e}")
            return []
    
    async def get_cluster_tokens(
        self,
        cluster_id: int,
        limit: int = 50
    ) -> List[PumpfunToken]:
        """Get all tokens in a cluster."""
        query = """
            SELECT t.* FROM pf_tokens t
            JOIN pf_token_clusters tc ON t.mint = tc.mint
            WHERE tc.cluster_id = $1
            ORDER BY t.created_at DESC
            LIMIT $2
        """
        
        try:
            rows = await self.db_pool.fetch(query, cluster_id, limit)
            return [PumpfunToken(**dict(row)) for row in rows]
        except Exception as e:
            logger.error(f"Error getting cluster tokens: {e}")
            return []
    
    # ═══════════════════════════════════════════════════════════════════════════
    # CLUSTER MANAGEMENT
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def update_cluster_label(
        self,
        cluster_id: int,
        label: str
    ) -> None:
        """Update a cluster's label."""
        query = """
            UPDATE pf_clusters
            SET label = $2, updated_at = NOW()
            WHERE id = $1
        """
        
        try:
            await self.db_pool.execute(query, cluster_id, label)
        except Exception as e:
            logger.error(f"Error updating cluster label: {e}")
    
    async def merge_clusters(
        self,
        source_id: int,
        target_id: int
    ) -> None:
        """Merge one cluster into another."""
        # Move all tokens to target cluster
        move_query = """
            UPDATE pf_token_clusters
            SET cluster_id = $2
            WHERE cluster_id = $1
        """
        
        # Deactivate source cluster
        deactivate_query = """
            UPDATE pf_clusters
            SET is_active = false
            WHERE id = $1
        """
        
        # Update target cluster stats
        update_query = """
            UPDATE pf_clusters
            SET token_count = (
                SELECT COUNT(*) FROM pf_token_clusters WHERE cluster_id = $1
            ),
            updated_at = NOW()
            WHERE id = $1
        """
        
        try:
            await self.db_pool.execute(move_query, source_id, target_id)
            await self.db_pool.execute(deactivate_query, source_id)
            await self.db_pool.execute(update_query, target_id)
            
            # Update cache
            async with self._cache_lock:
                self._cluster_cache.pop(source_id, None)
            
            logger.info(f"Merged cluster {source_id} into {target_id}")
            
        except Exception as e:
            logger.error(f"Error merging clusters: {e}")
    
    # ═══════════════════════════════════════════════════════════════════════════
    # STATISTICS
    # ═══════════════════════════════════════════════════════════════════════════
    
    def get_stats(self) -> dict:
        """Get embedding service statistics."""
        return {
            "model_loaded": self.stats.model_loaded,
            "tokens_embedded": self.stats.tokens_embedded,
            "clusters_created": self.stats.clusters_created,
            "tokens_clustered": self.stats.tokens_clustered,
            "clusters_cached": len(self._cluster_cache),
            "model_name": self.settings.embedding_model,
        }
    
    async def get_cluster_stats(self) -> dict:
        """Get cluster statistics from database."""
        query = """
            SELECT 
                COUNT(*) as total_clusters,
                COUNT(*) FILTER (WHERE is_active) as active_clusters,
                COUNT(*) FILTER (WHERE is_trending) as trending_clusters,
                SUM(token_count) as total_tokens_clustered
            FROM pf_clusters
        """
        
        try:
            row = await self.db_pool.fetchrow(query)
            return dict(row) if row else {}
        except Exception as e:
            logger.error(f"Error getting cluster stats: {e}")
            return {}
