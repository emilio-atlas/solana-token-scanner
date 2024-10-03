"""
Holder analysis module.

Contains LP/bonding curve exclusion logic for accurate holder concentration.
"""

import logging

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# KNOWN LP/SYSTEM ADDRESSES (Static list)
# ═══════════════════════════════════════════════════════════════════════════════

LP_ADDRESSES = {
    # ─── Raydium AMM ───
    "5Q544fKrFoe6tsEbD7S8EmxGTJYAKtTVhAW5Q5pge4j1",  # Raydium Authority V4
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8",  # Raydium Liquidity Pool V4
    "7YttLkHDoNj9wyDur5pM1ejNaAvT9X4eqaYcHQqtj2G5",  # Raydium Authority
    "DjVE6JNiYqPL2QXyCUUh8rNjHrbz9hXHNYt99MQ59qw1",  # Raydium Fee
    "3uaZBfHPfmpAHW7dsimC1SnyR61X4bJqQZKWmRSCXJxv",  # Raydium CPMM
    
    # ─── PumpFun Bonding Curve (Global) ───
    "Ce6TQqeHC9p8KetsN6JsjHK7UTZk7nasjjnr7XxXp9F1",  # PumpFun Bonding Curve
    "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P",   # PumpFun Fee
    "39azUYFWPz3VHgKCf3VChUwbpURdCHRxjWVowf5jUJjg",  # PumpFun Migration
    "CebN5WGQ4jvEPvsVU4EoHEpgzq1VV7AbicfhtW4xC9iM",  # PumpFun Global
    
    # ─── Orca ───
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc",   # Orca Whirlpool
    "9W959DqEETiGZocYWCQPaJ6sBmUzgfxXfqGeTEdp3aQP",  # Orca Vault
    
    # ─── Meteora ───
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo",   # Meteora DLMM
    "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB",  # Meteora Vault
    
    # ─── Jupiter ───
    "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4",   # Jupiter Aggregator V6
    "JUP4Fb2cqiRUcaTHdrPC8h2gNsA2ETXiPDD33WcGuJB",   # Jupiter Aggregator V4
    
    # ─── Burn Addresses ───
    "1111111111111111111111111111111111111111111",    # Null address (truncated)
    "11111111111111111111111111111111",               # System program
    "1nc1nerator11111111111111111111111111111111",    # Incinerator
    
    # ─── Token Program ───
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",   # Token Program
    "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL",  # Associated Token Program
}

# Patterns that indicate LP/system wallets (prefix matching)
LP_PATTERNS = [
    "5Q544",   # Raydium
    "675kP",   # Raydium LP V4
    "7Yttt",   # Raydium
    "Ce6TQ",   # PumpFun
    "6EF8r",   # PumpFun
    "39azU",   # PumpFun Migration
    "whirL",   # Orca
    "LBUZk",   # Meteora
]


def is_lp_address(address: str, percentage: float, dynamic_lp_set: set = None) -> bool:
    """
    Check if an address is likely an LP/bonding curve wallet.
    
    Args:
        address: Wallet address
        percentage: Holder percentage
        dynamic_lp_set: Set of dynamic LP addresses from markets endpoint
        
    Returns:
        True if address should be excluded
    """
    dynamic_lp_set = dynamic_lp_set or set()
    
    # 1. Check dynamic LP addresses first (most important)
    if address in dynamic_lp_set:
        return True
    
    # 2. Large holder (>40%) likely LP/bonding curve
    if percentage > 40:
        return True
    
    # 3. Check static LP addresses
    if address in LP_ADDRESSES:
        return True
    
    # 4. Check LP patterns
    for pattern in LP_PATTERNS:
        if address.startswith(pattern):
            return True
    
    return False


def calculate_top_10_excluding_lp(
    holders: list,
    lp_addresses: list[str] | None = None,
) -> float | None:
    """
    Calculate top 10 holder percentage excluding LP/bonding curve addresses.
    
    Birdeye's top10HolderPercent is often inaccurate because it includes LP.
    We calculate it ourselves from the holder list.
    
    Args:
        holders: List of TokenHolder objects
        lp_addresses: List of LP/pool addresses from Birdeye markets endpoint
                     These are the ACTUAL LP addresses for this specific token
                     
    Returns:
        Top 10 holder percentage (excluding LP), or None if no data
    """
    if not holders:
        return None
    
    # Dynamic LP addresses from markets endpoint
    dynamic_lp_set = set(lp_addresses or [])
    
    # Combine static + dynamic LP addresses for exact matching
    all_lp_addresses = LP_ADDRESSES | dynamic_lp_set
    
    total_pct = 0.0
    count = 0
    skipped = []
    
    for holder in holders:
        try:
            address = holder.address if hasattr(holder, 'address') else holder.get('address', '')
            percentage = float(holder.percentage if hasattr(holder, 'percentage') else holder.get('percentage', 0) or 0)
            
            # ═══════════════════════════════════════════════════════════════
            # SKIP LP/BONDING CURVE DETECTION (Priority Order)
            # ═══════════════════════════════════════════════════════════════
            
            # 1. Skip if in dynamic LP addresses (from markets endpoint)
            if address in dynamic_lp_set:
                skipped.append(f"LP:{address[:8]}...({percentage:.1f}%)")
                continue
            
            # 2. Skip any holder with >40% - likely LP or bonding curve
            if percentage > 40:
                skipped.append(f"BigHolder:{address[:8]}...({percentage:.1f}%)")
                continue
            
            # 3. Skip known static LP addresses (exact match)
            if address in LP_ADDRESSES:
                skipped.append(f"Static:{address[:8]}...({percentage:.1f}%)")
                continue
            
            # 4. Skip if address matches LP patterns (prefix)
            is_lp_pattern = False
            for pattern in LP_PATTERNS:
                if address.startswith(pattern):
                    is_lp_pattern = True
                    skipped.append(f"Pattern:{address[:8]}...({percentage:.1f}%)")
                    break
            
            if is_lp_pattern:
                continue
            
            # Add to total (this is a real user holder)
            total_pct += percentage
            count += 1
            
            # Stop at 10 real holders
            if count >= 10:
                break
                
        except Exception as e:
            logger.debug(f"Failed to parse holder: {e}")
            continue
    
    if skipped:
        logger.info(f"[Top10] Excluded {len(skipped)} LP/system wallets: {skipped}")
    
    if dynamic_lp_set:
        logger.info(f"[Top10] Used {len(dynamic_lp_set)} dynamic LP addresses from markets API")
    
    logger.info(f"[Top10] Real holder concentration: {total_pct:.1f}% ({count} wallets)")
    
    return total_pct if count > 0 else None
