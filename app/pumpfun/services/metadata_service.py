"""
Pump.fun Metadata Fetcher Service.

Fetches token metadata (description, image, socials) from the URI stored on-chain.
Supports IPFS, Arweave, and direct HTTP URLs.
"""

import asyncio
import logging
import re
from typing import Optional, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime

import aiohttp

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# CONSTANTS
# ═══════════════════════════════════════════════════════════════════════════════

# IPFS gateways (in order of preference)
IPFS_GATEWAYS = [
    "https://cf-ipfs.com/ipfs/",
    "https://ipfs.io/ipfs/",
    "https://gateway.pinata.cloud/ipfs/",
    "https://dweb.link/ipfs/",
]

# Arweave gateway
ARWEAVE_GATEWAY = "https://arweave.net/"

# Request settings
REQUEST_TIMEOUT = 10  # seconds
MAX_RETRIES = 2


# ═══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class TokenMetadata:
    """Parsed token metadata from URI."""
    
    # Basic info (may duplicate on-chain data)
    name: Optional[str] = None
    symbol: Optional[str] = None
    description: Optional[str] = None
    
    # Image
    image: Optional[str] = None
    
    # Social links
    twitter: Optional[str] = None
    telegram: Optional[str] = None
    website: Optional[str] = None
    discord: Optional[str] = None
    
    # Raw data
    raw_metadata: Dict[str, Any] = field(default_factory=dict)
    
    # Fetch status
    fetched_at: Optional[datetime] = None
    fetch_error: Optional[str] = None
    
    @property
    def has_socials(self) -> bool:
        """Check if token has any social links."""
        return any([self.twitter, self.telegram, self.website, self.discord])
    
    @property
    def has_image(self) -> bool:
        """Check if token has an image."""
        return bool(self.image)
    
    @property
    def social_count(self) -> int:
        """Count of social links."""
        return sum(1 for s in [self.twitter, self.telegram, self.website, self.discord] if s)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for DB storage."""
        return {
            "name": self.name,
            "symbol": self.symbol,
            "description": self.description,
            "image": self.image,
            "twitter": self.twitter,
            "telegram": self.telegram,
            "website": self.website,
            "discord": self.discord,
            "has_socials": self.has_socials,
            "social_count": self.social_count,
        }


# ═══════════════════════════════════════════════════════════════════════════════
# METADATA SERVICE
# ═══════════════════════════════════════════════════════════════════════════════

class MetadataService:
    """
    Fetches and parses token metadata from URIs.
    
    Handles:
    - IPFS URLs (ipfs://... or /ipfs/...)
    - Arweave URLs (ar://... or arweave.net/...)
    - Direct HTTP/HTTPS URLs
    """
    
    def __init__(self):
        self._session: Optional[aiohttp.ClientSession] = None
        self._cache: Dict[str, TokenMetadata] = {}
        self._cache_max_size = 1000
    
    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create HTTP session."""
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session
    
    async def close(self) -> None:
        """Close HTTP session."""
        if self._session and not self._session.closed:
            await self._session.close()
    
    def _resolve_uri(self, uri: str) -> list[str]:
        """
        Resolve a URI to fetchable URLs.
        
        Args:
            uri: Raw URI from on-chain (could be ipfs://, ar://, or http)
            
        Returns:
            List of URLs to try (in order of preference)
        """
        uri = uri.strip()
        urls = []
        
        # IPFS protocol
        if uri.startswith("ipfs://"):
            cid = uri[7:]  # Remove "ipfs://"
            urls = [f"{gateway}{cid}" for gateway in IPFS_GATEWAYS]
        
        # IPFS path format
        elif "/ipfs/" in uri:
            # Extract CID from path
            match = re.search(r"/ipfs/([a-zA-Z0-9]+.*)", uri)
            if match:
                cid = match.group(1)
                urls = [f"{gateway}{cid}" for gateway in IPFS_GATEWAYS]
            else:
                urls = [uri]
        
        # Arweave protocol
        elif uri.startswith("ar://"):
            tx_id = uri[5:]  # Remove "ar://"
            urls = [f"{ARWEAVE_GATEWAY}{tx_id}"]
        
        # Arweave URL
        elif "arweave.net" in uri:
            urls = [uri]
        
        # Direct HTTP/HTTPS
        elif uri.startswith(("http://", "https://")):
            urls = [uri]
        
        # Unknown format - try as-is
        else:
            urls = [uri]
        
        return urls
    
    def _resolve_image_uri(self, image_uri: str, base_uri: str) -> str:
        """
        Resolve an image URI to a fetchable URL.
        
        Args:
            image_uri: Image URI from metadata
            base_uri: Original metadata URI (for relative paths)
            
        Returns:
            Resolved image URL
        """
        if not image_uri:
            return ""
        
        image_uri = image_uri.strip()
        
        # Already a full URL
        if image_uri.startswith(("http://", "https://")):
            return image_uri
        
        # IPFS
        if image_uri.startswith("ipfs://"):
            cid = image_uri[7:]
            return f"{IPFS_GATEWAYS[0]}{cid}"
        
        # Arweave
        if image_uri.startswith("ar://"):
            tx_id = image_uri[5:]
            return f"{ARWEAVE_GATEWAY}{tx_id}"
        
        # Relative path - resolve against base
        if base_uri.startswith(("http://", "https://")):
            # Get base URL
            from urllib.parse import urljoin
            return urljoin(base_uri, image_uri)
        
        return image_uri
    
    def _extract_social(self, data: Dict[str, Any], keys: list[str]) -> Optional[str]:
        """Extract a social link from metadata, trying multiple keys."""
        for key in keys:
            value = data.get(key)
            if value and isinstance(value, str) and value.strip():
                return value.strip()
        return None
    
    def _parse_metadata(self, data: Dict[str, Any], base_uri: str) -> TokenMetadata:
        """
        Parse raw metadata JSON into TokenMetadata.
        
        Handles various metadata formats used by different creators.
        """
        metadata = TokenMetadata(raw_metadata=data)
        
        # Basic info
        metadata.name = data.get("name")
        metadata.symbol = data.get("symbol")
        metadata.description = data.get("description")
        
        # Image - try multiple keys
        image = self._extract_social(data, ["image", "imageUrl", "image_url", "logo", "icon"])
        if image:
            metadata.image = self._resolve_image_uri(image, base_uri)
        
        # Twitter
        metadata.twitter = self._extract_social(data, [
            "twitter", "twitterUrl", "twitter_url", "x", "xUrl"
        ])
        
        # Telegram
        metadata.telegram = self._extract_social(data, [
            "telegram", "telegramUrl", "telegram_url", "tg"
        ])
        
        # Website
        metadata.website = self._extract_social(data, [
            "website", "websiteUrl", "website_url", "url", "homepage", "external_url"
        ])
        
        # Discord
        metadata.discord = self._extract_social(data, [
            "discord", "discordUrl", "discord_url"
        ])
        
        # Also check nested "extensions" or "properties" objects
        for nested_key in ["extensions", "properties", "attributes", "links"]:
            nested = data.get(nested_key)
            if isinstance(nested, dict):
                if not metadata.twitter:
                    metadata.twitter = self._extract_social(nested, ["twitter", "x"])
                if not metadata.telegram:
                    metadata.telegram = self._extract_social(nested, ["telegram", "tg"])
                if not metadata.website:
                    metadata.website = self._extract_social(nested, ["website", "url"])
                if not metadata.discord:
                    metadata.discord = self._extract_social(nested, ["discord"])
        
        metadata.fetched_at = datetime.utcnow()
        return metadata
    
    async def fetch_metadata(
        self,
        uri: str,
        use_cache: bool = True
    ) -> TokenMetadata:
        """
        Fetch and parse metadata from a URI.
        
        Args:
            uri: Token metadata URI (from on-chain)
            use_cache: Whether to use cached results
            
        Returns:
            TokenMetadata object (may have fetch_error set if failed)
        """
        if not uri or not uri.strip():
            return TokenMetadata(fetch_error="Empty URI")
        
        uri = uri.strip()
        
        # Check cache
        if use_cache and uri in self._cache:
            return self._cache[uri]
        
        # Resolve to fetchable URLs
        urls = self._resolve_uri(uri)
        
        if not urls:
            return TokenMetadata(fetch_error=f"Could not resolve URI: {uri}")
        
        session = await self._get_session()
        last_error = None
        
        # Try each URL
        for url in urls:
            for attempt in range(MAX_RETRIES):
                try:
                    async with session.get(url) as response:
                        if response.status == 200:
                            data = await response.json()
                            metadata = self._parse_metadata(data, url)
                            
                            # Cache result
                            if use_cache:
                                if len(self._cache) >= self._cache_max_size:
                                    # Remove oldest entries
                                    oldest_keys = list(self._cache.keys())[:100]
                                    for k in oldest_keys:
                                        del self._cache[k]
                                self._cache[uri] = metadata
                            
                            return metadata
                        else:
                            last_error = f"HTTP {response.status}"
                            
                except asyncio.TimeoutError:
                    last_error = "Timeout"
                except aiohttp.ClientError as e:
                    last_error = f"Client error: {str(e)[:50]}"
                except Exception as e:
                    last_error = f"Error: {str(e)[:50]}"
                
                # Brief delay before retry
                if attempt < MAX_RETRIES - 1:
                    await asyncio.sleep(0.5)
        
        # All attempts failed
        error_metadata = TokenMetadata(fetch_error=last_error or "Unknown error")
        return error_metadata
    
    async def fetch_batch(
        self,
        uris: list[str],
        concurrency: int = 5
    ) -> Dict[str, TokenMetadata]:
        """
        Fetch metadata for multiple URIs concurrently.
        
        Args:
            uris: List of URIs to fetch
            concurrency: Max concurrent requests
            
        Returns:
            Dict mapping URI to TokenMetadata
        """
        semaphore = asyncio.Semaphore(concurrency)
        results = {}
        
        async def fetch_one(uri: str):
            async with semaphore:
                metadata = await self.fetch_metadata(uri)
                results[uri] = metadata
        
        tasks = [fetch_one(uri) for uri in uris]
        await asyncio.gather(*tasks, return_exceptions=True)
        
        return results


# ═══════════════════════════════════════════════════════════════════════════════
# SINGLETON INSTANCE
# ═══════════════════════════════════════════════════════════════════════════════

_metadata_service: Optional[MetadataService] = None


def get_metadata_service() -> MetadataService:
    """Get singleton metadata service instance."""
    global _metadata_service
    if _metadata_service is None:
        _metadata_service = MetadataService()
    return _metadata_service
