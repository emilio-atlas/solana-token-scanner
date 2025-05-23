#!/usr/bin/env python3
"""
Test the metadata fetcher service.

Usage:
    python scripts/test_metadata.py
"""

import asyncio
import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from app.pumpfun.services.metadata_service import MetadataService


# Sample URIs from real Pump.fun tokens
TEST_URIS = [
    # IPFS format
    "https://ipfs.io/ipfs/QmTH8GjL9GQR9kqZhzpN6XqZ5mhc6RVxMnSz7AWYQ4gGxC",
    # Arweave format  
    "https://arweave.net/some-tx-id",
    # CF IPFS
    "https://cf-ipfs.com/ipfs/QmTH8GjL9GQR9kqZhzpN6XqZ5mhc6RVxMnSz7AWYQ4gGxC",
]


async def test_metadata_fetcher():
    print("=" * 60)
    print("  Testing Metadata Fetcher")
    print("=" * 60)
    
    service = MetadataService()
    
    # Test with a known working URI (pump.fun token metadata)
    # This is a made-up example - in production you'd use real URIs
    test_data = {
        "name": "TestToken",
        "symbol": "TEST",
        "description": "This is a test token description",
        "image": "https://example.com/image.png",
        "twitter": "https://twitter.com/test",
        "telegram": "https://t.me/test",
        "website": "https://test.com",
    }
    
    print("\n1. Testing metadata parsing...")
    
    # Test the parsing logic directly
    metadata = service._parse_metadata(test_data, "https://example.com")
    
    print(f"   Name: {metadata.name}")
    print(f"   Symbol: {metadata.symbol}")
    print(f"   Description: {metadata.description[:50] if metadata.description else 'None'}...")
    print(f"   Image: {metadata.image}")
    print(f"   Twitter: {metadata.twitter}")
    print(f"   Telegram: {metadata.telegram}")
    print(f"   Website: {metadata.website}")
    print(f"   Has socials: {metadata.has_socials}")
    print(f"   Social count: {metadata.social_count}")
    
    assert metadata.name == "TestToken"
    assert metadata.has_image
    assert metadata.social_count == 3
    print("   ✅ Parsing test passed!")
    
    print("\n2. Testing URI resolution...")
    
    # Test IPFS resolution
    ipfs_uris = [
        "ipfs://QmTest123",
        "https://ipfs.io/ipfs/QmTest123",
        "/ipfs/QmTest123",
    ]
    
    for uri in ipfs_uris:
        urls = service._resolve_uri(uri)
        print(f"   {uri} -> {len(urls)} URLs resolved")
        assert len(urls) > 0, f"Failed to resolve: {uri}"
    
    # Test Arweave resolution
    ar_uris = [
        "ar://some-tx-id",
        "https://arweave.net/some-tx-id",
    ]
    
    for uri in ar_uris:
        urls = service._resolve_uri(uri)
        print(f"   {uri} -> {len(urls)} URLs resolved")
        assert len(urls) > 0, f"Failed to resolve: {uri}"
    
    print("   ✅ URI resolution test passed!")
    
    print("\n3. Testing nested metadata extraction...")
    
    # Some tokens put socials in nested objects
    nested_data = {
        "name": "NestedToken",
        "symbol": "NEST",
        "extensions": {
            "twitter": "https://twitter.com/nested",
            "website": "https://nested.com",
        },
        "properties": {
            "telegram": "https://t.me/nested",
        }
    }
    
    metadata = service._parse_metadata(nested_data, "https://example.com")
    print(f"   Twitter (from extensions): {metadata.twitter}")
    print(f"   Website (from extensions): {metadata.website}")
    print(f"   Telegram (from properties): {metadata.telegram}")
    
    assert metadata.twitter == "https://twitter.com/nested"
    assert metadata.telegram == "https://t.me/nested"
    print("   ✅ Nested extraction test passed!")
    
    print("\n4. Testing live fetch (this may fail if no network)...")
    
    try:
        # Try fetching from a real IPFS gateway with a test hash
        # This hash might not exist, but we're testing the HTTP client works
        metadata = await service.fetch_metadata(
            "https://cf-ipfs.com/ipfs/bafkreifjjcie6lypi6ny7n7p5hqbcof3sn62txpxtoz3gshqrcbvbrlvlm"
        )
        
        if metadata.fetch_error:
            print(f"   Fetch returned error (expected): {metadata.fetch_error}")
        else:
            print(f"   ✅ Live fetch succeeded!")
            print(f"   Name: {metadata.name}")
            print(f"   Has image: {metadata.has_image}")
            print(f"   Socials: {metadata.social_count}")
    except Exception as e:
        print(f"   Live fetch failed (network issue?): {e}")
    
    await service.close()
    
    print("\n" + "=" * 60)
    print("  ✅ All metadata tests passed!")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(test_metadata_fetcher())
