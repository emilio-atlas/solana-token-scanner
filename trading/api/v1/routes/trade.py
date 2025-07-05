"""
Trade routes: quote, buy, sell.

Quote uses Jupiter Lite only. Buy/sell require RPC + Jupiter + wallet key
(for testing: private_key_base58 in body; production will use wallet_id + encrypted storage).
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from trading.api.v1.deps import get_jupiter, get_trade_service
from trading.core.exceptions import (
    ConfigurationError,
    InsufficientBalanceError,
    QuoteError,
    SwapBuildError,
    TradeExecutionError,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/trade", tags=["trade"])


from pydantic import BaseModel


class QuoteRequestModel(BaseModel):
    input_mint: str
    output_mint: str
    amount_lamports: int
    slippage_bps: Optional[int] = None


class BuyRequestModel(BaseModel):
    token_mint: str
    amount_sol: float
    slippage_bps: Optional[int] = None
    private_key_base58: Optional[str] = None


class SellRequestModel(BaseModel):
    token_mint: str
    amount_tokens: float
    token_decimals: int = 6
    slippage_bps: Optional[int] = None
    private_key_base58: Optional[str] = None


@router.post("/quote")
async def trade_quote(
    body: QuoteRequestModel,
    jupiter=Depends(get_jupiter),
):
    """Get Jupiter Lite quote (no execution)."""
    try:
        quote = await jupiter.get_quote(
            input_mint=body.input_mint,
            output_mint=body.output_mint,
            amount_lamports=body.amount_lamports,
            slippage_bps=body.slippage_bps,
        )
        return {"quote": quote}
    except QuoteError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/buy")
async def trade_buy(
    body: BuyRequestModel,
    trade_service=Depends(get_trade_service),
):
    """Execute buy (SOL -> token). Requires private_key_base58 in body for now (testing)."""
    if trade_service is None:
        raise HTTPException(
            status_code=503,
            detail="Trading not configured (set HELIUS_HTTPS_URL or HELIUS_API_KEY)",
        )
    if not body.private_key_base58:
        raise HTTPException(
            status_code=400,
            detail="private_key_base58 required (production will use wallet_id)",
        )
    try:
        result = await trade_service.execute_buy(
            wallet_private_key_base58=body.private_key_base58,
            token_mint=body.token_mint,
            amount_sol=body.amount_sol,
            slippage_bps=body.slippage_bps,
        )
        return result
    except (QuoteError, SwapBuildError, TradeExecutionError) as e:
        raise HTTPException(status_code=400, detail=str(e))
    except InsufficientBalanceError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ConfigurationError as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.post("/sell")
async def trade_sell(
    body: SellRequestModel,
    trade_service=Depends(get_trade_service),
):
    """Execute sell (token -> SOL). Requires private_key_base58 in body for now."""
    if trade_service is None:
        raise HTTPException(
            status_code=503,
            detail="Trading not configured (set HELIUS_HTTPS_URL or HELIUS_API_KEY)",
        )
    if not body.private_key_base58:
        raise HTTPException(
            status_code=400,
            detail="private_key_base58 required (production will use wallet_id)",
        )
    try:
        result = await trade_service.execute_sell(
            wallet_private_key_base58=body.private_key_base58,
            token_mint=body.token_mint,
            amount_tokens=body.amount_tokens,
            token_decimals=body.token_decimals,
            slippage_bps=body.slippage_bps,
        )
        return result
    except (QuoteError, SwapBuildError, TradeExecutionError) as e:
        raise HTTPException(status_code=400, detail=str(e))
    except InsufficientBalanceError as e:
        raise HTTPException(status_code=400, detail=str(e))
