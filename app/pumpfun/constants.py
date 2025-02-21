"""
Pump.fun Protocol Constants.

Contains program IDs, instruction discriminators, and account layouts
for decoding Pump.fun transactions.
"""

# ═══════════════════════════════════════════════════════════════════════════════
# PROGRAM IDENTIFIERS
# ═══════════════════════════════════════════════════════════════════════════════

# Main Pump.fun program ID
PUMPFUN_PROGRAM_ID = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"

# Token Program
TOKEN_PROGRAM_ID = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"

# Token-2022 Program (CreateV2 can use this; account layout has token_program at index 7, user at 8)
TOKEN_2022_PROGRAM_ID = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"

# Associated Token Program (never valid as creator)
ASSOCIATED_TOKEN_PROGRAM_ID = "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL"

# System Program
SYSTEM_PROGRAM_ID = "11111111111111111111111111111111"


# ═══════════════════════════════════════════════════════════════════════════════
# INSTRUCTION DISCRIMINATORS
# ═══════════════════════════════════════════════════════════════════════════════
# Anchor instruction discriminators (first 8 bytes of instruction data).
# Using bytes.fromhex() to avoid typos and ensure exact byte match in decoder.
# Pump.fun adds new create variants over time (upgrades, CPIs, token extensions).
# When you see "Create decode failed: inner wrong discriminator: <hex>", add that
# hex to CREATE_DISCRIMINATORS if it's a legit launch (check Solscan/Helius).

# Legacy Create
CREATE_DISCRIMINATOR = bytes.fromhex("181ec828051c0777")

# CreateV2 (current program)
CREATE_V2_DISCRIMINATOR = bytes.fromhex("d6904cec5f8b31b4")

# CreateIdempotent (high-velocity / bot launches)
CREATE_IDEMPOTENT_DISCRIMINATOR = bytes.fromhex("bd1f6d6825d55227")

# Bot/SDK discriminators (seen in logs; same name/symbol/uri payload)
CREATE_EXTRA_DISCRIMINATOR_1 = bytes.fromhex("db0d98c38ed07cfd")  # most common
CREATE_EXTRA_DISCRIMINATOR_2 = bytes.fromhex("8818a7839bc6ec51")
CREATE_EXTRA_DISCRIMINATOR_3 = bytes.fromhex("db5e38f0d4e73cc6")

# Master set for decoder (set = O(1) membership; all raw bytes)
CREATE_DISCRIMINATORS = frozenset({
    CREATE_DISCRIMINATOR,
    CREATE_V2_DISCRIMINATOR,
    CREATE_IDEMPOTENT_DISCRIMINATOR,
    CREATE_EXTRA_DISCRIMINATOR_1,
    CREATE_EXTRA_DISCRIMINATOR_2,
    CREATE_EXTRA_DISCRIMINATOR_3,
})

# Buy instruction: buys tokens from the bonding curve
# Hex: 66063d1201daebea (legacy / alternate)
BUY_DISCRIMINATOR = bytes([102, 6, 61, 18, 1, 218, 235, 234])
# Standard Anchor: SHA256("global:<name>")[:8]
BUY_EXACT_SOL_IN_DISCRIMINATOR = bytes.fromhex("b8caf2909cc9df5f")
BUY_EXACT_TOKEN_OUT_DISCRIMINATOR = bytes.fromhex("47b4bedbe65a6734")
BUY_STANDARD_DISCRIMINATOR = bytes.fromhex("221fb4128a349234")  # global:Buy
BUY_DISCRIMINATORS = frozenset({
    BUY_DISCRIMINATOR,
    BUY_STANDARD_DISCRIMINATOR,
    BUY_EXACT_SOL_IN_DISCRIMINATOR,
    BUY_EXACT_TOKEN_OUT_DISCRIMINATOR,
})

# Sell instruction: sells tokens back to the bonding curve
# Hex: 33e685a4017f83ad
SELL_DISCRIMINATOR = bytes([51, 230, 133, 164, 1, 127, 131, 173])


# ═══════════════════════════════════════════════════════════════════════════════
# ACCOUNT LAYOUTS (CREATE INSTRUCTION)
# ═══════════════════════════════════════════════════════════════════════════════
# The Create instruction expects accounts in this order (from Anchor IDL):

CREATE_ACCOUNTS = {
    0: "mint",                    # The new token mint address
    1: "mint_authority",          # PDA that controls the mint
    2: "bonding_curve",           # The bonding curve account
    3: "associated_bonding_curve", # ATA for the bonding curve
    4: "global",                  # Global state account
    5: "mpl_token_metadata",      # Metaplex token metadata program
    6: "metadata",                # Token metadata account
    7: "user",                    # The user creating the token (creator)
    8: "system_program",          # System program
    9: "token_program",           # Token program
    10: "associated_token_program", # Associated token program
    11: "rent",                   # Rent sysvar
    12: "event_authority",        # Event authority PDA
    13: "program",                # The pump.fun program itself
}


# ═══════════════════════════════════════════════════════════════════════════════
# ACCOUNT LAYOUTS (BUY INSTRUCTION)
# ═══════════════════════════════════════════════════════════════════════════════

BUY_ACCOUNTS = {
    0: "global",                  # Global state
    1: "fee_recipient",           # Fee recipient
    2: "mint",                    # Token mint
    3: "bonding_curve",           # Bonding curve account
    4: "associated_bonding_curve", # ATA for bonding curve
    5: "associated_user",         # User's ATA for the token
    6: "user",                    # The buyer
    7: "system_program",          # System program
    8: "token_program",           # Token program
    9: "rent",                    # Rent sysvar
    10: "event_authority",        # Event authority
    11: "program",                # Pump.fun program
}


# ═══════════════════════════════════════════════════════════════════════════════
# LOG PARSING PATTERNS
# ═══════════════════════════════════════════════════════════════════════════════

# Log patterns that indicate a Create instruction (exact match to avoid matching CreateTokenAccount etc)
CREATE_LOG_PATTERNS = [
    "Program log: Instruction: Create",        # Legacy
    "Program log: Instruction: CreateV2",       # Current (updated program)
    "Program log: Instruction: CreateIdempotent",  # High-velocity launches
]

# Log message that indicates a Buy instruction (multiple variants)
BUY_LOG_PATTERNS = [
    "Program log: Instruction: Buy",
    "Program log: Instruction: BuyExactSolIn",
    "Program log: Instruction: BuyExactTokenOut",
]

# Log message that indicates a Sell instruction
SELL_LOG_PATTERN = "Program log: Instruction: Sell"

# Pump.fun program invoke pattern (to verify which program is logging)
PUMPFUN_INVOKE_PATTERN = f"Program {PUMPFUN_PROGRAM_ID} invoke"


# ═══════════════════════════════════════════════════════════════════════════════
# TIMING CONSTANTS
# ═══════════════════════════════════════════════════════════════════════════════

# How long to watch a new token for early buyers (seconds)
EARLY_BUYER_WATCH_WINDOW_SECONDS = 300  # 5 minutes

# Maximum number of early buyers to track per token
MAX_EARLY_BUYERS_PER_TOKEN = 25

# How often to poll for new transactions during watch window (seconds)
BUYER_POLL_INTERVAL_SECONDS = 10


# ═══════════════════════════════════════════════════════════════════════════════
# SHORTLIST SCORING CONSTANTS
# ═══════════════════════════════════════════════════════════════════════════════

# Minimum score to be shortlisted
DEFAULT_SHORTLIST_THRESHOLD = 8

# Scout wallet detection thresholds
SCOUT_THRESHOLD_24H = 8   # Early buys in 24h to be considered a scout
SCOUT_THRESHOLD_7D = 30   # Early buys in 7d to be considered a scout

# Deployer spam threshold
DEPLOYER_SPAM_THRESHOLD_24H = 10  # Deploys per day to be flagged as spam


# ═══════════════════════════════════════════════════════════════════════════════
# CLUSTERING CONSTANTS
# ═══════════════════════════════════════════════════════════════════════════════

# Minimum cosine similarity to join an existing cluster
CLUSTER_SIMILARITY_THRESHOLD = 0.78

# Embedding model to use
EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"

# Embedding vector dimension
EMBEDDING_DIMENSION = 384


# ═══════════════════════════════════════════════════════════════════════════════
# ALERT THRESHOLDS
# ═══════════════════════════════════════════════════════════════════════════════

# Cluster alert: minimum tokens in cluster within 1 hour
CLUSTER_ALERT_MIN_TOKENS = 4

# Cluster alert: minimum shortlisted tokens
CLUSTER_ALERT_MIN_SHORTLISTED = 2

# Prevent duplicate alerts within this window (seconds)
ALERT_DEDUP_WINDOW_SECONDS = 3600  # 1 hour
