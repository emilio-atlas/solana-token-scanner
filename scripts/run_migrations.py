"""
Run database migrations in order.

Use this when you see errors like:
  relation "groups" does not exist
  relation "trending_tokens" does not exist

Requires DATABASE_URL in .env. Run from project root:
  python scripts/run_migrations.py

Alternatively run with psql:
  psql $DATABASE_URL -f app/database/migrations/002_groups_kols.sql
  psql $DATABASE_URL -f app/database/migrations/003_fix_scan_history.sql
  psql $DATABASE_URL -f app/database/migrations/004_group_messages_tracking.sql
"""

import asyncio
import re
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import get_settings
from app.database.connection import DatabasePool


MIGRATIONS_DIR = Path(__file__).parent.parent / "app" / "database" / "migrations"

# Run these in order (001 is usually already applied)
MIGRATION_FILES = [
    "002_groups_kols.sql",
    "003_fix_scan_history.sql",
    "004_group_messages_tracking.sql",
    "005_quick_scan_setting.sql",
]


def _split_sql(sql: str) -> list[str]:
    """Split SQL into single statements (by semicolon + newline)."""
    # Remove single-line comments
    lines = []
    for line in sql.splitlines():
        s = line.strip()
        if s.startswith("--") or not s:
            continue
        lines.append(line)
    sql_clean = "\n".join(lines)
    # Split by semicolon followed by newline (migration style)
    parts = re.split(r";\s*\n", sql_clean)
    statements = []
    for p in parts:
        stmt = p.strip()
        if not stmt:
            continue
        if not stmt.endswith(";"):
            stmt += ";"
        statements.append(stmt)
    return statements


async def run_migrations():
    """Run migration SQL files in order."""
    settings = get_settings()
    print("Connecting to database...")
    db = DatabasePool(settings.database_url)
    await db.connect()

    try:
        async with db._pool.acquire() as conn:
            for filename in MIGRATION_FILES:
                path = MIGRATIONS_DIR / filename
                if not path.exists():
                    print(f"  Skip (not found): {filename}")
                    continue
                sql = path.read_text(encoding="utf-8")
                statements = _split_sql(sql)
                for i, stmt in enumerate(statements):
                    if not stmt or stmt.startswith("--"):
                        continue
                    try:
                        await conn.execute(stmt)
                    except Exception as e:
                        msg = str(e).lower()
                        if "already exists" in msg or "duplicate" in msg:
                            pass  # Ignore
                        else:
                            print(f"  ERROR in {filename} (stmt {i+1}): {e}")
                            raise
                print(f"  OK: {filename}")
        print("Migrations done.")
    finally:
        await db.disconnect()


if __name__ == "__main__":
    asyncio.run(run_migrations())
