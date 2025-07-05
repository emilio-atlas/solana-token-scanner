"""
RPC layer interface for trading.

Implementations (e.g. Helius) provide balance, send/confirm transaction, priority fee.
"""

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class RpcProvider(Protocol):
    """Interface for Solana RPC: balance, send, confirm, priority fee."""

    async def get_balance(self, public_key: str) -> float:
        """Return SOL balance for address (in SOL, not lamports)."""
        ...

    async def send_transaction(self, signed_tx: Any, *, skip_preflight: bool = True) -> str:
        """Submit signed VersionedTransaction; return signature string."""
        ...

    async def confirm_transaction(self, signature: str, timeout_seconds: int = 60) -> bool:
        """Poll until confirmed/finalized or err or timeout. Return True if confirmed."""
        ...

    async def get_priority_fee_estimate(self) -> int:
        """Return priority fee (lamports/microlamports per CU as used by Jupiter). Fallback to config default."""
        ...

    async def close(self) -> None:
        """Release RPC client resources. No-op if not needed."""
        pass
