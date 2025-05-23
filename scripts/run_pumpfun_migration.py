#!/usr/bin/env python3
"""
Run the Pump.fun migration on the database.

Usage:
    python scripts/run_pumpfun_migration.py
"""

import asyncio
import sys
from pathlib import Path

# Fix Windows console encoding
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Add project root to path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

import asyncpg
from dotenv import load_dotenv
import os

load_dotenv()


async def run_migration():
    # Get database URL
    db_url = os.getenv("PUMPFUN_DATABASE_URL")
    if not db_url:
        db_url = os.getenv("DATABASE_URL")
        print("Using main DATABASE_URL (PUMPFUN_DATABASE_URL not set)")
    else:
        print("Using PUMPFUN_DATABASE_URL")
    
    print(f"Connecting to: {db_url[:50]}...")
    
    # Read migration files - run all pumpfun migrations
    migrations_dir = project_root / "app" / "database" / "migrations"
    migration_files = sorted(migrations_dir.glob("*pumpfun*.sql"))
    
    if not migration_files:
        print("No pumpfun migrations found")
        return False
    
    print(f"Found {len(migration_files)} migration(s)")
    
    migration_path = migration_files[-1]  # Run latest by default
    
    if not migration_path.exists():
        print(f"❌ Migration file not found: {migration_path}")
        return False
    
    migration_sql = migration_path.read_text(encoding="utf-8")
    print(f"Migration file loaded ({len(migration_sql)} bytes)")
    
    # Connect and run
    try:
        conn = await asyncpg.connect(db_url)
        print("✅ Connected to database")
        
        # Run migration
        print("Running migration...")
        await conn.execute(migration_sql)
        
        print("✅ Migration completed successfully!")
        
        # Verify tables exist
        tables = await conn.fetch("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_name LIKE 'pf_%'
            ORDER BY table_name
        """)
        
        print(f"\n📋 Created tables ({len(tables)}):")
        for t in tables:
            print(f"   - {t['table_name']}")
        
        await conn.close()
        return True
        
    except Exception as e:
        print(f"❌ Migration failed: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = asyncio.run(run_migration())
    sys.exit(0 if success else 1)
