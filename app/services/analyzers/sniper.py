"""
Sniper and insider detection module.

Analyzes first buyers to detect:
- Block 0 snipers
- Fresh wallet usage
- Bundled transactions
"""

import logging
from decimal import Decimal
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.token import SniperAnalysis

logger = logging.getLogger(__name__)


def calculate_insider_score(analysis: "SniperAnalysis") -> "SniperAnalysis":
    """
    Calculate insider score and level for a SniperAnalysis object.
    
    Score is 0-100 based on:
    - Block 0 sniper percentage
    - Fresh wallet percentage
    - Bundled wallet count
    - Total sniper count
    
    Args:
        analysis: SniperAnalysis object to update
        
    Returns:
        Updated SniperAnalysis with insider_score and insider_level set
    """
    score = 0
    
    # Block 0 snipers add to score
    sniper_pct = float(analysis.block_zero_percentage)
    if sniper_pct > 20:
        score += 30
    elif sniper_pct > 10:
        score += 20
    elif sniper_pct > 5:
        score += 10
    
    # Fresh wallets add to score
    fresh_pct = float(analysis.fresh_wallet_percentage)
    if fresh_pct > 30:
        score += 25
    elif fresh_pct > 15:
        score += 15
    elif fresh_pct > 5:
        score += 10
    
    # Bundled wallets add to score
    if analysis.bundled_wallets > 5:
        score += 30
    elif analysis.bundled_wallets > 3:
        score += 20
    elif analysis.bundled_wallets > 1:
        score += 10
    
    # Many block 0 snipers
    if analysis.block_zero_count > 10:
        score += 15
    elif analysis.block_zero_count > 5:
        score += 10
    
    analysis.insider_score = min(score, 100)
    
    # Set level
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
) -> "SniperAnalysis":
    """
    Build sniper/insider detection analysis from first buyers.
    
    Args:
        first_buyers: List of FirstBuyer objects
        bundles: Dict mapping funder -> [funded wallets]
        
    Returns:
        SniperAnalysis with all metrics calculated
    """
    from app.models.token import SniperAnalysis
    
    analysis = SniperAnalysis()
    
    # Build set of bundled wallet addresses
    bundled_addresses = set()
    if bundles:
        for funded_wallets in bundles.values():
            bundled_addresses.update(funded_wallets)
    
    for buyer in first_buyers:
        if buyer.is_block_zero:
            analysis.block_zero_count += 1
            # Use initial_percentage = supply taken at launch
            pct = getattr(buyer, "initial_percentage", None) or buyer.current_percentage or Decimal("0")
            analysis.block_zero_percentage += pct
            analysis.left_percentage += buyer.current_percentage or Decimal("0")
            analysis.block_zero_sol += buyer.amount_sol or Decimal("0")
        
        if buyer.is_fresh_wallet:
            analysis.fresh_wallet_count += 1
            analysis.fresh_wallet_percentage += buyer.current_percentage or Decimal("0")
        
        # Check if this wallet is bundled
        if buyer.address in bundled_addresses:
            analysis.bundled_wallets += 1
            init_pct = getattr(buyer, "initial_percentage", None)
            if init_pct is not None:
                analysis.bundled_initial_percentage += (
                    Decimal(str(init_pct)) if not isinstance(init_pct, Decimal) else init_pct
                )
            analysis.bundled_percentage += buyer.current_percentage or Decimal("0")
    
    # Calculate and set insider score/level
    analysis = calculate_insider_score(analysis)
    
    return analysis
