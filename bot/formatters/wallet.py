"""
Wallet profile formatter.

Formats wallet research results for Telegram display.
"""

from app.models.wallet import WalletProfile, WalletRiskLevel
from bot.formatters.message_formatter import force_full_width, full_width_divider


def format_wallet_profile(profile: WalletProfile) -> str:
    """
    Format wallet profile as Telegram message.
    
    Returns formatted HTML text.
    """
    div = full_width_divider()
    lines = [
        f"👤 <b>Wallet Scout: {profile.address[:6]}...{profile.address[-4:]}</b>",
        div,
    ]
    
    # Performance section
    pnl = profile.pnl
    pnl_emoji = "💰" if pnl.total_pnl_sol >= 0 else "📉"
    
    lines.append(f"{pnl_emoji} <b>Performance</b>")
    lines.append(f"├ Total PnL: <code>{pnl.total_pnl_sol:+.2f} SOL</code>")
    
    if pnl.total_pnl_usd > 0:
        lines.append(f"├ Total PnL: <code>${pnl.total_pnl_usd:,.2f}</code>")
    
    win_rate_emoji = "🟢" if pnl.win_rate >= 60 else "🟡" if pnl.win_rate >= 40 else "🔴"
    lines.append(f"├ Win Rate: {win_rate_emoji} <code>{pnl.win_rate:.1f}%</code> ({pnl.winning_trades}W/{pnl.losing_trades}L)")
    
    if pnl.avg_hold_time_minutes > 0:
        hold_time_str = _format_hold_time(pnl.avg_hold_time_minutes)
        lines.append(f"└ Avg Hold Time: <code>{hold_time_str}</code> ({pnl.trading_style})")
    else:
        lines.append(f"└ Trading Style: <code>{pnl.trading_style}</code>")
    
    lines.append(div)
    
    # Forensics section
    forensics = profile.forensics
    lines.append("🧪 <b>Forensics</b>")
    
    # Freshness
    if forensics.is_fresh_wallet:
        lines.append(f"├ Freshness: ⚠️ <code>{forensics.wallet_age_days} days old</code>")
    elif forensics.wallet_age_days:
        lines.append(f"├ Freshness: ✅ <code>{forensics.wallet_age_days} days old</code>")
    
    # Funding source
    if forensics.funding_source:
        source_emoji = {
            "cex": "🏦",
            "bridge": "🌉",
            "wallet": "👛",
            "unknown": "❓",
        }.get(forensics.funding_source.source_type.value, "❓")
        
        source_name = forensics.funding_source.source_type.value.upper()
        if forensics.funding_source.is_cluster:
            source_name += " (Cluster)"
        
        lines.append(f"├ Funding: {source_emoji} <code>{source_name}</code>")
        if forensics.funding_source.amount_sol > 0:
            lines.append(f"│ └ Amount: <code>{forensics.funding_source.amount_sol:.2f} SOL</code>")
    
    # Insider patterns
    if forensics.is_block_zero_buyer:
        lines.append(f"├ Block 0 Trades: 🎯 <code>{forensics.block_zero_trades}</code>")
    
    # Trust score
    trust_emoji = _get_trust_emoji(profile.trust_score)
    risk_emoji = {
        WalletRiskLevel.SAFE: "🟢",
        WalletRiskLevel.MODERATE: "🟡",
        WalletRiskLevel.HIGH: "🟠",
        WalletRiskLevel.CRITICAL: "🔴",
    }.get(profile.risk_level, "❓")
    
    lines.append(f"└ Trust Score: {trust_emoji} <code>{profile.trust_score}/10</code> ({risk_emoji} {profile.risk_level.value.upper()})")
    
    lines.append(div)
    
    # Current state
    lines.append("💼 <b>Current State</b>")
    lines.append(f"├ SOL Balance: <code>{profile.sol_balance:.4f} SOL</code>")
    lines.append(f"├ Token Holdings: <code>{profile.token_count}</code>")
    
    if profile.top_holdings:
        lines.append("└ Top Holdings:")
        for i, holding in enumerate(profile.top_holdings[:5], 1):
            mint_short = holding["mint"][:6] + "..." + holding["mint"][-4:]
            amount = holding["amount"]
            lines.append(f"   {i}. <code>{mint_short}</code> - <code>{amount:.2f}</code>")
    
    lines.append(div)
    
    # Recent trades summary
    if profile.recent_trades:
        lines.append(f"📊 <b>Recent Activity</b>")
        lines.append(f"Analyzed <code>{len(profile.recent_trades)}</code> trades")
        
        if profile.analysis_duration_seconds:
            lines.append(f"Analysis time: <code>{profile.analysis_duration_seconds:.1f}s</code>")
    
    lines.append(div)
    lines.append("<i>💡 Use buttons below for detailed analysis</i>")
    
    return force_full_width("\n".join(lines))


def _format_hold_time(minutes: int) -> str:
    """Format hold time in human-readable format."""
    if minutes < 60:
        return f"{minutes}m"
    elif minutes < 1440:
        return f"{minutes // 60}h"
    else:
        return f"{minutes // 1440}d"


def _get_trust_emoji(score: int) -> str:
    """Get emoji for trust score."""
    if score >= 8:
        return "🟢"
    elif score >= 5:
        return "🟡"
    elif score >= 3:
        return "🟠"
    else:
        return "🔴"
