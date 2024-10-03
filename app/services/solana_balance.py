"""
Service to fetch SOL balances for Solana wallets.
"""

import logging
from typing import Optional
import httpx

logger = logging.getLogger(__name__)


class SolanaBalanceService:
    """Fetch SOL balances from Solana RPC."""
    
    def __init__(self, rpc_url: Optional[str] = None):
        # Use Helius RPC if available, otherwise fallback to public RPC
        self.rpc_url = rpc_url or "https://api.mainnet-beta.solana.com"
    
    async def get_sol_balance(self, wallet_address: str, retries: int = 2) -> Optional[float]:
        """
        Get SOL balance for a wallet address with retry logic.
        
        Returns:
            Balance in SOL (float) or None if error after retries
        """
        # Validate wallet address format (Solana addresses are base58, typically 32-44 chars)
        if not wallet_address:
            logger.warning(f"Empty wallet address")
            return None
        
        # Basic format validation - Solana addresses are base58 encoded
        wallet_address = wallet_address.strip()
        if len(wallet_address) < 32 or len(wallet_address) > 44:
            logger.warning(f"Invalid wallet address length: {len(wallet_address)} chars for {wallet_address[:8]}...")
            return None
        
        # Check for invalid characters (base58 should only contain alphanumeric except 0, O, I, l)
        invalid_chars = set('0OIl')
        if any(c in invalid_chars for c in wallet_address):
            # This is actually OK for base58, but let's check if it's clearly malformed
            pass
        
        # Try to decode as base58 to validate format
        try:
            import base58
            decoded = base58.b58decode(wallet_address)
            if len(decoded) != 32:  # Solana addresses decode to 32 bytes
                logger.warning(f"Invalid wallet address format (decoded length {len(decoded)}): {wallet_address[:8]}...")
                return None
        except Exception as e:
            logger.warning(f"Invalid base58 wallet address {wallet_address[:8]}...: {e}")
            return None
        
        for attempt in range(retries + 1):
            try:
                async with httpx.AsyncClient(timeout=15.0) as client:
                    payload = {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "getBalance",
                        "params": [wallet_address]
                    }
                    
                    response = await client.post(self.rpc_url, json=payload)
                    response.raise_for_status()
                    
                    data = response.json()
                    
                    # Check for RPC errors
                    if "error" in data:
                        error_code = data["error"].get("code", -1)
                        error_msg = data["error"].get("message", "Unknown error")
                        logger.warning(f"RPC error for {wallet_address[:8]}...: {error_code} - {error_msg}")
                        if attempt < retries:
                            continue
                        return None
                    
                    if "result" in data and "value" in data["result"]:
                        # Balance is in lamports (1 SOL = 1e9 lamports)
                        lamports = data["result"]["value"]
                        sol_balance = lamports / 1e9
                        return sol_balance
                    
                    logger.warning(f"Unexpected RPC response format: {data}")
                    if attempt < retries:
                        continue
                    return None
                    
            except httpx.TimeoutException:
                logger.warning(f"Timeout fetching balance for {wallet_address[:8]}... (attempt {attempt + 1}/{retries + 1})")
                if attempt < retries:
                    continue
                return None
            except Exception as e:
                logger.error(f"Error fetching SOL balance for {wallet_address[:8]}... (attempt {attempt + 1}/{retries + 1}): {e}")
                if attempt < retries:
                    continue
                return None
        
        return None
    
    async def get_multiple_balances(self, wallet_addresses: list[str]) -> dict[str, Optional[float]]:
        """
        Get SOL balances for multiple wallets in parallel.
        
        Returns:
            dict mapping wallet_address -> balance (or None if error)
        """
        import asyncio
        
        tasks = [self.get_sol_balance(addr) for addr in wallet_addresses]
        balances = await asyncio.gather(*tasks, return_exceptions=True)
        
        result = {}
        for addr, balance in zip(wallet_addresses, balances):
            if isinstance(balance, Exception):
                logger.error(f"Error fetching balance for {addr}: {balance}")
                result[addr] = None
            else:
                result[addr] = balance
        
        return result
