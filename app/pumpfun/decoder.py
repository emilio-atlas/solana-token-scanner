"""
Pump.fun Transaction Decoder.

Decodes Pump.fun Create and Buy instructions using Borsh deserialization.
Supports both log-based parsing (fast) and full instruction decoding (robust).
"""

import base64
import logging
import struct
from dataclasses import dataclass
from typing import Optional, List, Dict, Any, Tuple

from app.pumpfun.constants import (
    CREATE_DISCRIMINATOR,
    CREATE_V2_DISCRIMINATOR,
    CREATE_IDEMPOTENT_DISCRIMINATOR,
    CREATE_DISCRIMINATORS,
    BUY_DISCRIMINATOR,
    BUY_DISCRIMINATORS,
    CREATE_ACCOUNTS,
    BUY_ACCOUNTS,
    CREATE_LOG_PATTERNS,
    BUY_LOG_PATTERNS,
    PUMPFUN_PROGRAM_ID,
    PUMPFUN_INVOKE_PATTERN,
    TOKEN_PROGRAM_ID,
    TOKEN_2022_PROGRAM_ID,
    ASSOCIATED_TOKEN_PROGRAM_ID,
    SYSTEM_PROGRAM_ID,
)


logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class CreateEventData:
    """Decoded data from a Pump.fun Create instruction."""
    name: str
    symbol: str
    uri: str
    mint: str
    bonding_curve: str
    creator: str
    
    def __repr__(self) -> str:
        return f"CreateEvent({self.symbol} - {self.name[:30]}... | mint={self.mint[:8]}...)"


@dataclass
class BuyEventData:
    """Decoded data from a Pump.fun Buy instruction."""
    mint: str
    bonding_curve: str
    buyer: str
    sol_amount: int        # In lamports
    token_amount: int      # Token amount received
    
    @property
    def sol_in(self) -> float:
        """SOL amount as float."""
        return self.sol_amount / 1_000_000_000
    
    def __repr__(self) -> str:
        return f"BuyEvent(mint={self.mint[:8]}... buyer={self.buyer[:8]}... sol={self.sol_in:.4f})"


# ═══════════════════════════════════════════════════════════════════════════════
# BORSH DECODER
# ═══════════════════════════════════════════════════════════════════════════════

class BorshDecoder:
    """
    Borsh binary decoder for Pump.fun instruction data.
    
    Borsh format:
    - Strings: 4-byte length prefix (little-endian u32) followed by UTF-8 bytes
    - u64: 8 bytes little-endian
    - Pubkey: 32 bytes
    """
    
    def __init__(self, data: bytes):
        self.data = data
        self.offset = 0
    
    def read_bytes(self, n: int) -> bytes:
        """Read n bytes and advance offset."""
        if self.offset + n > len(self.data):
            raise ValueError(f"Buffer underflow: need {n} bytes at offset {self.offset}, have {len(self.data)}")
        result = self.data[self.offset:self.offset + n]
        self.offset += n
        return result
    
    def read_u32(self) -> int:
        """Read a 4-byte unsigned integer (little-endian)."""
        return struct.unpack("<I", self.read_bytes(4))[0]
    
    def read_u64(self) -> int:
        """Read an 8-byte unsigned integer (little-endian)."""
        return struct.unpack("<Q", self.read_bytes(8))[0]
    
    def read_string(self) -> str:
        """Read a Borsh-encoded string (length-prefixed)."""
        length = self.read_u32()
        if length > 1000:  # Sanity check
            raise ValueError(f"String length too large: {length}")
        string_bytes = self.read_bytes(length)
        return string_bytes.decode("utf-8", errors="replace")
    
    def read_discriminator(self) -> bytes:
        """Read the 8-byte Anchor instruction discriminator."""
        return self.read_bytes(8)
    
    def remaining(self) -> int:
        """Get remaining bytes."""
        return len(self.data) - self.offset


# ═══════════════════════════════════════════════════════════════════════════════
# ROBUST CREATE PAYLOAD DECODER (streaming, ignores trailing bytes)
# ═══════════════════════════════════════════════════════════════════════════════
# CreateIdempotent / CreateV2 can have extra data (e.g. u64 seed) after name/symbol/uri.
# We read only the 3 strings and ignore the rest for forward compatibility.


def _decode_borsh_string_at(data: bytes, offset: int) -> Tuple[str, int]:
    """
    Decode a Borsh string at offset: [4-byte len LE] + [utf-8 bytes].
    Returns (string_value, new_offset). Raises ValueError on invalid data.
    """
    if offset + 4 > len(data):
        raise ValueError(f"Buffer too short for string length at offset {offset}")
    length = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    if length > 1000:  # sanity
        raise ValueError(f"String length too large: {length}")
    if offset + length > len(data):
        raise ValueError(f"Buffer too short for string body: need {length} at offset {offset}")
    raw = data[offset : offset + length]
    value = raw.decode("utf-8", errors="replace").strip("\x00")
    return value, offset + length


def _decode_create_payload(data: bytes, start_offset: int = 8) -> Optional[Tuple[str, str, str]]:
    """
    Decode name, symbol, uri from Create/CreateV2/CreateIdempotent payload.
    Ignores any trailing bytes (e.g. u64 seed). Returns None on failure.
    """
    try:
        offset = start_offset
        name, offset = _decode_borsh_string_at(data, offset)
        symbol, offset = _decode_borsh_string_at(data, offset)
        uri, offset = _decode_borsh_string_at(data, offset)
        return (name, symbol, uri)
    except Exception:
        return None


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN DECODER CLASS
# ═══════════════════════════════════════════════════════════════════════════════

class PumpfunDecoder:
    """
    Decodes Pump.fun transactions from raw instruction data or logs.
    
    Supports two methods:
    1. Log parsing (fast): Extract info from program logs
    2. Instruction decoding (robust): Parse raw instruction data via Borsh
    """
    
    @staticmethod
    def decode_create_instruction(
        instruction_data: bytes,
        accounts: List[str]
    ) -> Optional[CreateEventData]:
        """
        Decode a Create instruction from raw data.
        
        Args:
            instruction_data: Raw instruction data (base64 decoded)
            accounts: List of account public keys in instruction order
            
        Returns:
            CreateEventData if successful, None if decoding fails
        """
        try:
            if len(instruction_data) < 8:
                return None
            discriminator = instruction_data[:8]
            if discriminator not in CREATE_DISCRIMINATORS:
                logger.debug(f"Invalid discriminator: {discriminator.hex()}")
                return None

            # Robust streaming decode: name, symbol, uri only; ignore trailing bytes (e.g. u64 seed)
            payload = _decode_create_payload(instruction_data, 8)
            if payload is None:
                return None
            name, symbol, uri = payload

            # Extract accounts (mint = accounts[0], bonding_curve = accounts[2], creator at 7 or 8)
            if len(accounts) < 8:
                logger.warning(f"Not enough accounts: {len(accounts)}")
                return None
            
            mint = accounts[0]           # mint
            bonding_curve = accounts[2]  # bonding_curve
            # Creator is User at index 7 (legacy Create) or index 8 when 7 is token_program (CreateV2/Token-2022).
            # Never use a known program ID as creator (Token, Token-2022, ATA, System).
            KNOWN_PROGRAM_IDS = frozenset({
                TOKEN_PROGRAM_ID, TOKEN_2022_PROGRAM_ID,
                ASSOCIATED_TOKEN_PROGRAM_ID, SYSTEM_PROGRAM_ID, PUMPFUN_PROGRAM_ID,
            })
            acc7 = str(accounts[7]) if len(accounts) > 7 else ""
            acc8 = str(accounts[8]) if len(accounts) > 8 else ""
            if acc7 in (TOKEN_PROGRAM_ID, TOKEN_2022_PROGRAM_ID) and len(accounts) >= 9 and acc8 not in KNOWN_PROGRAM_IDS:
                creator = accounts[8]
            elif acc7 not in KNOWN_PROGRAM_IDS:
                creator = accounts[7]
            elif acc8 and acc8 not in KNOWN_PROGRAM_IDS:
                creator = accounts[8]
            else:
                creator = accounts[7]   # fallback (may be wrong if layout differs)
            
            return CreateEventData(
                name=name,
                symbol=symbol,
                uri=uri,
                mint=mint,
                bonding_curve=bonding_curve,
                creator=creator,
            )
            
        except Exception as e:
            logger.error(f"Failed to decode Create instruction: {e}")
            return None
    
    @staticmethod
    def decode_buy_instruction(
        instruction_data: bytes,
        accounts: List[str]
    ) -> Optional[BuyEventData]:
        """
        Decode a Buy instruction from raw data.
        
        Args:
            instruction_data: Raw instruction data (base64 decoded)
            accounts: List of account public keys in instruction order
            
        Returns:
            BuyEventData if successful, None if decoding fails
        """
        try:
            decoder = BorshDecoder(instruction_data)
            
            # Verify discriminator (Buy, BuyExactSolIn, BuyExactTokenOut)
            discriminator = decoder.read_discriminator()
            if discriminator not in BUY_DISCRIMINATORS:
                logger.debug(f"Invalid buy discriminator: {discriminator.hex()}")
                return None
            
            # Decode instruction arguments
            # Buy instruction: amount (u64), max_sol_cost (u64)
            token_amount = decoder.read_u64()
            max_sol_cost = decoder.read_u64()
            
            # Extract accounts
            if len(accounts) < 7:
                logger.warning(f"Not enough accounts for buy: {len(accounts)}")
                return None
            
            mint = accounts[2]           # mint
            bonding_curve = accounts[3]  # bonding_curve
            buyer = accounts[6]          # user (buyer)
            
            return BuyEventData(
                mint=mint,
                bonding_curve=bonding_curve,
                buyer=buyer,
                sol_amount=max_sol_cost,  # Note: actual amount may differ
                token_amount=token_amount,
            )
            
        except Exception as e:
            logger.error(f"Failed to decode Buy instruction: {e}")
            return None
    
    @staticmethod
    def is_create_log(logs: List[str]) -> bool:
        """
        Check if logs contain a Pump.fun Create instruction.
        
        Must verify it's within Pump.fun program context.
        Matches both legacy "Create" and current "CreateV2".
        """
        in_pumpfun_context = False
        
        for log in logs:
            if PUMPFUN_INVOKE_PATTERN in log:
                in_pumpfun_context = True
            elif "success" in log and PUMPFUN_PROGRAM_ID in log:
                in_pumpfun_context = False
            
            if in_pumpfun_context:
                stripped = log.strip()
                for pattern in CREATE_LOG_PATTERNS:
                    if stripped == pattern:
                        return True
        
        return False
    
    @staticmethod
    def is_buy_log(logs: List[str]) -> bool:
        """Check if logs contain a Buy instruction."""
        for pattern in BUY_LOG_PATTERNS:
            if any(pattern in log for log in logs):
                return True
        return False
    
    @staticmethod
    def decode_instruction_data(data: str) -> bytes:
        """
        Decode instruction data which may be base64 or base58 encoded.
        
        Solana RPC returns:
        - base64 when using "base64" encoding
        - base58 when using "jsonParsed" encoding for unparsed programs
        """
        import base58
        
        # Try base58 first (shorter strings, no padding issues)
        # Base58 alphabet doesn't include 0, O, I, l, +, /
        if len(data) < 100 and not any(c in data for c in '+/='):
            try:
                return base58.b58decode(data)
            except Exception:
                pass
        
        # Try base64 with padding fix
        try:
            # Add padding if needed (base64 strings must be multiples of 4)
            padded = data
            missing_padding = len(data) % 4
            if missing_padding:
                padded = data + '=' * (4 - missing_padding)
            return base64.b64decode(padded)
        except Exception:
            pass
        
        # Last resort - try base58 for any length
        try:
            return base58.b58decode(data)
        except Exception as e:
            raise ValueError(f"Could not decode data (tried base58 and base64): {e}")
    
    @classmethod
    def decode_transaction(
        cls,
        transaction: Dict[str, Any],
    ) -> Optional[CreateEventData | BuyEventData]:
        """
        Decode a full transaction to extract Pump.fun events.
        
        Args:
            transaction: Parsed transaction from RPC
            
        Returns:
            CreateEventData or BuyEventData if found, None otherwise
        """
        try:
            # Get logs first for quick check
            logs = transaction.get("meta", {}).get("logMessages", []) or []
            
            if cls.is_create_log(logs):
                return cls._extract_create_from_transaction(transaction)
            if cls.is_buy_log(logs):
                return cls._extract_buy_from_transaction(transaction)
            # Fallback: try Buy extraction even without log match (RPC log format can differ)
            return cls._extract_buy_from_transaction(transaction)
            
        except Exception as e:
            logger.error(f"Failed to decode transaction: {e}")
            return None
    
    @classmethod
    def _get_full_account_keys(cls, transaction: Dict[str, Any]) -> List[str]:
        """
        Build full account key list for the transaction.
        Includes message.accountKeys and meta.loadedAddresses (for v0 / versioned txs).
        Tries both camelCase and snake_case keys for loaded addresses.
        """
        message = transaction.get("transaction", {}).get("message", {})
        meta = transaction.get("meta", {}) or {}
        account_keys = list(message.get("accountKeys", []))
        if account_keys and isinstance(account_keys[0], dict):
            account_keys = [ak.get("pubkey", ak) for ak in account_keys]
        # loadedAddresses (camelCase) or loaded_addresses (snake_case)
        loaded = meta.get("loadedAddresses") or meta.get("loaded_addresses") or {}
        writable = loaded.get("writable") or loaded.get("writable_addresses") or []
        readonly = loaded.get("readonly") or loaded.get("readonly_addresses") or []
        return account_keys + list(writable) + list(readonly)

    @classmethod
    def _extract_create_from_transaction(
        cls,
        transaction: Dict[str, Any]
    ) -> Optional[CreateEventData]:
        """Extract Create event from a parsed transaction."""
        try:
            message = transaction.get("transaction", {}).get("message", {})
            instructions = message.get("instructions", [])
            account_keys = cls._get_full_account_keys(transaction)
            
            logger.debug(f"[DECODE] Transaction has {len(instructions)} instructions, {len(account_keys)} accounts")
            
            from app.pumpfun.constants import PUMPFUN_PROGRAM_ID
            CREATOR_KNOWN_PROGRAMS = frozenset({
                TOKEN_PROGRAM_ID, TOKEN_2022_PROGRAM_ID,
                ASSOCIATED_TOKEN_PROGRAM_ID, SYSTEM_PROGRAM_ID, PUMPFUN_PROGRAM_ID,
            })
            fail_reason = "no Pump.fun Create instruction found in transaction"

            def fix_creator_if_program(ev: CreateEventData) -> CreateEventData:
                """Use fee payer (account_keys[0]) as creator when decoded creator is a program."""
                if not account_keys or str(ev.creator) not in CREATOR_KNOWN_PROGRAMS:
                    return ev
                return CreateEventData(
                    name=ev.name, symbol=ev.symbol, uri=ev.uri,
                    mint=ev.mint, bonding_curve=ev.bonding_curve,
                    creator=account_keys[0],
                )

            for ix_idx, ix in enumerate(instructions):
                # Get program ID
                program_id_index = ix.get("programIdIndex", -1)
                
                # Check for parsed instruction format (inner instructions have programId directly)
                program_id = ix.get("programId")
                if not program_id and program_id_index >= 0 and program_id_index < len(account_keys):
                    program_id = account_keys[program_id_index]
                
                if not program_id:
                    continue
                    
                if program_id != PUMPFUN_PROGRAM_ID:
                    continue
                
                logger.debug(f"Found Pump.fun instruction at index {ix_idx}")
                
                # Get instruction data
                data = ix.get("data", "")
                if not data:
                    fail_reason = "top-level Pump.fun instruction has no data field"
                    continue
                
                try:
                    instruction_data = cls.decode_instruction_data(data)
                except Exception as e:
                    fail_reason = f"top-level instruction data decode failed: {e}"
                    continue
                
                # Check discriminator (support both legacy Create and CreateV2)
                if len(instruction_data) < 8:
                    fail_reason = f"top-level instruction data too short: {len(instruction_data)} bytes (need 8)"
                    continue
                disc = instruction_data[:8]
                if disc not in CREATE_DISCRIMINATORS:
                    fail_reason = f"top-level wrong discriminator: {disc.hex()}"
                    continue
                
                # Get accounts: RPC can return indices (int) or pubkey strings
                raw_accounts = ix.get("accounts", [])
                if raw_accounts and isinstance(raw_accounts[0], int):
                    ix_accounts = [account_keys[i] for i in raw_accounts if 0 <= i < len(account_keys)]
                else:
                    ix_accounts = [str(a) for a in raw_accounts]
                if len(ix_accounts) < 8:
                    fail_reason = f"top-level not enough accounts: {len(ix_accounts)} (need 8)"
                    continue
                logger.debug(f"Decoding Create with {len(ix_accounts)} accounts")
                event = cls.decode_create_instruction(instruction_data, ix_accounts)
                if event:
                    return fix_creator_if_program(event)
                fail_reason = "top-level payload decode failed (name/symbol/uri Borsh parse or not enough accounts)"
                continue
            
            # Also check inner instructions
            inner_instructions = transaction.get("meta", {}).get("innerInstructions", [])
            logger.debug(f"Checking {len(inner_instructions)} inner instruction groups")
            for inner in inner_instructions:
                for ix in inner.get("instructions", []):
                    program_id = ix.get("programId", "")
                    if program_id != PUMPFUN_PROGRAM_ID:
                        continue
                    
                    logger.debug(f"Found Pump.fun in inner instructions")
                    
                    data = ix.get("data", "")
                    if not data:
                        fail_reason = "inner Pump.fun instruction has no data field"
                        continue
                    
                    try:
                        instruction_data = cls.decode_instruction_data(data)
                    except Exception as e:
                        fail_reason = f"inner instruction data decode failed: {e}"
                        continue
                    
                    if len(instruction_data) < 8:
                        fail_reason = f"inner instruction data too short: {len(instruction_data)} bytes"
                        continue
                    disc = instruction_data[:8]
                    if disc not in CREATE_DISCRIMINATORS:
                        fail_reason = f"inner wrong discriminator: {disc.hex()}"
                        continue
                    
                    # Inner instruction "accounts" are indices into the full account list (Solana RPC)
                    # Skip out-of-range indices instead of clearing, so we can get 8 accounts when later indices are OOB
                    raw_accounts = ix.get("accounts", [])
                    ix_accounts = []
                    for a in raw_accounts:
                        if isinstance(a, int):
                            if 0 <= a < len(account_keys):
                                ix_accounts.append(account_keys[a])
                            # else: skip this index (versioned tx may have OOB refs if loadedAddresses missing)
                        else:
                            ix_accounts.append(str(a))
                    if len(ix_accounts) < 8:
                        fail_reason = f"inner not enough resolved accounts: {len(ix_accounts)} (need 8, have {len(account_keys)} tx accounts)"
                        continue
                    event = cls.decode_create_instruction(instruction_data, ix_accounts)
                    if event:
                        return fix_creator_if_program(event)
                    fail_reason = "inner payload decode failed (name/symbol/uri Borsh parse or not enough accounts)"
            
            logger.warning(f"Create decode failed: {fail_reason}")
            return None
            
        except Exception as e:
            logger.error(f"Failed to extract Create from transaction: {e}")
            return None
    
    @classmethod
    def _extract_buy_from_transaction(
        cls,
        transaction: Dict[str, Any]
    ) -> Optional[BuyEventData]:
        """Extract Buy event from a parsed transaction (top-level and inner instructions)."""
        try:
            account_keys = cls._get_full_account_keys(transaction)
            message = transaction.get("transaction", {}).get("message", {})
            instructions = message.get("instructions", [])
            from app.pumpfun.constants import PUMPFUN_PROGRAM_ID

            def try_buy_instruction(ix: dict, keys: List[str]) -> Optional[BuyEventData]:
                data = ix.get("data", "")
                if not data:
                    return None
                try:
                    instruction_data = cls.decode_instruction_data(data)
                except Exception:
                    return None
                if len(instruction_data) < 8 or instruction_data[:8] not in BUY_DISCRIMINATORS:
                    return None
                raw_accounts = ix.get("accounts", [])
                if raw_accounts and isinstance(raw_accounts[0], int):
                    ix_accounts = [keys[i] for i in raw_accounts if 0 <= i < len(keys)]
                else:
                    ix_accounts = [str(a) for a in raw_accounts]
                if len(ix_accounts) < 7:
                    return None
                return cls.decode_buy_instruction(instruction_data, ix_accounts)

            # Top-level instructions
            for ix in instructions:
                program_id_index = ix.get("programIdIndex", -1)
                program_id = ix.get("programId")
                if not program_id and 0 <= program_id_index < len(account_keys):
                    program_id = account_keys[program_id_index]
                if program_id != PUMPFUN_PROGRAM_ID:
                    continue
                ev = try_buy_instruction(ix, account_keys)
                if ev:
                    return ev

            # Inner instructions (Buy is often CPI from router/jupiter)
            inner_instructions = transaction.get("meta", {}).get("innerInstructions", [])
            for inner in inner_instructions:
                for ix in inner.get("instructions", []):
                    if ix.get("programId") != PUMPFUN_PROGRAM_ID:
                        continue
                    ev = try_buy_instruction(ix, account_keys)
                    if ev:
                        return ev

            return None
        except Exception as e:
            logger.error(f"Failed to extract Buy from transaction: {e}")
            return None


# ═══════════════════════════════════════════════════════════════════════════════
# HELPER FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════════

def parse_create_from_logs(
    logs: List[str],
    account_keys: List[str]
) -> Optional[Dict[str, str]]:
    """
    Quick extraction of Create event data from logs (less robust but faster).
    
    This is useful for the WebSocket path where we get logs immediately
    but may not have full instruction data.
    
    Args:
        logs: Program log messages
        account_keys: All account keys from the transaction
        
    Returns:
        Dict with mint, creator if found, None otherwise
    """
    if not any(CREATE_LOG_PATTERN in log for log in logs):
        return None
    
    # For log-based parsing, we rely on account order being consistent
    # This is less reliable than full instruction decoding
    # In production, prefer decode_create_instruction when possible
    
    # The mint is typically the first new account created
    # The creator is typically the fee payer
    
    # This is a simplified extraction - full decoding is more reliable
    return None  # Implement if needed for speed optimization
