"""
Trading service for executing swaps and managing transactions.
"""

import base64
import logging
from decimal import Decimal
from typing import Optional

import httpx
from solders.keypair import Keypair
from solders.transaction import VersionedTransaction

from app.database.connection import DatabasePool
from app.services.wallet_manager import WalletManager
from app.services.trading_settings import TradingSettingsService

logger = logging.getLogger(__name__)


class TradingService:
    """Execute trades and track transactions."""
    
    def __init__(self, db: DatabasePool, wallet_manager: WalletManager, settings_service: TradingSettingsService, rpc_url: Optional[str] = None):
        self.db = db
        self.wallet_manager = wallet_manager
        self.settings_service = settings_service
        self.jupiter_api_url = "https://quote-api.jup.ag/v6"
        # Use Helius RPC if available, otherwise fallback to public RPC
        self.rpc_url = rpc_url or "https://api.mainnet-beta.solana.com"
    
    async def execute_buy_transaction(
        self,
        user_id: int,
        token_address: str,
        amount_sol: float,
        chain: str = "solana",
        slippage_bps: Optional[int] = None,
        token_symbol: Optional[str] = None,
        token_name: Optional[str] = None,
    ) -> dict:
        """
        Execute a buy transaction: prepare, sign, and send to Solana network.
        
        Returns:
            dict with tx_hash, status, and transaction details
        """
        # Get user's default wallet
        logger.info(f"[TradingService] Getting default wallet for user {user_id}")
        wallet = await self.wallet_manager.get_default_wallet(user_id)
        if not wallet:
            logger.error(f"[TradingService] No default wallet found for user {user_id}")
            raise ValueError("No default wallet found. Please link a wallet first.")
        
        logger.info(f"[TradingService] Wallet found: {wallet.get('wallet_address', 'N/A')[:8]}..., verified={wallet.get('verification_status')}, has_key={wallet.get('has_private_key', False)}")
        
        if wallet["verification_status"] != "verified":
            logger.warning(f"[TradingService] Wallet not verified: {wallet.get('verification_status')}")
            raise ValueError("Wallet not verified. Please verify your wallet first.")
        
        if not wallet.get("has_private_key"):
            logger.warning(f"[TradingService] Wallet has no private key stored")
            raise ValueError("Wallet has no stored private key. Use /createwallet or /importwallet to add a wallet with private key.")
        
        # Get slippage from settings
        if slippage_bps is None:
            settings = await self.settings_service.get_settings(user_id)
            slippage_bps = int(settings["slippage_tolerance"] * 100)  # Convert % to basis points
        
        # Get quote from Jupiter
        logger.info(f"[TradingService] Getting Jupiter quote: {amount_sol} SOL -> {token_address[:8]}...")
        quote = await self._get_jupiter_quote(
            input_mint="So11111111111111111111111111111111111111112",  # SOL
            output_mint=token_address,
            amount=int(amount_sol * 1e9),  # Convert SOL to lamports
            slippage_bps=slippage_bps,
        )
        logger.info(f"[TradingService] Jupiter quote received: outAmount={quote.get('outAmount', 'N/A')}")
        
        # Get swap transaction from Jupiter
        logger.info(f"[TradingService] Getting Jupiter swap transaction...")
        swap_tx_response = await self._get_jupiter_swap_transaction(
            quote=quote,
            user_public_key=wallet["wallet_address"],
            slippage_bps=slippage_bps,
        )
        
        # Decode and sign transaction
        swap_transaction = swap_tx_response.get("swapTransaction")
        if not swap_transaction:
            logger.error("[TradingService] Jupiter API did not return swap transaction")
            raise ValueError("Jupiter API did not return swap transaction")
        
        logger.info(f"[TradingService] Swap transaction received, length: {len(swap_transaction)} chars")
        
        # Get keypair for signing
        logger.info(f"[TradingService] Getting keypair for wallet {wallet['id']}...")
        keypair = await self.wallet_manager.get_keypair(user_id, wallet["id"])
        logger.info(f"[TradingService] Keypair retrieved successfully")
        
        # Decode transaction from base64
        try:
            logger.info(f"[TradingService] Decoding transaction from base64...")
            transaction_bytes = base64.b64decode(swap_transaction)
            transaction = VersionedTransaction.from_bytes(transaction_bytes)
            logger.info(f"[TradingService] Transaction decoded successfully")
        except Exception as e:
            logger.error(f"[TradingService] Failed to decode transaction: {e}", exc_info=True)
            raise ValueError(f"Invalid transaction format: {e}")
        
        # Sign transaction
        logger.info(f"[TradingService] Signing transaction...")
        transaction.sign([keypair])
        logger.info(f"[TradingService] Transaction signed successfully")
        
        # Send transaction to Solana network
        logger.info(f"[TradingService] Sending transaction to Solana network...")
        tx_hash = await self._send_transaction(transaction)
        logger.info(f"[TradingService] Transaction sent: {tx_hash}")
        
        # Calculate token amount and price
        out_amount = int(quote.get("outAmount", 0))
        output_decimals = quote.get("outputDecimals", 9)  # Default to 9 if not provided
        token_amount = Decimal(out_amount) / Decimal(10 ** output_decimals)
        price_per_token = Decimal(amount_sol) / token_amount if token_amount > 0 else Decimal(0)
        
        # Record transaction in database
        transaction_id = await self.record_transaction(
            user_id=user_id,
            wallet_id=wallet["id"],
            transaction_type="buy",
            chain=chain,
            token_address=token_address,
            token_symbol=token_symbol,
            token_name=token_name,
            amount_sol=Decimal(str(amount_sol)),
            token_amount=token_amount,
            price_per_token=price_per_token,
            tx_hash=tx_hash,
            slippage_used=float(slippage_bps) / 100,
            status="pending",
        )
        
        return {
            "tx_hash": tx_hash,
            "status": "pending",
            "transaction_id": transaction_id,
            "amount_sol": amount_sol,
            "token_amount": float(token_amount),
            "token_address": token_address,
            "estimated_output": out_amount,
            "price_impact": quote.get("priceImpactPct", 0),
        }
    
    async def _send_transaction(self, transaction: VersionedTransaction) -> str:
        """Send signed transaction to Solana network and return transaction hash."""
        # Serialize transaction
        tx_bytes = bytes(transaction)
        tx_base64 = base64.b64encode(tx_bytes).decode()
        
        # Send via RPC
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                self.rpc_url,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "sendTransaction",
                    "params": [
                        tx_base64,
                        {
                            "encoding": "base64",
                            "skipPreflight": False,
                            "maxRetries": 3,
                        },
                    ],
                },
            )
            response.raise_for_status()
            result = response.json()
            
            if "error" in result:
                error_msg = result["error"].get("message", "Unknown error")
                logger.error(f"RPC error: {error_msg}")
                raise ValueError(f"Transaction failed: {error_msg}")
            
            tx_hash = result.get("result")
            if not tx_hash:
                raise ValueError("No transaction hash returned from RPC")
            
            logger.info(f"Transaction sent: {tx_hash}")
            return tx_hash
    
    async def prepare_buy_transaction(
        self,
        user_id: int,
        token_address: str,
        amount_sol: float,
        chain: str = "solana",
        slippage_bps: Optional[int] = None,
    ) -> dict:
        """
        Prepare a buy transaction using Jupiter API (for preview/confirmation).
        
        Returns:
            dict with quote, swap_transaction, and instructions for signing
        """
        # Get user's default wallet
        wallet = await self.wallet_manager.get_default_wallet(user_id)
        if not wallet:
            raise ValueError("No default wallet found. Please link a wallet first.")
        
        if wallet["verification_status"] != "verified":
            raise ValueError("Wallet not verified. Please verify your wallet first.")
        
        # Get slippage from settings
        if slippage_bps is None:
            settings = await self.settings_service.get_settings(user_id)
            slippage_bps = int(settings["slippage_tolerance"] * 100)  # Convert % to basis points
        
        # Get quote from Jupiter
        quote = await self._get_jupiter_quote(
            input_mint="So11111111111111111111111111111111111111112",  # SOL
            output_mint=token_address,
            amount=int(amount_sol * 1e9),  # Convert SOL to lamports
            slippage_bps=slippage_bps,
        )
        
        # Get swap transaction
        swap_tx = await self._get_jupiter_swap_transaction(
            quote=quote,
            user_public_key=wallet["wallet_address"],
            slippage_bps=slippage_bps,
        )
        
        return {
            "quote": quote,
            "swap_transaction": swap_tx,
            "wallet_address": wallet["wallet_address"],
            "amount_sol": amount_sol,
            "token_address": token_address,
            "estimated_output": quote.get("outAmount", 0),
            "price_impact": quote.get("priceImpactPct", 0),
        }
    
    async def _get_jupiter_quote(
        self,
        input_mint: str,
        output_mint: str,
        amount: int,
        slippage_bps: int,
    ) -> dict:
        """Get quote from Jupiter API."""
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                f"{self.jupiter_api_url}/quote",
                params={
                    "inputMint": input_mint,
                    "outputMint": output_mint,
                    "amount": amount,
                    "slippageBps": slippage_bps,
                },
            )
            response.raise_for_status()
            return response.json()
    
    async def _get_jupiter_swap_transaction(
        self,
        quote: dict,
        user_public_key: str,
        slippage_bps: int,
    ) -> dict:
        """Get swap transaction from Jupiter API."""
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{self.jupiter_api_url}/swap",
                json={
                    "quoteResponse": quote,
                    "userPublicKey": user_public_key,
                    "slippageBps": slippage_bps,
                    "wrapAndUnwrapSol": True,
                    "dynamicComputeUnitLimit": True,
                    "prioritizationFeeLamports": "auto",
                },
            )
            response.raise_for_status()
            return response.json()
    
    async def record_transaction(
        self,
        user_id: int,
        wallet_id: int,
        transaction_type: str,
        chain: str,
        token_address: str,
        token_symbol: Optional[str],
        token_name: Optional[str],
        amount_sol: Decimal,
        token_amount: Decimal,
        price_per_token: Decimal,
        tx_hash: str,
        slippage_used: Optional[float] = None,
        status: str = "pending",
    ) -> int:
        """Record a transaction in the database."""
        transaction_id = await self.db.fetchval(
            """
            INSERT INTO trading_transactions
            (user_id, wallet_id, transaction_type, chain, token_address, token_symbol,
             token_name, amount_sol, token_amount, price_per_token, tx_hash,
             slippage_used, status)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
            RETURNING id
            """,
            user_id,
            wallet_id,
            transaction_type,
            chain,
            token_address.lower(),
            token_symbol,
            token_name,
            amount_sol,
            token_amount,
            price_per_token,
            tx_hash,
            slippage_used,
            status,
        )
        
        # Update wallet last used
        await self.wallet_manager.update_wallet_last_used(wallet_id)
        
        return transaction_id
    
    async def confirm_transaction(self, tx_hash: str) -> bool:
        """Mark transaction as confirmed."""
        result = await self.db.execute(
            """
            UPDATE trading_transactions
            SET status = 'confirmed', confirmed_at = NOW()
            WHERE tx_hash = $1
            """,
            tx_hash,
        )
        return "UPDATE 1" in result
    
    async def get_user_transactions(
        self,
        user_id: int,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        """Get user's trading transactions."""
        rows = await self.db.fetch(
            """
            SELECT id, transaction_type, chain, token_address, token_symbol,
                   amount_sol, token_amount, price_per_token, tx_hash, status,
                   created_at, confirmed_at
            FROM trading_transactions
            WHERE user_id = $1
            ORDER BY created_at DESC
            LIMIT $2 OFFSET $3
            """,
            user_id,
            limit,
            offset,
        )
        
        return [dict(row) for row in rows]
    
    async def get_user_pnl(self, user_id: int) -> dict:
        """
        Calculate user's PnL summary.
        
        Returns:
            dict with total_pnl, total_trades, win_rate, etc.
        """
        # Get all confirmed transactions grouped by token
        transactions = await self.db.fetch(
            """
            SELECT transaction_type, token_address, token_symbol,
                   amount_sol, token_amount, price_per_token, created_at
            FROM trading_transactions
            WHERE user_id = $1 AND status = 'confirmed'
            ORDER BY created_at ASC
            """,
            user_id,
        )
        
        # Calculate PnL per token (FIFO method)
        holdings: dict[str, list] = {}  # token_address -> list of buys
        pnl_by_token: dict[str, float] = {}
        
        total_invested = 0.0
        total_realized_pnl = 0.0
        
        for tx in transactions:
            token_addr = tx["token_address"]
            tx_type = tx["transaction_type"]
            
            if tx_type == "buy":
                if token_addr not in holdings:
                    holdings[token_addr] = []
                holdings[token_addr].append({
                    "amount": float(tx["token_amount"]),
                    "cost_sol": float(tx["amount_sol"]),
                    "price": float(tx["price_per_token"]),
                })
                total_invested += float(tx["amount_sol"])
            
            elif tx_type == "sell":
                if token_addr not in holdings or not holdings[token_addr]:
                    continue
                
                sell_amount = float(tx["token_amount"])
                sell_revenue = float(tx["amount_sol"])
                
                # FIFO: match against oldest buys first
                remaining_to_sell = sell_amount
                cost_basis = 0.0
                
                while remaining_to_sell > 0 and holdings[token_addr]:
                    buy = holdings[token_addr][0]
                    
                    if buy["amount"] <= remaining_to_sell:
                        # Use entire buy
                        cost_basis += buy["cost_sol"]
                        remaining_to_sell -= buy["amount"]
                        holdings[token_addr].pop(0)
                    else:
                        # Partial buy
                        ratio = remaining_to_sell / buy["amount"]
                        cost_basis += buy["cost_sol"] * ratio
                        buy["amount"] -= remaining_to_sell
                        buy["cost_sol"] -= buy["cost_sol"] * ratio
                        remaining_to_sell = 0
                
                realized_pnl = sell_revenue - cost_basis
                total_realized_pnl += realized_pnl
                
                if token_addr not in pnl_by_token:
                    pnl_by_token[token_addr] = 0.0
                pnl_by_token[token_addr] += realized_pnl
        
        # Calculate unrealized PnL (current value of holdings)
        # This would require current token prices - for now, return realized only
        
        total_trades = len(transactions)
        buy_trades = sum(1 for tx in transactions if tx["transaction_type"] == "buy")
        sell_trades = sum(1 for tx in transactions if tx["transaction_type"] == "sell")
        
        return {
            "total_invested": total_invested,
            "total_realized_pnl": total_realized_pnl,
            "total_realized_pnl_percent": (total_realized_pnl / total_invested * 100) if total_invested > 0 else 0,
            "total_trades": total_trades,
            "buy_trades": buy_trades,
            "sell_trades": sell_trades,
            "win_rate": (sell_trades / buy_trades * 100) if buy_trades > 0 else 0,
            "pnl_by_token": pnl_by_token,
            "active_holdings": len(holdings),
        }
