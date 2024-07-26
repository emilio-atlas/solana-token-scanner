"""
Abstract base provider interface.

All data providers must implement this interface.
This makes adding new chains/providers trivial.
"""

from abc import ABC, abstractmethod

from app.models.token import (
    TokenOverview,
    TokenMarket,
    TokenSecurity,
    TokenHolder,
    TokenSocial,
)


class TokenProvider(ABC):
    """
    Abstract interface for token data providers.
    
    Implementing this interface allows easy addition of new providers:
    - Birdeye (Solana, EVM)
    - GoPlus (EVM security)
    - DexScreener (multi-chain)
    - etc.
    """

    @property
    @abstractmethod
    def supported_chains(self) -> list[str]:
        """Return list of supported blockchain identifiers."""
        ...

    @abstractmethod
    async def get_token_overview(
        self, 
        chain: str, 
        address: str
    ) -> TokenOverview:
        """
        Fetch basic token information.
        
        Args:
            chain: Blockchain identifier (e.g., 'solana', 'ethereum')
            address: Token contract address
            
        Returns:
            TokenOverview with name, symbol, supply, etc.
            
        Raises:
            TokenNotFoundError: Token doesn't exist
            ProviderError: API call failed
        """
        ...

    @abstractmethod
    async def get_token_market(
        self, 
        chain: str, 
        address: str
    ) -> TokenMarket:
        """
        Fetch market data for a token.
        
        Args:
            chain: Blockchain identifier
            address: Token contract address
            
        Returns:
            TokenMarket with price, volume, liquidity, etc.
        """
        ...

    @abstractmethod
    async def get_token_security(
        self, 
        chain: str, 
        address: str
    ) -> TokenSecurity:
        """
        Fetch security analysis for a token.
        
        Args:
            chain: Blockchain identifier
            address: Token contract address
            
        Returns:
            TokenSecurity with mint authority, freeze, etc.
        """
        ...

    @abstractmethod
    async def get_token_holders(
        self, 
        chain: str, 
        address: str,
        limit: int = 10
    ) -> tuple[list[TokenHolder], int | None]:
        """
        Fetch top token holders.
        
        Args:
            chain: Blockchain identifier
            address: Token contract address
            limit: Number of holders to return
            
        Returns:
            List of TokenHolder with addresses and balances
        """
        ...

    async def get_token_social(
        self, 
        chain: str, 
        address: str
    ) -> TokenSocial | None:
        """
        Fetch social media presence.
        
        Optional method - not all providers have this data.
        
        Args:
            chain: Blockchain identifier
            address: Token contract address
            
        Returns:
            TokenSocial or None if not available
        """
        return None
