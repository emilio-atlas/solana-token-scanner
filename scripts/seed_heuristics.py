"""
Seed default heuristics to database.

Run this after initial database setup to populate default scoring rules.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import get_settings
from app.database.connection import DatabasePool


async def seed_heuristics():
    """Seed default heuristics from SQL migration."""
    settings = get_settings()
    
    print("Connecting to database...")
    db_pool = DatabasePool(settings.database_url)
    await db_pool.connect()
    
    try:
        # Read migration file
        migration_path = Path(__file__).parent.parent / "app" / "database" / "migrations" / "001_initial.sql"
        
        if not migration_path.exists():
            print(f"Migration file not found: {migration_path}")
            return
        
        sql = migration_path.read_text()
        
        print("Running migration...")
        await db_pool.execute(sql)
        
        # Count heuristics
        count = await db_pool.fetchval("SELECT COUNT(*) FROM heuristics")
        print(f"Seeded {count} heuristics")
        
        # List them
        rows = await db_pool.fetch("SELECT category, name, weight FROM heuristics ORDER BY category, name")
        print("\nHeuristics:")
        for row in rows:
            print(f"  [{row['category']}] {row['name']} (weight: {row['weight']})")
        
        print("\nDone!")
        
    finally:
        await db_pool.disconnect()


if __name__ == "__main__":
    asyncio.run(seed_heuristics())
