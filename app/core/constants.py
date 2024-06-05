"""
Shared constants for the scanner.

Chain symbols are used in market overview, scan cards, and formatters.
"""

# ═══════════════════════════════════════════════════════════════════════════════
# CHAIN SYMBOLS (for market overview, scan display, etc.)
# ═══════════════════════════════════════════════════════════════════════════════

# Native asset symbols (Unicode) — use for chain labels and market overview
CHAIN_SYMBOL_BTC = "₿"
CHAIN_SYMBOL_ETH = "⟠"   # Ethereum Diamond (ETH / EVM chains)
CHAIN_SYMBOL_SOL = "≡"   # Triple bar (matches Solana logo)

# Map chain id/name (lowercase) -> symbol for display
CHAIN_SYMBOLS = {
    "bitcoin": CHAIN_SYMBOL_BTC,
    "btc": CHAIN_SYMBOL_BTC,
    "ethereum": CHAIN_SYMBOL_ETH,
    "eth": CHAIN_SYMBOL_ETH,
    "base": CHAIN_SYMBOL_ETH,
    "arbitrum": CHAIN_SYMBOL_ETH,
    "bsc": CHAIN_SYMBOL_ETH,
    "polygon": CHAIN_SYMBOL_ETH,
    "solana": CHAIN_SYMBOL_SOL,
    "sol": CHAIN_SYMBOL_SOL,
}


def get_chain_symbol(chain: str) -> str:
    """
    Return the display symbol for a chain (e.g. for market overview).
    Falls back to chain name capitalized if unknown.
    """
    if not chain:
        return ""
    key = chain.lower().strip()
    return CHAIN_SYMBOLS.get(key, chain.capitalize())


# ═══════════════════════════════════════════════════════════════════════════
# CHAIN DETECTION (for Birdeye x-chain and API when chain is not provided)
# ═══════════════════════════════════════════════════════════════════════════

# Birdeye x-chain header values (solana, ethereum, base, arbitrum, bsc, etc.)
BIRDEYE_CHAIN_SOLANA = "solana"
BIRDEYE_CHAIN_ETHEREUM = "ethereum"
BIRDEYE_CHAIN_BASE = "base"
BIRDEYE_CHAIN_ARBITRUM = "arbitrum"
BIRDEYE_CHAIN_BSC = "bsc"


# ═══════════════════════════════════════════════════════════════════════════
# BIRDEYE MEME SOURCES (bonding curve = Safe, hide Security tab)
# From Birdeye docs: https://docs.birdeye.so/docs/subscribe_token_new_listing
# GET /defi/v3/token/meme/detail/single returns meme_info.source with these values.
# ═══════════════════════════════════════════════════════════════════════════

# Exact API designations for bonding-curve meme platforms (Safe by design)
BIRDEYE_BONDING_SOURCE_VALUES = frozenset({
    "pump_dot_fun",           # PUMP (pump.fun)
    "pump_amm",               # PUMP AMM
    "meteora_dynamic_bonding_curve",  # METEORA
    "bonkswap",               # BONKSWAP
})
# Fallback: if API returns a source not in the table (e.g. BAGS.FM), match by substring
BIRDEYE_BONDING_SOURCE_KEYWORDS = ("pump", "bonk", "bags")


def detect_chain_from_address(address: str) -> str:
    """
    Infer chain from token/wallet address for Birdeye API (x-chain header).
    
    - Address starting with 0x (EVM style): returns "ethereum" (default EVM;
      caller can use Birdeye search or context to refine to base/arbitrum/bsc).
    - Base58-style (Solana): returns "solana".
    
    Use when the user only provides an address and chain is unknown (e.g. "auto").
    """
    if not address or not isinstance(address, str):
        return BIRDEYE_CHAIN_SOLANA
    a = address.strip()
    if a.startswith("0x") and len(a) == 42:
        return BIRDEYE_CHAIN_ETHEREUM
    if a.startswith("0x"):
        return BIRDEYE_CHAIN_ETHEREUM
    return BIRDEYE_CHAIN_SOLANA
