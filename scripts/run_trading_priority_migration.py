"""
Run migration 011_add_trading_priority_settings.sql to add priority and advanced trading settings.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.database.connection import DatabasePool
from app.config import get_settings


async def run_migration():
    """Run the trading priority settings migration."""
    settings = get_settings()
    
    # Create database pool
    db_pool = DatabasePool(settings.database_url)
    await db_pool.connect()
    
    try:
        # Read migration file
        migration_file = Path(__file__).parent.parent / "app" / "database" / "migrations" / "011_add_trading_priority_settings.sql"
        
        if not migration_file.exists():
            print(f"ERROR: Migration file not found: {migration_file}")
            return
        
        print(f"Reading migration file: {migration_file}")
        sql_content = migration_file.read_text()
        
        # Split by semicolons and execute each statement
        statements = []
        current_statement = []
        
        for line in sql_content.split('\n'):
            # Skip comments
            if line.strip().startswith('--'):
                continue
            
            # Skip empty lines
            if not line.strip():
                continue
            
            current_statement.append(line)
            
            # If line ends with semicolon, it's a complete statement
            if line.strip().endswith(';'):
                statement = '\n'.join(current_statement).strip()
                if statement:
                    statements.append(statement)
                current_statement = []
        
        # Execute each statement
        print(f"Executing {len(statements)} SQL statements...")
        
        for i, statement in enumerate(statements, 1):
            try:
                print(f"  [{i}/{len(statements)}] Executing statement...")
                result = await db_pool.execute(statement)
                print(f"  OK: Statement {i} executed successfully")
            except Exception as e:
                # Check if it's an "already exists" error (which is fine)
                error_msg = str(e).lower()
                if 'already exists' in error_msg or 'duplicate' in error_msg:
                    print(f"  WARNING: Statement {i} skipped (already exists): {e}")
                else:
                    print(f"  ERROR: Error executing statement {i}: {e}")
                    raise
        
        print("\nMigration completed successfully!")
        print("\nNew columns added:")
        print("  - transaction_priority")
        print("  - max_price_impact_percent")
        print("  - max_slippage_percent")
        
    except Exception as e:
        print(f"\nMigration failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        await db_pool.disconnect()


if __name__ == "__main__":
    asyncio.run(run_migration())
