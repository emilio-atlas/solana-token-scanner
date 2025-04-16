"""
Pump.fun Shortlist Engine.

Orchestrates all heuristics to score and shortlist Pump.fun tokens.
Only shortlisted tokens proceed to Birdeye enrichment.
"""

import asyncio
import logging
from datetime import datetime
from typing import List, Optional, Dict, Any

from app.database.connection import DatabasePool
from app.pumpfun.config import get_pumpfun_settings
from app.pumpfun.models import (
    PumpfunToken,
    EarlyBuysSummary,
    ShortlistResult,
)
from app.pumpfun.heuristics.base import BaseHeuristic, HeuristicContext, HeuristicResult
from app.pumpfun.heuristics.buyer_velocity import BuyerVelocityHeuristic
from app.pumpfun.heuristics.scout_overlap import ScoutOverlapHeuristic
from app.pumpfun.heuristics.deployer_rep import DeployerReputationHeuristic
from app.pumpfun.heuristics.sybil_detector import SybilDetectorHeuristic
from app.pumpfun.heuristics.name_quality import NameQualityHeuristic
from app.pumpfun.heuristics.metadata_quality import MetadataQualityHeuristic
from app.pumpfun.heuristics.bundle_detector import BundleDetectorHeuristic
from app.pumpfun.heuristics.curve_progress import CurveProgressHeuristic
from app.pumpfun.heuristics.holder_concentration import HolderConcentrationHeuristic


logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# SHORTLIST ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

class ShortlistEngine:
    """
    Orchestrates heuristic scoring for Pump.fun tokens.
    
    The engine:
    1. Loads all registered heuristics
    2. Builds context for evaluation
    3. Runs all heuristics in parallel
    4. Aggregates scores
    5. Makes shortlist decision
    
    Tokens with score >= threshold are shortlisted for enrichment.
    Tokens that trigger a rejection heuristic are immediately rejected.
    
    Usage:
        engine = ShortlistEngine(db_pool)
        result = await engine.evaluate_token(token, early_buys)
        
        if result.is_shortlisted:
            # Proceed to Birdeye enrichment
            pass
    """
    
    def __init__(self, db_pool: DatabasePool):
        """
        Initialize the shortlist engine.
        
        Args:
            db_pool: Database connection pool
        """
        self.db_pool = db_pool
        self.settings = get_pumpfun_settings()
        
        # Initialize heuristics (order matters for logging, not scoring)
        self.heuristics: List[BaseHeuristic] = [
            # Velocity & Volume
            BuyerVelocityHeuristic(db_pool),
            
            # Bot Detection
            BundleDetectorHeuristic(db_pool),
            SybilDetectorHeuristic(db_pool),
            
            # Smart Money
            ScoutOverlapHeuristic(db_pool),
            
            # Deployer Trust
            DeployerReputationHeuristic(db_pool),
            
            # Market Signals
            CurveProgressHeuristic(db_pool),
            HolderConcentrationHeuristic(db_pool),
            
            # Metadata Quality
            NameQualityHeuristic(db_pool),
            MetadataQualityHeuristic(db_pool),
        ]
        
        # Statistics
        self._tokens_evaluated = 0
        self._tokens_shortlisted = 0
        self._tokens_rejected = 0
        
        # Callbacks
        self.on_shortlisted: Optional[callable] = None
        self.on_rejected: Optional[callable] = None
    
    # ═══════════════════════════════════════════════════════════════════════════
    # MAIN EVALUATION
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def evaluate_token(
        self,
        token: PumpfunToken,
        early_buys: Optional[EarlyBuysSummary] = None,
    ) -> ShortlistResult:
        """
        Evaluate a token using all heuristics.
        
        Args:
            token: The token to evaluate
            early_buys: Optional early buys summary
            
        Returns:
            ShortlistResult with score and decision
        """
        self._tokens_evaluated += 1
        
        # Build evaluation context
        context = await self._build_context(token, early_buys)
        
        # Run all heuristics
        results = await self._run_heuristics(context)
        
        # Check for rejections
        for result in results:
            if result.is_reject:
                self._tokens_rejected += 1
                
                shortlist_result = ShortlistResult(
                    mint=token.mint,
                    total_score=0,
                    is_shortlisted=False,
                    is_rejected=True,
                    rejection_reason=result.rejection_reason,
                    scores={r.name: r.points for r in results},
                    unique_buyers=early_buys.unique_buyers if early_buys else 0,
                    buy_velocity=early_buys.buys_per_minute if early_buys else 0.0,
                    scout_count=early_buys.scout_count if early_buys else 0,
                    deployer_status="blacklisted" if context.deployer_is_blacklisted else "neutral",
                )
                
                # Update database
                await self._update_token_score(token.mint, 0, False)
                
                # Notify callback
                if self.on_rejected:
                    await self.on_rejected(shortlist_result)
                
                logger.info(
                    f"Token REJECTED: {token.symbol} ({token.mint[:16]}...) "
                    f"Reason: {result.rejection_reason}"
                )
                
                return shortlist_result
        
        # Calculate total score
        total_score = sum(r.points for r in results)
        
        # Make shortlist decision
        threshold = self.settings.shortlist_threshold
        is_shortlisted = total_score >= threshold
        
        # Determine deployer status
        deployer_status = "neutral"
        if context.deployer_is_blacklisted:
            deployer_status = "blacklisted"
        elif context.deployer_is_whitelisted:
            deployer_status = "whitelisted"
        elif context.deployer_deploys_24h >= 10:
            deployer_status = "spam_risk"
        
        shortlist_result = ShortlistResult(
            mint=token.mint,
            total_score=total_score,
            is_shortlisted=is_shortlisted,
            is_rejected=False,
            scores={r.name: r.points for r in results},
            unique_buyers=early_buys.unique_buyers if early_buys else 0,
            buy_velocity=early_buys.buys_per_minute if early_buys else 0.0,
            scout_count=early_buys.scout_count if early_buys else 0,
            deployer_status=deployer_status,
        )
        
        # Update database
        await self._update_token_score(token.mint, total_score, is_shortlisted)
        
        if is_shortlisted:
            self._tokens_shortlisted += 1
            
            logger.info(
                f"Token SHORTLISTED: {token.symbol} ({token.mint[:16]}...) "
                f"Score: {total_score} (threshold: {threshold})"
            )
            
            if self.on_shortlisted:
                await self.on_shortlisted(shortlist_result)
        else:
            logger.debug(
                f"Token not shortlisted: {token.symbol} ({token.mint[:16]}...) "
                f"Score: {total_score} (threshold: {threshold})"
            )
        
        return shortlist_result
    
    async def _build_context(
        self,
        token: PumpfunToken,
        early_buys: Optional[EarlyBuysSummary] = None,
    ) -> HeuristicContext:
        """Build the evaluation context for a token."""
        
        # Get deployer stats
        deployer_stats = await self._get_deployer_stats(token.creator)
        
        return HeuristicContext(
            token=token,
            early_buys=early_buys,
            deployer_deploys_24h=deployer_stats.get("deploys_24h", 0),
            deployer_is_blacklisted=deployer_stats.get("is_blacklisted", False),
            deployer_is_whitelisted=deployer_stats.get("is_whitelisted", False),
        )
    
    async def _run_heuristics(
        self,
        context: HeuristicContext
    ) -> List[HeuristicResult]:
        """Run all enabled heuristics in parallel."""
        
        enabled_heuristics = [h for h in self.heuristics if h.enabled]
        
        # Run heuristics in parallel
        tasks = [h.evaluate(context) for h in enabled_heuristics]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Filter out exceptions and log them
        valid_results = []
        for heuristic, result in zip(enabled_heuristics, results):
            if isinstance(result, Exception):
                logger.error(f"Heuristic {heuristic.name} failed: {result}")
            else:
                valid_results.append(result)
        
        return valid_results
    
    # ═══════════════════════════════════════════════════════════════════════════
    # DATABASE OPERATIONS
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def _get_deployer_stats(self, wallet: str) -> Dict[str, Any]:
        """Get deployer statistics from database."""
        query = """
            SELECT deploys_24h, is_blacklisted, is_whitelisted
            FROM pf_deployer_stats
            WHERE wallet = $1
        """
        
        try:
            row = await self.db_pool.fetchrow(query, wallet)
            if row:
                return dict(row)
            return {}
        except Exception as e:
            logger.error(f"Error getting deployer stats: {e}")
            return {}
    
    async def _update_token_score(
        self,
        mint: str,
        score: int,
        is_shortlisted: bool
    ) -> None:
        """Update token score in database."""
        query = """
            UPDATE pf_tokens
            SET shortlist_score = $2,
                is_shortlisted = $3,
                shortlisted_at = CASE WHEN $3 THEN NOW() ELSE NULL END,
                updated_at = NOW()
            WHERE mint = $1
        """
        
        try:
            await self.db_pool.execute(query, mint, score, is_shortlisted)
        except Exception as e:
            logger.error(f"Error updating token score: {e}")
    
    # ═══════════════════════════════════════════════════════════════════════════
    # BATCH EVALUATION
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def evaluate_batch(
        self,
        tokens: List[PumpfunToken],
        early_buys_map: Optional[Dict[str, EarlyBuysSummary]] = None,
    ) -> List[ShortlistResult]:
        """
        Evaluate multiple tokens.
        
        Args:
            tokens: List of tokens to evaluate
            early_buys_map: Optional mapping of mint -> early buys
            
        Returns:
            List of ShortlistResults
        """
        early_buys_map = early_buys_map or {}
        
        results = []
        for token in tokens:
            early_buys = early_buys_map.get(token.mint)
            result = await self.evaluate_token(token, early_buys)
            results.append(result)
        
        return results
    
    # ═══════════════════════════════════════════════════════════════════════════
    # HEURISTIC MANAGEMENT
    # ═══════════════════════════════════════════════════════════════════════════
    
    def add_heuristic(self, heuristic: BaseHeuristic) -> None:
        """Add a custom heuristic to the engine."""
        self.heuristics.append(heuristic)
        logger.info(f"Added heuristic: {heuristic.name}")
    
    def remove_heuristic(self, name: str) -> bool:
        """Remove a heuristic by name."""
        for i, h in enumerate(self.heuristics):
            if h.name == name:
                self.heuristics.pop(i)
                logger.info(f"Removed heuristic: {name}")
                return True
        return False
    
    def get_heuristics(self) -> List[Dict[str, Any]]:
        """Get info about all registered heuristics."""
        return [
            {
                "name": h.name,
                "category": h.category,
                "description": h.description,
                "weight": h.weight,
                "enabled": h.enabled,
            }
            for h in self.heuristics
        ]
    
    # ═══════════════════════════════════════════════════════════════════════════
    # STATISTICS
    # ═══════════════════════════════════════════════════════════════════════════
    
    def get_stats(self) -> dict:
        """Get shortlist engine statistics."""
        shortlist_rate = (
            self._tokens_shortlisted / max(self._tokens_evaluated, 1) * 100
        )
        rejection_rate = (
            self._tokens_rejected / max(self._tokens_evaluated, 1) * 100
        )
        
        return {
            "tokens_evaluated": self._tokens_evaluated,
            "tokens_shortlisted": self._tokens_shortlisted,
            "tokens_rejected": self._tokens_rejected,
            "shortlist_rate": round(shortlist_rate, 2),
            "rejection_rate": round(rejection_rate, 2),
            "threshold": self.settings.shortlist_threshold,
            "heuristics_count": len(self.heuristics),
            "enabled_heuristics": sum(1 for h in self.heuristics if h.enabled),
        }
    
    def reset_stats(self) -> None:
        """Reset statistics counters."""
        self._tokens_evaluated = 0
        self._tokens_shortlisted = 0
        self._tokens_rejected = 0
