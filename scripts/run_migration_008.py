#!/usr/bin/env python3
"""Run migration 008 for metadata columns."""

import asyncio
import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

import asyncpg
from dotenv import load_dotenv
import os

load_dotenv()


async def run():
    db_url = os.getenv("PUMPFUN_DATABASE_URL")
    print(f"Connecting to: {db_url[:50]}...")
    
    migration_path = project_root / "app" / "database" / "migrations" / "008_pumpfun_metadata.sql"
    migration = migration_path.read_text(encoding="utf-8")
    print(f"Migration loaded ({len(migration)} bytes)")
    
    conn = await asyncpg.connect(db_url)
    await conn.execute(migration)
    print("✅ Migration 008 completed!")
    
    # Verify columns exist
    cols = await conn.fetch("""
        SELECT column_name FROM information_schema.columns 
        WHERE table_name = 'pf_tokens' AND column_name IN 
        ('description', 'image_url', 'twitter', 'telegram', 'website', 'discord', 'metadata_fetched')
    """)
    print(f"✅ New columns: {[c['column_name'] for c in cols]}")
    await conn.close()


if __name__ == "__main__":
    asyncio.run(run())
