"""
Trade execution service: quote, buy, sell via RPC + Jupiter Lite + signing.

Uses same flow as smart-goat: priority fee -> quote -> swap tx -> sign -> send -> confirm.
"""

import base58
import logging
from typing import Any, Optional

from solders.keypair import Keypair

from trading.core.exceptions import InsufficientBalanceError, QuoteError, TradeExecutionError
from trading.core.providers.jupiter import JupiterLiteProvider, WSOL_MINT
from trading.core.signing import sign_swap_transaction

logger = logging.getLogger(__name__)


class TradeService:
    """Execute buy/sell using RPC (Helius) and Jupiter Lite."""

    def __init__(
        self,
        rpc: Any,  # RpcProvider
        jupiter: JupiterLiteProvider,
    ):
        self._rpc = rpc
        self._jupiter = jupiter

    def _keypair_from_private_key(self, private_key_base58: str) -> Keypair:
        try:
            secret = base58.b58decode(private_key_base58)
            return Keypair.from_bytes(secret)
        except Exception as e:
            raise TradeExecutionError(f"Invalid wallet key: {e}") from e

    async def get_balance(self, public_key: str) -> float:
        """SOL balance for address (SOL)."""
        return await self._rpc.get_balance(public_key)

    async def execute_buy(
        self,
        wallet_private_key_base58: str,
        token_mint: str,
        amount_sol: float,
        slippage_bps: Optional[int] = None,
        confirm_timeout_seconds: int = 60,
    ) -> dict[str, Any]:
        """
        Buy token with SOL. Returns dict with success, signature, output_amount (tokens), error.
        """
        keypair = self._keypair_from_private_key(wallet_private_key_base58)
        public_key = str(keypair.pubkey())

        balance_sol = await self.get_balance(public_key)
        if balance_sol < amount_sol:
            raise InsufficientBalanceError(
                f"Insufficient SOL: {balance_sol:.4f} < {amount_sol}"
            )

        amount_lamports = int(amount_sol * 1_000_000_000)
        priority_fee = await self._rpc.get_priority_fee_estimate()

        quote = await self._jupiter.get_quote(
            input_mint=WSOL_MINT,
            output_mint=token_mint,
            amount_lamports=amount_lamports,
            slippage_bps=slippage_bps,
        )
        swap_tx_b64 = await self._jupiter.get_swap_transaction(
            quote_response=quote,
            user_public_key=public_key,
            prioritization_fee_lamports=priority_fee,
        )
        signed_tx = sign_swap_transaction(swap_tx_b64, keypair)

        signature = await self._rpc.send_transaction(signed_tx, skip_preflight=True)
        logger.info("Buy tx submitted: %s", signature)

        confirmed = await self._rpc.confirm_transaction(
            signature, timeout_seconds=confirm_timeout_seconds
        )
        if not confirmed:
            return {
                "success": False,
                "signature": signature,
                "output_amount": int(quote.get("outAmount", 0)),
                "error": "Confirmation timeout or failed",
            }
        return {
            "success": True,
            "signature": signature,
            "output_amount": int(quote.get("outAmount", 0)),
        }

    async def execute_sell(
        self,
        wallet_private_key_base58: str,
        token_mint: str,
        amount_tokens: float,
        token_decimals: int = 6,
        slippage_bps: Optional[int] = None,
        confirm_timeout_seconds: int = 60,
    ) -> dict[str, Any]:
        """
        Sell token for SOL. amount_tokens in human units; converted to smallest units.
        """
        keypair = self._keypair_from_private_key(wallet_private_key_base58)
        public_key = str(keypair.pubkey())

        amount_smallest = int(amount_tokens * (10**token_decimals))
        priority_fee = await self._rpc.get_priority_fee_estimate()

        quote = await self._jupiter.get_quote(
            input_mint=token_mint,
            output_mint=WSOL_MINT,
            amount_lamports=amount_smallest,
            slippage_bps=slippage_bps,
        )
        swap_tx_b64 = await self._jupiter.get_swap_transaction(
            quote_response=quote,
            user_public_key=public_key,
            prioritization_fee_lamports=priority_fee,
        )
        signed_tx = sign_swap_transaction(swap_tx_b64, keypair)

        signature = await self._rpc.send_transaction(signed_tx, skip_preflight=True)
        logger.info("Sell tx submitted: %s", signature)

        confirmed = await self._rpc.confirm_transaction(
            signature, timeout_seconds=confirm_timeout_seconds
        )
        if not confirmed:
            return {
                "success": False,
                "signature": signature,
                "output_amount": int(quote.get("outAmount", 0)),
                "error": "Confirmation timeout or failed",
            }
        return {
            "success": True,
            "signature": signature,
            "output_amount": int(quote.get("outAmount", 0)),
        }
