"""
Jupiter Lite API provider for trading.

Quote: GET lite-api.jup.ag/swap/v1/quote
Swap:  POST lite-api.jup.ag/swap/v1/swap
Returns base64 swapTransaction; caller signs with solders and sends via RPC.
"""

import logging
from typing import Any, Optional

import aiohttp

from trading.core.config import get_trading_settings
from trading.core.exceptions import QuoteError, SwapBuildError

logger = logging.getLogger(__name__)

JUPITER_LITE_QUOTE = "https://lite-api.jup.ag/swap/v1/quote"
JUPITER_LITE_SWAP = "https://lite-api.jup.ag/swap/v1/swap"

# WSOL mint
WSOL_MINT = "So11111111111111111111111111111111111111112"


class JupiterLiteProvider:
    """Jupiter Lite: get_quote, get_swap_transaction (base64)."""

    def __init__(
        self,
        quote_url: str = JUPITER_LITE_QUOTE,
        swap_url: str = JUPITER_LITE_SWAP,
        default_slippage_bps: Optional[int] = None,
    ):
        self.quote_url = quote_url
        self.swap_url = swap_url
        settings = get_trading_settings()
        self.default_slippage_bps = (
            default_slippage_bps
            if default_slippage_bps is not None
            else getattr(settings, "default_slippage_bps", 300)
        )

    async def get_quote(
        self,
        input_mint: str,
        output_mint: str,
        amount_lamports: int,
        slippage_bps: Optional[int] = None,
    ) -> dict[str, Any]:
        """
        GET quote from Jupiter Lite.
        amount_lamports: token/SOL amount in smallest units (lamports for SOL).
        Returns raw quote response for swap.
        """
        bps = slippage_bps if slippage_bps is not None else self.default_slippage_bps
        url = (
            f"{self.quote_url}?inputMint={input_mint}&outputMint={output_mint}"
            f"&amount={amount_lamports}&slippageBps={bps}"
        )
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status != 200:
                        text = await resp.text()
                        raise QuoteError(f"Quote HTTP {resp.status}: {text[:200]}")
                    data = await resp.json()
            if data.get("error") or data.get("errorCode"):
                raise QuoteError(data.get("error", data.get("errorCode", "Unknown quote error")))
            return data
        except QuoteError:
            raise
        except Exception as e:
            logger.exception("get_quote failed")
            raise QuoteError(f"get_quote failed: {e}") from e

    async def get_swap_transaction(
        self,
        quote_response: dict[str, Any],
        user_public_key: str,
        prioritization_fee_lamports: int,
        *,
        wrap_and_unwrap_sol: bool = True,
        dynamic_compute_unit_limit: bool = True,
    ) -> str:
        """
        POST swap to Jupiter Lite; return base64-encoded swapTransaction.
        Caller must decode, sign with solders, then send via RPC.
        """
        body = {
            "quoteResponse": quote_response,
            "userPublicKey": user_public_key,
            "wrapAndUnwrapSol": wrap_and_unwrap_sol,
            "dynamicComputeUnitLimit": dynamic_compute_unit_limit,
            "prioritizationFeeLamports": prioritization_fee_lamports,
        }
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.swap_url, json=body, timeout=aiohttp.ClientTimeout(total=15)
                ) as resp:
                    if resp.status != 200:
                        text = await resp.text()
                        raise SwapBuildError(f"Swap HTTP {resp.status}: {text[:200]}")
                    data = await resp.json()
            if data.get("error"):
                raise SwapBuildError(data.get("error", "Unknown swap error"))
            swap_tx = data.get("swapTransaction")
            if not swap_tx:
                raise SwapBuildError("No swapTransaction in response")
            return swap_tx
        except SwapBuildError:
            raise
        except Exception as e:
            logger.exception("get_swap_transaction failed")
            raise SwapBuildError(f"get_swap_transaction failed: {e}") from e
