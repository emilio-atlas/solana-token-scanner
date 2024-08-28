"""
Helius API provider for Solana blockchain forensics.

Helius provides enhanced Solana RPC endpoints with:
- Transaction history and parsing
- Wallet analysis
- Token holder data
- Real-time WebSocket updates

Used for deep forensic analysis that Birdeye doesn't provide:
- First buyer detection with precise block timing
- Bundle/insider wallet detection
- Dev wallet transaction history
- Funding source tracing
"""

import logging
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

import aiohttp
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.exceptions import ProviderError


logger = logging.getLogger(__name__)


# Helius RPC endpoints
HELIUS_MAINNET_URL = "https://mainnet.helius-rpc.com"
HELIUS_DEVNET_URL = "https://devnet.helius-rpc.com"

# Solana constants
LAMPORTS_PER_SOL = 1_000_000_000
TOKEN_PROGRAM_ID = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022_PROGRAM_ID = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"


class HeliusProvider:
    """
    Helius RPC provider for Solana blockchain forensics.
    
    Provides low-level Solana RPC access for:
    - Transaction history (getSignaturesForAddress)
    - Transaction details (getTransaction)
    - Account info (getAccountInfo)
    - Token accounts (getTokenAccountsByOwner)
    
    Used to build forensic features like:
    - First buyer analysis with block-level precision
    - Bundle detection (wallets funded from same source)
    - Dev wallet profit tracking
    - Insider/sniper detection
    """

    def __init__(
        self,
        api_key: str,
        network: str = "mainnet",
        timeout: int = 30,
    ):
        """
        Initialize Helius provider.
        
        Args:
            api_key: Helius API key from dashboard.helius.dev
            network: "mainnet" or "devnet"
            timeout: Request timeout in seconds
        """
        self.api_key = api_key
        self.network = network
        self.timeout = timeout
        
        # Set base URL based on network
        if network == "devnet":
            self.base_url = f"{HELIUS_DEVNET_URL}/?api-key={api_key}"
        else:
            self.base_url = f"{HELIUS_MAINNET_URL}/?api-key={api_key}"
        
        self._session: Optional[aiohttp.ClientSession] = None
        self._request_id = 0
    
    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create aiohttp session."""
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session
    
    async def close(self) -> None:
        """Close the HTTP session."""
        if self._session and not self._session.closed:
            await self._session.close()
    
    def _next_request_id(self) -> str:
        """Generate unique request ID."""
        self._request_id += 1
        return str(self._request_id)
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        reraise=True,
    )
    async def _rpc_call(
        self,
        method: str,
        params: list[Any],
    ) -> Any:
        """
        Make JSON-RPC call to Helius.
        
        Args:
            method: RPC method name (e.g., "getTransaction")
            params: Method parameters
            
        Returns:
            Result from RPC response
            
        Raises:
            ProviderError: On API errors
        """
        session = await self._get_session()
        
        payload = {
            "jsonrpc": "2.0",
            "id": self._next_request_id(),
            "method": method,
            "params": params,
        }
        
        try:
            async with session.post(
                self.base_url,
                json=payload,
                headers={"Content-Type": "application/json"},
            ) as response:
                if response.status == 429:
                    raise ProviderError("Helius rate limit exceeded")
                if response.status == 401:
                    raise ProviderError("Invalid Helius API key")
                if response.status != 200:
                    text = await response.text()
                    raise ProviderError(f"Helius API error: {response.status} - {text}")
                
                data = await response.json()
                
                if "error" in data:
                    error = data["error"]
                    raise ProviderError(f"Helius RPC error: {error.get('message', error)}")
                
                return data.get("result")
                
        except aiohttp.ClientError as e:
            logger.error(f"Helius request failed: {e}")
            raise ProviderError(f"Helius connection error: {e}")
    
    # ═══════════════════════════════════════════════════════════════════════════════
    # TRANSACTION HISTORY
    # ═══════════════════════════════════════════════════════════════════════════════
    
    async def get_signatures_for_address(
        self,
        address: str,
        limit: int = 100,
        before: Optional[str] = None,
        until: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """
        Get transaction signatures for an address.
        
        Returns signatures in reverse chronological order (newest first).
        
        Args:
            address: Solana address (wallet, token, program)
            limit: Max signatures to return (max 1000)
            before: Start searching backwards from this signature
            until: Search until this signature
            
        Returns:
            List of signature objects with:
            - signature: Transaction signature
            - slot: Block slot number
            - blockTime: Unix timestamp
            - err: Error if transaction failed
        """
        config: dict[str, Any] = {"limit": min(limit, 1000)}
        
        if before:
            config["before"] = before
        if until:
            config["until"] = until
        
        result = await self._rpc_call(
            "getSignaturesForAddress",
            [address, config],
        )
        
        return result or []
    
    async def get_transaction(
        self,
        signature: str,
        max_supported_version: int = 0,
        encoding: str = "jsonParsed",
    ) -> Optional[dict[str, Any]]:
        """
        Get full transaction details.
        
        Args:
            signature: Transaction signature (base-58)
            max_supported_version: Max transaction version to support
            encoding: "jsonParsed" for parsed data, "base64" for raw
            
        Returns:
            Transaction object with:
            - slot: Block slot
            - blockTime: Unix timestamp
            - transaction: Message and signatures
            - meta: Fees, inner instructions, logs
        """
        result = await self._rpc_call(
            "getTransaction",
            [
                signature,
                {
                    "encoding": encoding,
                    "maxSupportedTransactionVersion": max_supported_version,
                },
            ],
        )
        
        return result
    
    async def get_transactions_batch(
        self,
        signatures: list[str],
        max_supported_version: int = 0,
    ) -> list[Optional[dict[str, Any]]]:
        """
        Get multiple transactions in parallel.
        
        More efficient than individual calls for batch processing.
        
        Args:
            signatures: List of transaction signatures
            max_supported_version: Max transaction version to support
            
        Returns:
            List of transaction objects (None for not found)
        """
        import asyncio
        
        tasks = [
            self.get_transaction(sig, max_supported_version)
            for sig in signatures
        ]
        
        return await asyncio.gather(*tasks, return_exceptions=False)
    
    # ═══════════════════════════════════════════════════════════════════════════════
    # ACCOUNT INFORMATION
    # ═══════════════════════════════════════════════════════════════════════════════
    
    async def get_account_info(
        self,
        address: str,
        encoding: str = "jsonParsed",
    ) -> Optional[dict[str, Any]]:
        """
        Get account information.
        
        Args:
            address: Account public key
            encoding: Data encoding (jsonParsed, base58, base64)
            
        Returns:
            Account info with:
            - lamports: SOL balance in lamports
            - owner: Program owner
            - data: Account data
            - executable: Is program
        """
        result = await self._rpc_call(
            "getAccountInfo",
            [address, {"encoding": encoding}],
        )
        
        if result and result.get("value"):
            return result["value"]
        return None
    
    async def get_balance(self, address: str) -> Decimal:
        """
        Get SOL balance for an address.
        
        Args:
            address: Wallet address
            
        Returns:
            Balance in SOL (not lamports)
        """
        result = await self._rpc_call("getBalance", [address])
        
        if result and "value" in result:
            lamports = result["value"]
            return Decimal(lamports) / Decimal(LAMPORTS_PER_SOL)
        
        return Decimal("0")
    
    # ═══════════════════════════════════════════════════════════════════════════════
    # TOKEN ACCOUNTS
    # ═══════════════════════════════════════════════════════════════════════════════
    
    async def get_token_accounts_by_owner(
        self,
        owner: str,
        mint: Optional[str] = None,
        program_id: str = TOKEN_PROGRAM_ID,
    ) -> list[dict[str, Any]]:
        """
        Get all token accounts owned by a wallet.
        
        Args:
            owner: Wallet address
            mint: Optional token mint to filter by
            program_id: Token program ID (SPL Token or Token-2022)
            
        Returns:
            List of token account objects with parsed data
        """
        if mint:
            filter_obj = {"mint": mint}
        else:
            filter_obj = {"programId": program_id}
        
        result = await self._rpc_call(
            "getTokenAccountsByOwner",
            [owner, filter_obj, {"encoding": "jsonParsed"}],
        )
        
        if result and "value" in result:
            return result["value"]
        return []
    
    async def get_token_balance(
        self,
        owner: str,
        mint: str,
    ) -> Decimal:
        """
        Get specific token balance for a wallet.
        
        Args:
            owner: Wallet address
            mint: Token mint address
            
        Returns:
            Token balance (UI amount, not raw)
        """
        accounts = await self.get_token_accounts_by_owner(owner, mint=mint)
        
        if not accounts:
            return Decimal("0")
        
        total = Decimal("0")
        for account in accounts:
            try:
                parsed = account.get("account", {}).get("data", {}).get("parsed", {})
                info = parsed.get("info", {})
                token_amount = info.get("tokenAmount", {})
                ui_amount = token_amount.get("uiAmount")
                if ui_amount is not None:
                    total += Decimal(str(ui_amount))
            except Exception as e:
                logger.warning(f"Failed to parse token account: {e}")
        
        return total
    
    async def get_token_largest_accounts(
        self,
        mint: str,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """
        Get largest token holders for a mint.
        
        Args:
            mint: Token mint address
            limit: Max accounts to return
            
        Returns:
            List of holder accounts sorted by balance
        """
        result = await self._rpc_call(
            "getTokenLargestAccounts",
            [mint],
        )
        
        if result and "value" in result:
            return result["value"][:limit]
        return []
    
    # ═══════════════════════════════════════════════════════════════════════════════
    # FORENSIC HELPERS
    # ═══════════════════════════════════════════════════════════════════════════════
    
    async def get_first_transactions(
        self,
        address: str,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """
        Get the OLDEST transactions for an address.
        
        Useful for finding first buyers of a token.
        
        Note: This fetches all signatures and returns the oldest ones.
        For very active addresses, consider pagination.
        
        Args:
            address: Token mint or account address
            limit: Number of oldest transactions to return
            
        Returns:
            List of transaction details (oldest first)
        """
        # Get signatures (returns newest first)
        signatures = await self.get_signatures_for_address(address, limit=1000)
        
        if not signatures:
            return []
        
        # Take the oldest N signatures
        oldest_sigs = list(reversed(signatures))[:limit]
        
        # Fetch full transaction details
        sig_list = [s["signature"] for s in oldest_sigs]
        transactions = await self.get_transactions_batch(sig_list)
        
        # Filter out None values and return
        return [tx for tx in transactions if tx is not None]
    
    async def trace_wallet_funding(
        self,
        wallet: str,
        depth: int = 1,
    ) -> dict[str, Any]:
        """
        Trace funding sources for a wallet.
        
        Useful for detecting bundled wallets (multiple wallets
        funded from the same source).
        
        Args:
            wallet: Wallet address to trace
            depth: How many levels of funding to trace
            
        Returns:
            Funding trace with source wallets and amounts
        """
        result = {
            "wallet": wallet,
            "funding_sources": [],
            "total_received_sol": Decimal("0"),
        }
        
        try:
            # Get oldest transactions (likely funding txs)
            signatures = await self.get_signatures_for_address(wallet, limit=50)
            
            if not signatures:
                return result
            
            # Get oldest transactions
            oldest = list(reversed(signatures))[:10]
            
            for sig_info in oldest:
                tx = await self.get_transaction(sig_info["signature"])
                if not tx:
                    continue
                
                # Parse for SOL transfers TO this wallet
                meta = tx.get("meta", {})
                pre_balances = meta.get("preBalances", [])
                post_balances = meta.get("postBalances", [])
                
                message = tx.get("transaction", {}).get("message", {})
                account_keys = message.get("accountKeys", [])
                
                # Find this wallet in account keys
                for i, key in enumerate(account_keys):
                    key_str = key.get("pubkey", key) if isinstance(key, dict) else key
                    if key_str == wallet:
                        if i < len(pre_balances) and i < len(post_balances):
                            diff = post_balances[i] - pre_balances[i]
                            if diff > 0:  # Received SOL
                                sol_amount = Decimal(diff) / Decimal(LAMPORTS_PER_SOL)
                                result["total_received_sol"] += sol_amount
                                
                                # Find source wallet (first signer that sent)
                                if account_keys and len(account_keys) > 0:
                                    source = account_keys[0]
                                    if isinstance(source, dict):
                                        source = source.get("pubkey", "")
                                    if source != wallet:
                                        result["funding_sources"].append({
                                            "source": source,
                                            "amount_sol": float(sol_amount),
                                            "signature": sig_info["signature"],
                                            "block_time": sig_info.get("blockTime"),
                                        })
                        break
            
        except Exception as e:
            logger.warning(f"Failed to trace wallet funding: {e}")
        
        return result
    
    async def detect_bundled_wallets(
        self,
        wallets: list[str],
    ) -> dict[str, list[str]]:
        """
        Detect wallets that were funded from the same source.
        
        Bundled wallets often indicate insider trading or manipulation.
        
        Args:
            wallets: List of wallet addresses to analyze
            
        Returns:
            Dict mapping source wallet -> list of funded wallets
        """
        import asyncio
        
        bundles: dict[str, list[str]] = {}
        
        # Trace funding for each wallet in parallel
        traces = await asyncio.gather(
            *[self.trace_wallet_funding(w) for w in wallets],
            return_exceptions=True,
        )
        
        # Group by funding source
        for i, trace in enumerate(traces):
            if isinstance(trace, Exception):
                continue
            
            wallet = wallets[i]
            for source_info in trace.get("funding_sources", []):
                source = source_info.get("source")
                if source:
                    if source not in bundles:
                        bundles[source] = []
                    if wallet not in bundles[source]:
                        bundles[source].append(wallet)
        
        # Filter to only sources that funded multiple wallets
        return {k: v for k, v in bundles.items() if len(v) > 1}
