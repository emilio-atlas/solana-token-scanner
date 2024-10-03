"""
Pure analysis helpers for scan: top-10 concentration, first-buyer summary, sniper/insider scoring.

Used by ScanService; no provider or I/O — only data in, analysis out.
"""

import logging
from decimal import Decimal

from app.models.token import FirstBuyersSummary, SniperAnalysis

logger = logging.getLogger(__name__)

# Static LP/system addresses for top-10 exclusion
_LP_ADDRESSES = {
    "5Q544fKrFoe6tsEbD7S8EmxGTJYAKtTVhAW5Q5pge4j1",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8",
    "7YttLkHDoNj9wyDur5pM1ejNaAvT9X4eqaYcHQqtj2G5",
    "DjVE6JNiYqPL2QXyCUUh8rNjHrbz9hXHNYt99MQ59qw1",
    "3uaZBfHPfmpAHW7dsimC1SnyR61X4bJqQZKWmRSCXJxv",
    "Ce6TQqeHC9p8KetsN6JsjHK7UTZk7nasjjnr7XxXp9F1",
    "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P",
    "39azUYFWPz3VHgKCf3VChUwbpURdCHRxjWVowf5jUJjg",
    "CebN5WGQ4jvEPvsVU4EoHEpgzq1VV7AbicfhtW4xC9iM",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc",
    "9W959DqEETiGZocYWCQPaJ6sBmUzgfxXfqGeTEdp3aQP",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo",
    "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB",
    "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4",
    "JUP4Fb2cqiRUcaTHdrPC8h2gNsA2ETXiPDD33WcGuJB",
    "1111111111111111111111111111111111111111111",
    "11111111111111111111111111111111",
    "1nc1nerator11111111111111111111111111111111",
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
    "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL",
}

_LP_PATTERNS = [
    "5Q544", "675kP", "7Yttt", "Ce6TQ", "6EF8r", "39azU", "whirL", "LBUZk",
]


def calculate_top_10_excluding_lp(
    holders: list,
    lp_addresses: list[str] | None = None,
) -> float | None:
    """
    Calculate top 10 holder percentage excluding LP/bonding curve addresses.
    Birdeye's top10HolderPercent often includes LP; we recalc from holder list.
    """
    if not holders:
        return None
    dynamic_lp_set = set(lp_addresses or [])
    all_lp_addresses = _LP_ADDRESSES | dynamic_lp_set
    total_pct = 0.0
    count = 0
    skipped = []
    for holder in holders:
        try:
            address = holder.address if hasattr(holder, "address") else holder.get("address", "")
            percentage = float(
                holder.percentage if hasattr(holder, "percentage") else holder.get("percentage", 0) or 0
            )
            if address in dynamic_lp_set:
                skipped.append(f"LP:{address[:8]}...({percentage:.1f}%)")
                continue
            if percentage > 40:
                skipped.append(f"BigHolder:{address[:8]}...({percentage:.1f}%)")
                continue
            if address in _LP_ADDRESSES:
                skipped.append(f"Static:{address[:8]}...({percentage:.1f}%)")
                continue
            is_lp_pattern = any(address.startswith(p) for p in _LP_PATTERNS)
            if is_lp_pattern:
                skipped.append(f"Pattern:{address[:8]}...({percentage:.1f}%)")
                continue
            total_pct += percentage
            count += 1
            if count >= 10:
                break
        except Exception as e:
            logger.debug("Failed to parse holder: %s", e)
            continue
    if skipped:
        logger.info("[Top10] Excluded %d LP/system wallets: %s", len(skipped), skipped)
    if dynamic_lp_set:
        logger.info("[Top10] Used %d dynamic LP addresses from markets API", len(dynamic_lp_set))
    logger.info("[Top10] Real holder concentration: %.1f%% (%d wallets)", total_pct, count)
    return total_pct if count > 0 else None


def build_first_buyers_summary(first_buyers: list) -> FirstBuyersSummary:
    """Build summary of first buyer behavior (hold/add/partial/exit, block-zero %, fresh %)."""
    summary = FirstBuyersSummary(total_analyzed=len(first_buyers))
    for buyer in first_buyers:
        if buyer.status == "hold":
            summary.still_holding += 1
        elif buyer.status == "add":
            summary.added_more += 1
        elif buyer.status == "partial":
            summary.partially_sold += 1
        elif buyer.status == "exit":
            summary.fully_exited += 1
        if buyer.is_block_zero:
            summary.block_zero_snipers += 1
            pct = getattr(buyer, "initial_percentage", None) or buyer.current_percentage or Decimal("0")
            summary.block_zero_percentage += pct
        if buyer.is_fresh_wallet:
            summary.fresh_wallets += 1
            summary.fresh_wallets_percentage += buyer.current_percentage or Decimal("0")
        summary.current_holding_pct += buyer.current_percentage or Decimal("0")
        init_pct = getattr(buyer, "initial_percentage", None)
        if init_pct is not None:
            summary.initial_holding_pct += (
                Decimal(str(init_pct)) if not isinstance(init_pct, Decimal) else init_pct
            )
    return summary


def calculate_insider_score(analysis: SniperAnalysis) -> SniperAnalysis:
    """Set insider_score and insider_level on SniperAnalysis from block-zero/fresh/bundled counts."""
    score = 0
    sniper_pct = float(analysis.block_zero_percentage)
    if sniper_pct > 20:
        score += 30
    elif sniper_pct > 10:
        score += 20
    elif sniper_pct > 5:
        score += 10
    fresh_pct = float(analysis.fresh_wallet_percentage)
    if fresh_pct > 30:
        score += 25
    elif fresh_pct > 15:
        score += 15
    elif fresh_pct > 5:
        score += 10
    if analysis.bundled_wallets > 5:
        score += 30
    elif analysis.bundled_wallets > 3:
        score += 20
    elif analysis.bundled_wallets > 1:
        score += 10
    if analysis.block_zero_count > 10:
        score += 15
    elif analysis.block_zero_count > 5:
        score += 10
    analysis.insider_score = min(score, 100)
    if analysis.insider_score >= 70:
        analysis.insider_level = "CRITICAL"
    elif analysis.insider_score >= 50:
        analysis.insider_level = "HIGH"
    elif analysis.insider_score >= 25:
        analysis.insider_level = "MEDIUM"
    else:
        analysis.insider_level = "LOW"
    return analysis


def build_sniper_analysis(
    first_buyers: list,
    bundles: dict[str, list[str]] | None = None,
    creator_address: str | None = None,
) -> SniperAnalysis:
    """
    Build sniper/insider analysis from first buyers.
    Creator is included in block_zero count; set creator_is_block_zero for UI 'incl. creator'.
    """
    analysis = SniperAnalysis()
    creator = (creator_address or "").strip().lower()
    bundled_addresses = set()
    if bundles:
        for funded_wallets in bundles.values():
            bundled_addresses.update(funded_wallets)
    for buyer in first_buyers:
        if buyer.is_block_zero:
            analysis.block_zero_count += 1
            pct = getattr(buyer, "initial_percentage", None) or buyer.current_percentage or Decimal("0")
            analysis.block_zero_percentage += pct
            analysis.left_percentage += buyer.current_percentage or Decimal("0")
            analysis.block_zero_sol += buyer.amount_sol or Decimal("0")
            if creator and (buyer.address or "").strip().lower() == creator:
                analysis.creator_is_block_zero = True
        if buyer.is_fresh_wallet:
            analysis.fresh_wallet_count += 1
            analysis.fresh_wallet_percentage += buyer.current_percentage or Decimal("0")
        if buyer.address in bundled_addresses:
            analysis.bundled_wallets += 1
            init_pct = getattr(buyer, "initial_percentage", None)
            if init_pct is not None:
                analysis.bundled_initial_percentage += (
                    Decimal(str(init_pct)) if not isinstance(init_pct, Decimal) else init_pct
                )
            analysis.bundled_percentage += buyer.current_percentage or Decimal("0")
    return calculate_insider_score(analysis)
