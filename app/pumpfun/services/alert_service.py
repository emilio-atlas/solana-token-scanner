"""
Pump.fun Alert Service.

Handles alert generation and dispatch for:
- High-scoring tokens (shortlisted)
- Trending clusters (narrative detection)
- Scout wallet discoveries
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Set
from dataclasses import dataclass

from telegram import Bot
from telegram.error import TelegramError

from app.database.connection import DatabasePool
from app.pumpfun.config import get_pumpfun_settings
from app.pumpfun.models import (
    PumpfunToken,
    Cluster,
    Alert,
    ShortlistResult,
    EarlyBuysSummary,
)


logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class AlertStats:
    """Statistics for the alert service."""
    
    alerts_sent: int = 0
    alerts_failed: int = 0
    token_alerts: int = 0
    cluster_alerts: int = 0
    scout_alerts: int = 0


# ═══════════════════════════════════════════════════════════════════════════════
# ALERT SERVICE
# ═══════════════════════════════════════════════════════════════════════════════

class AlertService:
    """
    Service for generating and dispatching Pump.fun alerts.
    
    Alert types:
    - token: High-scoring shortlisted token
    - cluster: Trending cluster (narrative forming)
    - scout: New scout wallet discovered
    
    Dispatch targets:
    - Dedicated alert channel (if configured)
    - Individual user subscriptions (future)
    
    Features:
    - Deduplication (no duplicate alerts within window)
    - Rate limiting (max alerts per hour)
    - Message formatting for Telegram
    
    Usage:
        service = AlertService(db_pool, telegram_bot)
        await service.alert_token(token, shortlist_result)
        await service.alert_cluster(cluster)
    """
    
    def __init__(
        self,
        db_pool: DatabasePool,
        bot: Optional[Bot] = None,
    ):
        """
        Initialize the alert service.
        
        Args:
            db_pool: Database connection pool
            bot: Telegram bot instance (optional, for sending messages)
        """
        self.db_pool = db_pool
        self.bot = bot
        self.settings = get_pumpfun_settings()
        
        # Rate limiting
        self._alerts_this_hour: List[datetime] = []
        self._rate_limit_lock = asyncio.Lock()
        
        # Deduplication
        self._recent_alerts: Set[str] = set()
        self._dedup_lock = asyncio.Lock()
        
        # Statistics
        self.stats = AlertStats()
    
    # ═══════════════════════════════════════════════════════════════════════════
    # TOKEN ALERTS
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def alert_token(
        self,
        token: PumpfunToken,
        result: ShortlistResult,
        early_buys: Optional[EarlyBuysSummary] = None,
    ) -> bool:
        """
        Send an alert for a shortlisted token.
        
        Args:
            token: The shortlisted token
            result: The shortlist evaluation result
            early_buys: Optional early buys data
            
        Returns:
            True if alert was sent, False if deduplicated/rate-limited
        """
        # Check dedup
        dedup_key = f"token:{token.mint}"
        if await self._is_duplicate(dedup_key):
            logger.debug(f"Duplicate token alert: {token.mint[:16]}...")
            return False
        
        # Check rate limit
        if not await self._check_rate_limit():
            logger.warning("Token alert rate limited")
            return False
        
        # Format message
        message = self._format_token_alert(token, result, early_buys)
        
        # Create alert record
        alert = Alert(
            alert_type="token",
            reference_type="mint",
            reference_id=token.mint,
            score=result.total_score,
            title=f"🚀 {token.symbol or 'New Token'}",
            message=message,
            metadata={
                "name": token.name,
                "symbol": token.symbol,
                "creator": token.creator[:16],
                "scores": result.scores,
            },
        )
        
        # Send and save
        success = await self._send_alert(alert)
        
        if success:
            self.stats.token_alerts += 1
            await self._mark_alerted(dedup_key)
        
        return success
    
    def _format_token_alert(
        self,
        token: PumpfunToken,
        result: ShortlistResult,
        early_buys: Optional[EarlyBuysSummary] = None,
    ) -> str:
        """Format a token alert message for Telegram."""
        lines = [
            f"🚀 <b>New Token Alert</b>",
            f"",
            f"<b>{token.symbol or 'Unknown'}</b> - {token.name or 'Unknown'}",
            f"",
            f"📊 <b>Score:</b> {result.total_score}",
        ]
        
        # Add score breakdown
        if result.scores:
            lines.append("")
            for name, points in result.scores.items():
                if points != 0:
                    emoji = "✅" if points > 0 else "⚠️"
                    lines.append(f"  {emoji} {name}: {points:+d}")
        
        # Add early buy stats
        if early_buys:
            lines.extend([
                "",
                f"👥 <b>Early Buyers:</b> {early_buys.unique_buyers}",
                f"⚡ <b>Velocity:</b> {early_buys.buys_per_minute:.1f}/min",
                f"🎯 <b>Scouts:</b> {early_buys.scout_count}",
                f"💰 <b>Total SOL:</b> {early_buys.total_sol:.2f}",
            ])
        
        # Add links
        mint_short = token.mint[:8]
        lines.extend([
            "",
            f"📍 <code>{token.mint}</code>",
            "",
            f"🔗 <a href='https://pump.fun/{token.mint}'>Pump.fun</a> | "
            f"<a href='https://dexscreener.com/solana/{token.mint}'>DexScreener</a> | "
            f"<a href='https://birdeye.so/token/{token.mint}?chain=solana'>Birdeye</a>",
        ])
        
        return "\n".join(lines)
    
    # ═══════════════════════════════════════════════════════════════════════════
    # CLUSTER ALERTS
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def alert_cluster(
        self,
        cluster: Cluster,
        tokens: Optional[List[PumpfunToken]] = None,
    ) -> bool:
        """
        Send an alert for a trending cluster (narrative forming).
        
        Args:
            cluster: The trending cluster
            tokens: Optional list of tokens in the cluster
            
        Returns:
            True if alert was sent
        """
        # Check dedup
        dedup_key = f"cluster:{cluster.id}"
        if await self._is_duplicate(dedup_key):
            logger.debug(f"Duplicate cluster alert: {cluster.id}")
            return False
        
        # Check rate limit
        if not await self._check_rate_limit():
            logger.warning("Cluster alert rate limited")
            return False
        
        # Format message
        message = self._format_cluster_alert(cluster, tokens)
        
        # Create alert record
        alert = Alert(
            alert_type="cluster",
            reference_type="cluster_id",
            reference_id=str(cluster.id),
            score=cluster.token_count,
            title=f"🔥 {cluster.label or 'Trending Narrative'}",
            message=message,
            metadata={
                "label": cluster.label,
                "token_count": cluster.token_count,
                "velocity_1h": cluster.velocity_1h,
            },
        )
        
        # Send and save
        success = await self._send_alert(alert)
        
        if success:
            self.stats.cluster_alerts += 1
            await self._mark_alerted(dedup_key)
        
        return success
    
    def _format_cluster_alert(
        self,
        cluster: Cluster,
        tokens: Optional[List[PumpfunToken]] = None,
    ) -> str:
        """Format a cluster alert message for Telegram."""
        lines = [
            f"🔥 <b>Narrative Forming!</b>",
            f"",
            f"<b>{cluster.label or 'Unnamed Cluster'}</b>",
            f"",
            f"📊 <b>Tokens:</b> {cluster.token_count}",
            f"⚡ <b>Velocity (1h):</b> {cluster.velocity_1h}",
        ]
        
        # Add recent tokens
        if tokens:
            lines.extend([
                "",
                "📝 <b>Recent tokens in cluster:</b>",
            ])
            for token in tokens[:5]:
                lines.append(f"  • {token.symbol or '?'} - {token.name or 'Unknown'}")
        
        lines.extend([
            "",
            "💡 <i>Multiple tokens with similar names are launching - possible narrative trend!</i>",
        ])
        
        return "\n".join(lines)
    
    # ═══════════════════════════════════════════════════════════════════════════
    # SCOUT ALERTS
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def alert_scout(
        self,
        wallet: str,
        tier: str,
        early_buys_24h: int,
    ) -> bool:
        """
        Send an alert for a newly discovered scout wallet.
        
        Args:
            wallet: The wallet address
            tier: Scout tier (alpha, whale, degen)
            early_buys_24h: Number of early buys in 24h
            
        Returns:
            True if alert was sent
        """
        # Check dedup
        dedup_key = f"scout:{wallet}"
        if await self._is_duplicate(dedup_key):
            return False
        
        # Check rate limit
        if not await self._check_rate_limit():
            return False
        
        # Format message
        emoji = {"alpha": "👑", "whale": "🐋", "degen": "🎰"}.get(tier, "🔍")
        
        message = "\n".join([
            f"{emoji} <b>New Scout Discovered!</b>",
            f"",
            f"<b>Tier:</b> {tier.upper()}",
            f"<b>Early Buys (24h):</b> {early_buys_24h}",
            f"",
            f"📍 <code>{wallet}</code>",
            f"",
            f"🔗 <a href='https://solscan.io/account/{wallet}'>View on Solscan</a>",
        ])
        
        alert = Alert(
            alert_type="scout",
            reference_type="wallet",
            reference_id=wallet,
            title=f"{emoji} New {tier.upper()} Scout",
            message=message,
            metadata={
                "tier": tier,
                "early_buys_24h": early_buys_24h,
            },
        )
        
        success = await self._send_alert(alert)
        
        if success:
            self.stats.scout_alerts += 1
            await self._mark_alerted(dedup_key)
        
        return success
    
    # ═══════════════════════════════════════════════════════════════════════════
    # DISPATCH
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def _send_alert(self, alert: Alert) -> bool:
        """Send an alert to Telegram and save to database."""
        # Save to database first
        alert_id = await self._save_alert(alert)
        
        # Send to channel if configured
        channel_id = self.settings.alert_channel_id
        
        if channel_id and self.bot:
            try:
                msg = await self.bot.send_message(
                    chat_id=channel_id,
                    text=alert.message,
                    parse_mode="HTML",
                    disable_web_page_preview=True,
                )
                
                # Update alert with message ID
                await self._update_alert_sent(alert_id, msg.message_id)
                
                self.stats.alerts_sent += 1
                logger.info(f"Alert sent: {alert.alert_type} - {alert.title}")
                
                return True
                
            except TelegramError as e:
                logger.error(f"Failed to send alert: {e}")
                self.stats.alerts_failed += 1
                return False
        else:
            # No bot configured, just log
            logger.info(f"Alert (no bot): {alert.alert_type} - {alert.title}")
            self.stats.alerts_sent += 1
            return True
    
    async def _save_alert(self, alert: Alert) -> int:
        """Save alert to database and return ID."""
        query = """
            INSERT INTO pf_alerts (alert_type, reference_type, reference_id, score, title, message, metadata)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            RETURNING id
        """
        
        try:
            import json
            alert_id = await self.db_pool.fetchval(
                query,
                alert.alert_type,
                alert.reference_type,
                alert.reference_id,
                alert.score,
                alert.title,
                alert.message,
                json.dumps(alert.metadata),
            )
            return alert_id
        except Exception as e:
            logger.error(f"Error saving alert: {e}")
            return 0
    
    async def _update_alert_sent(self, alert_id: int, message_id: int) -> None:
        """Update alert with Telegram message ID."""
        query = """
            UPDATE pf_alerts
            SET sent_to_channel = true,
                channel_message_id = $2,
                sent_at = NOW()
            WHERE id = $1
        """
        
        try:
            await self.db_pool.execute(query, alert_id, message_id)
        except Exception as e:
            logger.error(f"Error updating alert: {e}")
    
    # ═══════════════════════════════════════════════════════════════════════════
    # RATE LIMITING & DEDUPLICATION
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def _check_rate_limit(self) -> bool:
        """Check if we're within the rate limit."""
        async with self._rate_limit_lock:
            now = datetime.utcnow()
            hour_ago = now - timedelta(hours=1)
            
            # Remove old entries
            self._alerts_this_hour = [
                t for t in self._alerts_this_hour if t > hour_ago
            ]
            
            # Check limit
            if len(self._alerts_this_hour) >= self.settings.max_alerts_per_hour:
                return False
            
            # Add current
            self._alerts_this_hour.append(now)
            return True
    
    async def _is_duplicate(self, key: str) -> bool:
        """Check if an alert is a duplicate."""
        async with self._dedup_lock:
            return key in self._recent_alerts
    
    async def _mark_alerted(self, key: str) -> None:
        """Mark a key as alerted for deduplication."""
        async with self._dedup_lock:
            self._recent_alerts.add(key)
            
            # Cleanup old entries (keep last 1000)
            if len(self._recent_alerts) > 1000:
                # Convert to list, keep last 500
                self._recent_alerts = set(list(self._recent_alerts)[-500:])
    
    # ═══════════════════════════════════════════════════════════════════════════
    # QUERIES
    # ═══════════════════════════════════════════════════════════════════════════
    
    async def get_recent_alerts(
        self,
        alert_type: Optional[str] = None,
        limit: int = 20
    ) -> List[Alert]:
        """Get recent alerts from database."""
        query = """
            SELECT * FROM pf_alerts
            WHERE ($1::text IS NULL OR alert_type = $1)
            ORDER BY created_at DESC
            LIMIT $2
        """
        
        try:
            rows = await self.db_pool.fetch(query, alert_type, limit)
            return [Alert(**dict(row)) for row in rows]
        except Exception as e:
            logger.error(f"Error getting alerts: {e}")
            return []
    
    # ═══════════════════════════════════════════════════════════════════════════
    # STATISTICS
    # ═══════════════════════════════════════════════════════════════════════════
    
    def get_stats(self) -> dict:
        """Get alert service statistics."""
        return {
            "alerts_sent": self.stats.alerts_sent,
            "alerts_failed": self.stats.alerts_failed,
            "token_alerts": self.stats.token_alerts,
            "cluster_alerts": self.stats.cluster_alerts,
            "scout_alerts": self.stats.scout_alerts,
            "alerts_this_hour": len(self._alerts_this_hour),
            "max_alerts_per_hour": self.settings.max_alerts_per_hour,
            "channel_configured": self.settings.alert_channel_id is not None,
        }
