#!/usr/bin/env python3
"""
Pump.fun Module Test Script.

Tests each component of the Pump.fun trend detection module step by step.
Run this to verify everything works before enabling in production.

Usage:
    python scripts/test_pumpfun.py [test_name]
    
Tests:
    python scripts/test_pumpfun.py config     # Test configuration loading
    python scripts/test_pumpfun.py db         # Test database connection
    python scripts/test_pumpfun.py websocket  # Test WebSocket connection (30 sec)
    python scripts/test_pumpfun.py decoder    # Test Borsh decoder with sample data
    python scripts/test_pumpfun.py all        # Run all tests
"""

import asyncio
import sys
import os
from pathlib import Path

# Fix Windows console encoding
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Add project root to path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

# Load environment
from dotenv import load_dotenv
load_dotenv()


def print_header(title: str):
    print("\n" + "=" * 60)
    print(f"  {title}")
    print("=" * 60)


def print_ok(msg: str):
    print(f"  ✅ {msg}")


def print_fail(msg: str):
    print(f"  ❌ {msg}")


def print_info(msg: str):
    print(f"  ℹ️  {msg}")


def print_warn(msg: str):
    print(f"  ⚠️  {msg}")


# =============================================================================
# TEST: Configuration
# =============================================================================
def test_config():
    """Test that configuration loads correctly."""
    print_header("Testing Configuration")
    
    try:
        from app.pumpfun.config import get_pumpfun_settings
        settings = get_pumpfun_settings()
        
        print_ok("Configuration loaded successfully")
        print_info(f"PUMPFUN_ENABLED: {settings.enabled}")
        print_info(f"PUMPFUN_DATABASE_URL: {'SET' if settings.database_url else 'NOT SET (will use main DB)'}")
        print_info(f"HELIUS_API_KEY: {'SET' if settings.helius_api_key else 'NOT SET'}")
        print_info(f"PUMPFUN_ALERT_CHANNEL_ID: {settings.alert_channel_id or 'NOT SET'}")
        print_info(f"Shortlist threshold: {settings.shortlist_threshold}")
        print_info(f"Scout threshold (24h): {settings.scout_threshold_24h}")
        
        if not settings.enabled:
            print_warn("Module is DISABLED. Set PUMPFUN_ENABLED=true to enable.")
        
        if not settings.helius_api_key:
            # Try to get from main config
            from app.config import get_settings
            main_settings = get_settings()
            if main_settings.helius_api_key:
                print_ok("HELIUS_API_KEY found in main config")
            else:
                print_fail("HELIUS_API_KEY not set - WebSocket will not work!")
                return False
        
        return True
        
    except Exception as e:
        print_fail(f"Configuration error: {e}")
        return False


# =============================================================================
# TEST: Database Connection
# =============================================================================
async def test_database():
    """Test database connection and schema."""
    print_header("Testing Database Connection")
    
    try:
        from app.pumpfun.config import get_pumpfun_settings
        from app.database.connection import DatabasePool
        
        settings = get_pumpfun_settings()
        
        # Determine which DB URL to use
        db_url = settings.database_url
        if db_url:
            print_info("Using PUMPFUN_DATABASE_URL")
        else:
            from app.config import get_settings
            db_url = get_settings().database_url
            print_info("Using main DATABASE_URL")
        
        print_info(f"Connecting to: {db_url[:50]}...")
        
        # Connect
        pool = DatabasePool(db_url)
        await pool.connect()
        print_ok("Database connection successful")
        
        # Check if pf_tokens table exists
        result = await pool.fetchval("""
            SELECT EXISTS (
                SELECT FROM information_schema.tables 
                WHERE table_name = 'pf_tokens'
            )
        """)
        
        if result:
            print_ok("pf_tokens table exists")
            
            # Get row counts
            token_count = await pool.fetchval("SELECT COUNT(*) FROM pf_tokens")
            early_buy_count = await pool.fetchval("SELECT COUNT(*) FROM pf_early_buys")
            scout_count = await pool.fetchval("SELECT COUNT(*) FROM pf_wallet_stats WHERE is_scout = true")
            
            print_info(f"Tokens tracked: {token_count}")
            print_info(f"Early buys recorded: {early_buy_count}")
            print_info(f"Scouts discovered: {scout_count}")
        else:
            print_fail("pf_tokens table does not exist!")
            print_info("Run migration: psql $PUMPFUN_DATABASE_URL -f app/database/migrations/007_pumpfun.sql")
            await pool.disconnect()
            return False
        
        await pool.disconnect()
        print_ok("Database test passed")
        return True
        
    except Exception as e:
        print_fail(f"Database error: {e}")
        import traceback
        traceback.print_exc()
        return False


# =============================================================================
# TEST: Borsh Decoder
# =============================================================================
def test_decoder():
    """Test the Borsh decoder with sample data."""
    print_header("Testing Borsh Decoder")
    
    try:
        from app.pumpfun.decoder import BorshDecoder, PumpfunDecoder
        from app.pumpfun.constants import CREATE_DISCRIMINATOR
        
        print_ok("Imports successful")
        
        # Test BorshDecoder
        print_info("Testing BorshDecoder...")
        
        # Create sample data: discriminator + name + symbol + uri
        # Name: "TestToken" (10 chars)
        # Symbol: "TEST" (4 chars)
        # URI: "https://example.com" (19 chars)
        
        import struct
        data = bytearray()
        data.extend(CREATE_DISCRIMINATOR)  # 8 bytes
        
        # Name
        name = "TestToken"
        data.extend(struct.pack("<I", len(name)))  # 4 bytes length
        data.extend(name.encode())
        
        # Symbol  
        symbol = "TEST"
        data.extend(struct.pack("<I", len(symbol)))
        data.extend(symbol.encode())
        
        # URI
        uri = "https://example.com"
        data.extend(struct.pack("<I", len(uri)))
        data.extend(uri.encode())
        
        # Decode
        decoder = BorshDecoder(bytes(data))
        
        disc = decoder.read_discriminator()
        assert disc == CREATE_DISCRIMINATOR, f"Discriminator mismatch"
        print_ok("Discriminator decoded correctly")
        
        decoded_name = decoder.read_string()
        assert decoded_name == name, f"Name mismatch: {decoded_name}"
        print_ok(f"Name decoded: '{decoded_name}'")
        
        decoded_symbol = decoder.read_string()
        assert decoded_symbol == symbol, f"Symbol mismatch: {decoded_symbol}"
        print_ok(f"Symbol decoded: '{decoded_symbol}'")
        
        decoded_uri = decoder.read_string()
        assert decoded_uri == uri, f"URI mismatch: {decoded_uri}"
        print_ok(f"URI decoded: '{decoded_uri}'")
        
        print_ok("Borsh decoder test passed")
        return True
        
    except Exception as e:
        print_fail(f"Decoder error: {e}")
        import traceback
        traceback.print_exc()
        return False


# =============================================================================
# TEST: WebSocket Connection
# =============================================================================
async def test_websocket():
    """Test WebSocket connection to Helius."""
    print_header("Testing WebSocket Connection")
    print_info("This will listen for 30 seconds for new Pump.fun tokens...")
    
    try:
        from app.pumpfun.config import get_pumpfun_settings
        from app.config import get_settings
        
        settings = get_pumpfun_settings()
        api_key = settings.helius_api_key
        
        if not api_key:
            main_settings = get_settings()
            api_key = main_settings.helius_api_key
        
        if not api_key:
            print_fail("No Helius API key found!")
            return False
        
        print_ok(f"API key found: {api_key[:8]}...")
        
        from app.pumpfun.websocket import HeliusWebSocket
        from app.pumpfun.constants import CREATE_LOG_PATTERN
        
        tokens_seen = []
        
        async def on_create(signature: str, logs: list, raw_value: dict):
            print_ok(f"CREATE event detected!")
            print_info(f"  Signature: {signature[:32]}...")
            tokens_seen.append(signature)
        
        ws = HeliusWebSocket(
            api_key=api_key,
            on_create=on_create,
        )
        
        print_info("Connecting to Helius WebSocket...")
        
        # Run for 30 seconds
        async def run_with_timeout():
            task = asyncio.create_task(ws.connect())
            try:
                await asyncio.sleep(30)
            finally:
                await ws.disconnect()
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        
        await run_with_timeout()
        
        # Print results
        stats = ws.get_stats()
        print_info(f"Messages received: {stats['messages_received']}")
        print_info(f"Create events: {stats['create_events']}")
        print_info(f"Tokens seen: {len(tokens_seen)}")
        
        if stats['messages_received'] > 0:
            print_ok("WebSocket receiving messages")
        else:
            print_warn("No messages received - might be slow period or connection issue")
        
        if len(tokens_seen) > 0:
            print_ok(f"Detected {len(tokens_seen)} new token(s)!")
        else:
            print_info("No new tokens in 30 seconds (normal during slow periods)")
        
        print_ok("WebSocket test completed")
        return True
        
    except Exception as e:
        print_fail(f"WebSocket error: {e}")
        import traceback
        traceback.print_exc()
        return False


# =============================================================================
# TEST: Full Pipeline (Quick)
# =============================================================================
async def test_pipeline():
    """Test the full pipeline with a mock token."""
    print_header("Testing Full Pipeline (Mock)")
    
    try:
        from app.pumpfun.models import PumpfunToken, EarlyBuysSummary
        from app.pumpfun.heuristics.buyer_velocity import BuyerVelocityHeuristic
        from app.pumpfun.heuristics.scout_overlap import ScoutOverlapHeuristic
        from app.pumpfun.heuristics.name_quality import NameQualityHeuristic
        from app.pumpfun.heuristics.base import HeuristicContext
        from decimal import Decimal
        from datetime import datetime
        
        print_ok("Imports successful")
        
        # Create mock token
        token = PumpfunToken(
            mint="MOCK123456789ABCDEF",
            name="TestPepe",
            symbol="TPEPE",
            creator="CREATOR123456789",
            curve_address="CURVE123456789",
        )
        print_info(f"Mock token: {token.symbol} ({token.name})")
        
        # Create mock early buys
        early_buys = EarlyBuysSummary(
            mint=token.mint,
            total_buys=20,
            unique_buyers=18,
            total_sol=Decimal("5.5"),
            avg_sol_per_buy=Decimal("0.305"),
            buys_per_minute=10.5,
            scout_count=3,
            scout_wallets=["scout1", "scout2", "scout3"],
        )
        print_info(f"Mock early buys: {early_buys.unique_buyers} buyers, {early_buys.scout_count} scouts")
        
        # Create context
        context = HeuristicContext(
            token=token,
            early_buys=early_buys,
            deployer_deploys_24h=2,
            deployer_is_blacklisted=False,
            deployer_is_whitelisted=False,
        )
        
        # Test heuristics
        total_score = 0
        
        # Buyer velocity
        h1 = BuyerVelocityHeuristic()
        r1 = await h1.evaluate(context)
        print_info(f"Buyer Velocity: {r1.points:+d} points")
        total_score += r1.points
        
        # Scout overlap
        h2 = ScoutOverlapHeuristic()
        r2 = await h2.evaluate(context)
        print_info(f"Scout Overlap: {r2.points:+d} points")
        total_score += r2.points
        
        # Name quality
        h3 = NameQualityHeuristic()
        r3 = await h3.evaluate(context)
        print_info(f"Name Quality: {r3.points:+d} points")
        total_score += r3.points
        
        print_info(f"Total score: {total_score}")
        
        if total_score >= 8:
            print_ok(f"Token would be SHORTLISTED (score {total_score} >= 8)")
        else:
            print_info(f"Token would NOT be shortlisted (score {total_score} < 8)")
        
        print_ok("Pipeline test passed")
        return True
        
    except Exception as e:
        print_fail(f"Pipeline error: {e}")
        import traceback
        traceback.print_exc()
        return False


# =============================================================================
# MAIN
# =============================================================================
async def run_all_tests():
    """Run all tests."""
    results = {}
    
    results['config'] = test_config()
    results['decoder'] = test_decoder()
    results['database'] = await test_database()
    results['pipeline'] = await test_pipeline()
    
    # WebSocket test is optional (takes 30 sec)
    print("\n" + "-" * 60)
    response = input("Run WebSocket test? (takes 30 seconds) [y/N]: ").strip().lower()
    if response == 'y':
        results['websocket'] = await test_websocket()
    else:
        print_info("Skipping WebSocket test")
    
    # Summary
    print_header("Test Summary")
    for name, passed in results.items():
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"  {name}: {status}")
    
    all_passed = all(results.values())
    if all_passed:
        print("\n  🎉 All tests passed! You're ready to enable Pump.fun module.")
    else:
        print("\n  ⚠️  Some tests failed. Check the output above.")
    
    return all_passed


async def main():
    test_name = sys.argv[1] if len(sys.argv) > 1 else "all"
    
    print("\n🔬 Pump.fun Module Test Suite")
    print("-" * 60)
    
    if test_name == "config":
        test_config()
    elif test_name == "db":
        await test_database()
    elif test_name == "decoder":
        test_decoder()
    elif test_name == "websocket":
        await test_websocket()
    elif test_name == "pipeline":
        await test_pipeline()
    elif test_name == "all":
        await run_all_tests()
    else:
        print(f"Unknown test: {test_name}")
        print("Available tests: config, db, decoder, websocket, pipeline, all")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
