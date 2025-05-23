"""
Run migration 010: Add encrypted private key storage.
"""
import asyncio
import logging
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import get_settings
from app.database.connection import DatabasePool

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def run_migration():
    """Run the migration."""
    settings = get_settings()
    db = DatabasePool(settings.database_url)
    
    try:
        await db.connect()
        logger.info("Connected to database")
        
        # Read migration file
        migration_path = Path(__file__).parent.parent / "app" / "database" / "migrations" / "010_add_encrypted_private_key.sql"
        logger.info(f"Reading migration from: {migration_path}")
        
        if not migration_path.exists():
            logger.error(f"Migration file not found: {migration_path}")
            return
        
        migration_sql = migration_path.read_text(encoding="utf-8")
        
        # Split by semicolons and execute each statement
        # Remove comments and empty lines
        statements = []
        current_statement = []
        
        for line in migration_sql.split("\n"):
            # Skip comment-only lines
            stripped = line.strip()
            if not stripped or stripped.startswith("--"):
                continue
            
            current_statement.append(line)
            
            # Check if line ends with semicolon (end of statement)
            if stripped.endswith(";"):
                statement = "\n".join(current_statement).strip()
                if statement:
                    statements.append(statement)
                current_statement = []
        
        # Execute all statements
        logger.info(f"Executing {len(statements)} SQL statements...")
        
        for i, statement in enumerate(statements, 1):
            try:
                logger.info(f"Executing statement {i}/{len(statements)}...")
                result = await db.execute(statement)
                logger.info(f"✓ Statement {i} executed: {result}")
            except Exception as e:
                logger.error(f"✗ Error executing statement {i}: {e}")
                logger.error(f"Statement was: {statement[:200]}...")
                # Check if it's a "already exists" error (column might already exist)
                if "already exists" in str(e).lower() or "duplicate" in str(e).lower():
                    logger.warning(f"  (This is OK - column/index already exists)")
                else:
                    raise
        
        logger.info("✅ Migration completed successfully!")
        
    except Exception as e:
        logger.error(f"Migration failed: {e}", exc_info=True)
        raise
    finally:
        await db.disconnect()
        logger.info("Database connection closed")


if __name__ == "__main__":
    asyncio.run(run_migration())
