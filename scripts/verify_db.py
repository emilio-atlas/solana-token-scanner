"""Verify database schema."""
import asyncio
import asyncpg

DATABASE_URL = "postgresql://postgres:uLMlhcVznZotmpohrUKqPETZKTUZKmZI@shuttle.proxy.rlwy.net:47665/railway"

async def verify():
    conn = await asyncpg.connect(DATABASE_URL)
    
    try:
        result = await conn.fetch("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = 'scan_history' AND column_name = 'user_id';
        """)
        
        if result:
            print(f"user_id column type: {result[0]['data_type']}")
        else:
            print("Table or column not found")
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(verify())
