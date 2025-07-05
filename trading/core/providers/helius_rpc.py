"""
Helius RPC provider for trading.

Uses solana-py AsyncClient for send/confirm/balance; JSON-RPC for getPriorityFeeEstimate.
Aligns with smart-goat flow: same confirmation loop and TxOpts.
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional

import aiohttp
from solders.pubkey import Pubkey
from solders.signature import Signature
from solana.rpc.async_api import AsyncClient
from solana.rpc.commitment import Confirmed
from solana.rpc.types import TxOpts

from trading.core.config import get_helius_rpc_url, get_trading_settings
from trading.core.exceptions import ConfigurationError, RpcError

logger = logging.getLogger(__name__)

# Program ID for priority fee estimate (pump.fun; same as smart-goat)
PUMP_FUN_PROGRAM_ID = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
LAMPORTS_PER_SOL = 1_000_000_000


class HeliusRpcProvider:
    """Helius RPC: balance, send_transaction, confirm_transaction, get_priority_fee_estimate."""

    def __init__(self, rpc_url: Optional[str] = None):
        self._rpc_url = rpc_url or get_helius_rpc_url()
        if not self._rpc_url:
            raise ConfigurationError(
                "Helius RPC URL not set. Set HELIUS_HTTPS_URL or HELIUS_API_KEY in .env"
            )
        self._client: Optional[AsyncClient] = None

    def _client_sync(self) -> AsyncClient:
        if self._client is None:
            self._client = AsyncClient(self._rpc_url, commitment=Confirmed)
        return self._client

    @property
    def client(self) -> AsyncClient:
        return self._client_sync()

    async def get_balance(self, public_key: str) -> float:
        """Return SOL balance for address (in SOL)."""
        try:
            resp = await self.client.get_balance(Pubkey.from_string(public_key))
            if resp.value is None:
                raise RpcError("get_balance returned None")
            lamports = resp.value
            return lamports / LAMPORTS_PER_SOL
        except Exception as e:
            logger.exception("get_balance failed for %s", public_key[:8])
            raise RpcError(f"get_balance failed: {e}") from e

    async def send_transaction(self, signed_tx, *, skip_preflight: bool = True) -> str:
        """Submit signed VersionedTransaction; return signature string."""
        try:
            opts = TxOpts(
                skip_preflight=skip_preflight,
                max_retries=5,
                preflight_commitment=Confirmed,
            )
            tx_resp = await self.client.send_transaction(signed_tx, opts=opts)
            sig = tx_resp.value
            if sig is None:
                raise RpcError("send_transaction returned no signature")
            return str(sig)
        except Exception as e:
            logger.exception("send_transaction failed")
            raise RpcError(f"send_transaction failed: {e}") from e

    async def confirm_transaction(self, signature: str, timeout_seconds: int = 60) -> bool:
        """Poll get_signature_statuses every 0.5s until confirmed/finalized or err or timeout."""
        sig_obj = Signature.from_string(signature)
        start = datetime.utcnow()
        check_interval = 0.5

        while (datetime.utcnow() - start).total_seconds() < timeout_seconds:
            await asyncio.sleep(check_interval)
            try:
                status_resp = await self.client.get_signature_statuses(
                    [sig_obj], search_transaction_history=True
                )
                if status_resp.value is None or len(status_resp.value) == 0:
                    continue
                status = status_resp.value[0]
                if status is None:
                    continue
                if status.err is not None:
                    logger.error("Transaction failed: %s", status.err)
                    return False
                if status.confirmation_status:
                    status_str = str(status.confirmation_status).lower()
                    if "confirmed" in status_str or "finalized" in status_str:
                        return True
            except Exception as e:
                logger.warning("confirm_transaction status check error: %s", e)
                continue

        logger.warning("confirm_transaction timeout after %ss", timeout_seconds)
        return False

    async def get_priority_fee_estimate(self) -> int:
        """Helius getPriorityFeeEstimate; return high or fallback (lamports/microlamports as used by Jupiter)."""
        settings = get_trading_settings()
        fallback = getattr(
            settings, "priority_fee_fallback_lamports", 100_000
        )
        try:
            payload = {
                "jsonrpc": "2.0",
                "id": "1",
                "method": "getPriorityFeeEstimate",
                "params": [
                    {
                        "accountKeys": [PUMP_FUN_PROGRAM_ID],
                        "options": {"includeAllPriorityFeeLevels": True},
                    }
                ],
            }
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self._rpc_url, json=payload, timeout=aiohttp.ClientTimeout(total=5)
                ) as resp:
                    data = await resp.json()
            result = data.get("result")
            if not result:
                return fallback
            levels = result.get("priorityFeeLevels") or result.get("priorityFeeLevel") or {}
            fee = levels.get("high")
            if fee is not None:
                return int(fee)
            return fallback
        except Exception as e:
            logger.warning("get_priority_fee_estimate failed: %s, using fallback %s", e, fallback)
            return fallback

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None
