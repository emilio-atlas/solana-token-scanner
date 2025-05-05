"""
Pump.fun Telegram Bot Commands.

Provides handlers for:
- /pumpfun - Show recent shortlisted tokens
- /scouts - Show discovered scout wallets
- /clusters - Show trending clusters
- /pfalerts - Show recent alerts
- /pfstats - Show module statistics
"""

import logging
from typing import Optional

from telegram import Update
from telegram.ext import (
    ContextTypes,
    CommandHandler,
    Application,
)

from app.pumpfun.config import get_pumpfun_settings


logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# HELPER FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════════

def get_pumpfun_service(context: ContextTypes.DEFAULT_TYPE):
    """Get PumpfunService from bot data."""
    return context.bot_data.get("pumpfun_service")


def format_mint_link(mint: str, label: Optional[str] = None) -> str:
    """Format a mint address as a clickable link."""
    display = label or mint[:8]
    return f"<a href='https://pump.fun/{mint}'>{display}</a>"


# ═══════════════════════════════════════════════════════════════════════════════
# COMMAND: /pumpfun
# ═══════════════════════════════════════════════════════════════════════════════

async def pumpfun_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
) -> None:
    """
    Show recent shortlisted Pump.fun tokens.
    
    Usage: /pumpfun [limit]
    """
    settings = get_pumpfun_settings()
    
    if not settings.enabled:
        await update.message.reply_text(
            "❌ Pump.fun module is not enabled.",
            parse_mode="HTML"
        )
        return
    
    service = get_pumpfun_service(context)
    if not service:
        await update.message.reply_text(
            "⚠️ Pump.fun service not initialized.",
            parse_mode="HTML"
        )
        return
    
    # Parse limit
    limit = 10
    if context.args:
        try:
            limit = min(int(context.args[0]), 25)
        except ValueError:
            pass
    
    # Get recent shortlisted tokens
    db_pool = context.bot_data.get("db_pool")
    if not db_pool:
        await update.message.reply_text("⚠️ Database not available.")
        return
    
    query = """
        SELECT t.*, tc.cluster_id, c.label as cluster_label
        FROM pf_tokens t
        LEFT JOIN pf_token_clusters tc ON t.mint = tc.mint
        LEFT JOIN pf_clusters c ON tc.cluster_id = c.id
        WHERE t.is_shortlisted = true
        ORDER BY t.shortlisted_at DESC
        LIMIT $1
    """
    
    rows = await db_pool.fetch(query, limit)
    
    if not rows:
        await update.message.reply_text(
            "📭 No shortlisted tokens yet.\n\n"
            "Tokens are shortlisted when they score ≥ 8 based on:\n"
            "• Early buyer count and velocity\n"
            "• Scout wallet overlap\n"
            "• Deployer reputation\n"
            "• Name quality",
            parse_mode="HTML"
        )
        return
    
    # Format message
    lines = [
        f"🚀 <b>Recent Shortlisted Tokens</b>",
        f"",
    ]
    
    for row in rows:
        symbol = row["symbol"] or "?"
        name = row["name"] or "Unknown"
        score = row["shortlist_score"]
        mint = row["mint"]
        cluster_label = row["cluster_label"]
        
        line = f"• <b>{symbol}</b> ({name[:20]}) - Score: {score}"
        if cluster_label:
            line += f" 🏷️ {cluster_label[:15]}"
        
        lines.append(line)
        lines.append(f"  {format_mint_link(mint)}")
    
    lines.append("")
    lines.append(f"<i>Showing {len(rows)} of {limit} requested</i>")
    
    await update.message.reply_text(
        "\n".join(lines),
        parse_mode="HTML",
        disable_web_page_preview=True
    )


# ═══════════════════════════════════════════════════════════════════════════════
# COMMAND: /scouts
# ═══════════════════════════════════════════════════════════════════════════════

async def scouts_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
) -> None:
    """
    Show discovered scout wallets.
    
    Usage: /scouts [tier]
    Tiers: alpha, whale, degen
    """
    settings = get_pumpfun_settings()
    
    if not settings.enabled:
        await update.message.reply_text("❌ Pump.fun module is not enabled.")
        return
    
    # Parse tier filter
    tier = None
    if context.args:
        tier_arg = context.args[0].lower()
        if tier_arg in ["alpha", "whale", "degen"]:
            tier = tier_arg
    
    db_pool = context.bot_data.get("db_pool")
    if not db_pool:
        await update.message.reply_text("⚠️ Database not available.")
        return
    
    # Get scouts
    query = """
        SELECT wallet, scout_tier, early_buys_24h, early_buys_7d, early_buys_total, success_rate
        FROM pf_wallet_stats
        WHERE is_scout = true AND is_blacklisted = false
    """
    params = []
    
    if tier:
        query += " AND scout_tier = $1"
        params.append(tier)
    
    query += " ORDER BY early_buys_24h DESC LIMIT 20"
    
    rows = await db_pool.fetch(query, *params)
    
    if not rows:
        await update.message.reply_text(
            "📭 No scout wallets discovered yet.\n\n"
            "Scouts are wallets that consistently buy tokens early:\n"
            "• ≥ 8 early buys in 24h, or\n"
            "• ≥ 30 early buys in 7 days",
            parse_mode="HTML"
        )
        return
    
    # Format message
    tier_emoji = {"alpha": "👑", "whale": "🐋", "degen": "🎰"}
    
    lines = [
        f"🎯 <b>Scout Wallets</b>",
        f"",
    ]
    
    for row in rows:
        wallet = row["wallet"]
        scout_tier = row["scout_tier"] or "?"
        emoji = tier_emoji.get(scout_tier, "🔍")
        buys_24h = row["early_buys_24h"]
        buys_7d = row["early_buys_7d"]
        
        lines.append(f"{emoji} <code>{wallet[:8]}...{wallet[-4:]}</code>")
        lines.append(f"   {scout_tier.upper()} | 24h: {buys_24h} | 7d: {buys_7d}")
    
    lines.append("")
    lines.append(f"<i>Total: {len(rows)} scouts</i>")
    
    await update.message.reply_text(
        "\n".join(lines),
        parse_mode="HTML"
    )


# ═══════════════════════════════════════════════════════════════════════════════
# COMMAND: /clusters
# ═══════════════════════════════════════════════════════════════════════════════

async def clusters_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
) -> None:
    """
    Show trending clusters (narratives).
    
    Usage: /clusters
    """
    settings = get_pumpfun_settings()
    
    if not settings.enabled:
        await update.message.reply_text("❌ Pump.fun module is not enabled.")
        return
    
    db_pool = context.bot_data.get("db_pool")
    if not db_pool:
        await update.message.reply_text("⚠️ Database not available.")
        return
    
    # Get active clusters with recent activity
    query = """
        SELECT c.*,
               COUNT(DISTINCT tc.mint) FILTER (
                   WHERE t.created_at > NOW() - INTERVAL '1 hour'
               ) as tokens_1h,
               COUNT(DISTINCT tc.mint) FILTER (
                   WHERE t.is_shortlisted = true
               ) as shortlisted_total
        FROM pf_clusters c
        LEFT JOIN pf_token_clusters tc ON c.id = tc.cluster_id
        LEFT JOIN pf_tokens t ON tc.mint = t.mint
        WHERE c.is_active = true AND c.token_count >= 2
        GROUP BY c.id
        ORDER BY tokens_1h DESC, c.token_count DESC
        LIMIT 15
    """
    
    rows = await db_pool.fetch(query)
    
    if not rows:
        await update.message.reply_text(
            "📭 No clusters yet.\n\n"
            "Clusters are groups of tokens with similar names.\n"
            "When multiple similar tokens launch together, it may indicate a narrative trend.",
            parse_mode="HTML"
        )
        return
    
    # Format message
    lines = [
        f"🏷️ <b>Token Clusters</b>",
        f"",
    ]
    
    for row in rows:
        label = row["label"] or "Unnamed"
        token_count = row["token_count"]
        tokens_1h = row["tokens_1h"] or 0
        shortlisted = row["shortlisted_total"] or 0
        
        # Trending indicator
        trending = "🔥" if tokens_1h >= 4 else "📊"
        
        lines.append(f"{trending} <b>{label[:30]}</b>")
        lines.append(f"   Tokens: {token_count} | 1h: +{tokens_1h} | ⭐ {shortlisted}")
    
    lines.append("")
    lines.append(f"🔥 = 4+ tokens in last hour (trending)")
    
    await update.message.reply_text(
        "\n".join(lines),
        parse_mode="HTML"
    )


# ═══════════════════════════════════════════════════════════════════════════════
# COMMAND: /pfalerts
# ═══════════════════════════════════════════════════════════════════════════════

async def pfalerts_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
) -> None:
    """
    Show recent Pump.fun alerts.
    
    Usage: /pfalerts [type]
    Types: token, cluster, scout
    """
    settings = get_pumpfun_settings()
    
    if not settings.enabled:
        await update.message.reply_text("❌ Pump.fun module is not enabled.")
        return
    
    # Parse type filter
    alert_type = None
    if context.args:
        type_arg = context.args[0].lower()
        if type_arg in ["token", "cluster", "scout"]:
            alert_type = type_arg
    
    db_pool = context.bot_data.get("db_pool")
    if not db_pool:
        await update.message.reply_text("⚠️ Database not available.")
        return
    
    # Get recent alerts
    query = """
        SELECT * FROM pf_alerts
        WHERE ($1::text IS NULL OR alert_type = $1)
        ORDER BY created_at DESC
        LIMIT 15
    """
    
    rows = await db_pool.fetch(query, alert_type)
    
    if not rows:
        await update.message.reply_text(
            "📭 No alerts yet.\n\n"
            "Alerts are sent when:\n"
            "• A token is shortlisted (score ≥ 8)\n"
            "• A cluster is trending (4+ tokens/hour)\n"
            "• A new scout wallet is discovered",
            parse_mode="HTML"
        )
        return
    
    # Format message
    type_emoji = {"token": "🚀", "cluster": "🔥", "scout": "🎯"}
    
    lines = [
        f"🔔 <b>Recent Alerts</b>",
        f"",
    ]
    
    for row in rows:
        alert_type_val = row["alert_type"]
        emoji = type_emoji.get(alert_type_val, "📢")
        title = row["title"] or "Alert"
        created = row["created_at"]
        
        # Format time ago
        from datetime import datetime
        now = datetime.utcnow()
        delta = now - created
        if delta.total_seconds() < 3600:
            time_ago = f"{int(delta.total_seconds() / 60)}m ago"
        else:
            time_ago = f"{int(delta.total_seconds() / 3600)}h ago"
        
        lines.append(f"{emoji} {title[:40]} <i>({time_ago})</i>")
    
    lines.append("")
    lines.append(f"<i>Showing {len(rows)} most recent</i>")
    
    await update.message.reply_text(
        "\n".join(lines),
        parse_mode="HTML"
    )


# ═══════════════════════════════════════════════════════════════════════════════
# COMMAND: /pfstats
# ═══════════════════════════════════════════════════════════════════════════════

async def pfstats_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
) -> None:
    """
    Show Pump.fun module statistics.
    
    Usage: /pfstats
    """
    settings = get_pumpfun_settings()
    
    if not settings.enabled:
        await update.message.reply_text("❌ Pump.fun module is not enabled.")
        return
    
    service = get_pumpfun_service(context)
    db_pool = context.bot_data.get("db_pool")
    
    if not db_pool:
        await update.message.reply_text("⚠️ Database not available.")
        return
    
    # Get DB stats
    stats_query = """
        SELECT 
            (SELECT COUNT(*) FROM pf_tokens) as total_tokens,
            (SELECT COUNT(*) FROM pf_tokens WHERE is_shortlisted = true) as shortlisted_tokens,
            (SELECT COUNT(*) FROM pf_tokens WHERE is_enriched = true) as enriched_tokens,
            (SELECT COUNT(*) FROM pf_early_buys) as total_early_buys,
            (SELECT COUNT(*) FROM pf_wallet_stats WHERE is_scout = true) as total_scouts,
            (SELECT COUNT(*) FROM pf_deployer_stats) as total_deployers,
            (SELECT COUNT(*) FROM pf_clusters WHERE is_active = true) as active_clusters,
            (SELECT COUNT(*) FROM pf_alerts) as total_alerts
    """
    
    stats = await db_pool.fetchrow(stats_query)
    
    # Format message
    lines = [
        f"📊 <b>Pump.fun Module Statistics</b>",
        f"",
        f"<b>Tokens</b>",
        f"  Total: {stats['total_tokens']}",
        f"  Shortlisted: {stats['shortlisted_tokens']}",
        f"  Enriched: {stats['enriched_tokens']}",
        f"",
        f"<b>Tracking</b>",
        f"  Early Buys: {stats['total_early_buys']}",
        f"  Scout Wallets: {stats['total_scouts']}",
        f"  Deployers: {stats['total_deployers']}",
        f"",
        f"<b>Clusters & Alerts</b>",
        f"  Active Clusters: {stats['active_clusters']}",
        f"  Total Alerts: {stats['total_alerts']}",
    ]
    
    # Add service stats if available
    if service:
        service_stats = service.get_stats()
        lines.extend([
            "",
            f"<b>Service Status</b>",
            f"  Running: {'✅' if service_stats.get('running') else '❌'}",
        ])
    
    lines.extend([
        "",
        f"<b>Settings</b>",
        f"  Shortlist Threshold: {settings.shortlist_threshold}",
        f"  Scout Threshold (24h): {settings.scout_threshold_24h}",
        f"  Max Alerts/Hour: {settings.max_alerts_per_hour}",
    ])
    
    await update.message.reply_text(
        "\n".join(lines),
        parse_mode="HTML"
    )


# ═══════════════════════════════════════════════════════════════════════════════
# REGISTRATION
# ═══════════════════════════════════════════════════════════════════════════════

def register_pumpfun_handlers(application: Application) -> None:
    """
    Register all Pump.fun command handlers.
    
    Args:
        application: Telegram application instance
    """
    application.add_handler(CommandHandler("pumpfun", pumpfun_command))
    application.add_handler(CommandHandler("scouts", scouts_command))
    application.add_handler(CommandHandler("clusters", clusters_command))
    application.add_handler(CommandHandler("pfalerts", pfalerts_command))
    application.add_handler(CommandHandler("pfstats", pfstats_command))
    
    logger.info("Registered Pump.fun command handlers")
