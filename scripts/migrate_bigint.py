"""Quick migration script to fix user_id column."""
import asyncio
import asyncpg

DATABASE_URL = "postgresql://postgres:uLMlhcVznZotmpohrUKqPETZKTUZKmZI@shuttle.proxy.rlwy.net:47665/railway"

async def migrate():
    print("Connecting to database...")
    conn = await asyncpg.connect(DATABASE_URL)
    
    try:
        print("Running migration: ALTER TABLE scan_history ALTER COLUMN user_id TYPE BIGINT")
        await conn.execute("ALTER TABLE scan_history ALTER COLUMN user_id TYPE BIGINT;")
        print("[OK] Migration successful!")
    except Exception as e:
        print(f"[ERROR] Migration failed: {e}")
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(migrate())
