"""
Heuristic manager - loads scoring rules from database.

This is the key to adjustable scoring without code changes.
"""

import json
import logging
from typing import Any

from app.models.scores import Heuristic, HeuristicCategory
from app.database.connection import DatabasePool


logger = logging.getLogger(__name__)


class HeuristicManager:
    """
    Manages scoring heuristics loaded from database.
    
    Heuristics define:
    - Category (holder, whale, market, social, security)
    - Name (e.g., 'top_holder_pct')
    - Weight (how much this affects final score)
    - Thresholds (what values are green/yellow/red)
    """

    def __init__(self, db_pool: DatabasePool):
        """
        Initialize heuristic manager.
        
        Args:
            db_pool: Database connection pool
        """
        self.db_pool = db_pool
        self._cache: dict[str, Heuristic] = {}
        self._loaded = False

    async def load(self) -> None:
        """Load all enabled heuristics from database."""
        query = """
            SELECT id, category, name, description, weight, thresholds, enabled, updated_at
            FROM heuristics
            WHERE enabled = true
        """
        
        rows = await self.db_pool.fetch(query)
        
        self._cache.clear()
        for row in rows:
            # Parse thresholds - asyncpg may return JSONB as string
            thresholds = row["thresholds"]
            if isinstance(thresholds, str):
                thresholds = json.loads(thresholds)
            
            heuristic = Heuristic(
                id=row["id"],
                category=HeuristicCategory(row["category"]),
                name=row["name"],
                description=row["description"],
                weight=row["weight"],
                thresholds=thresholds,
                enabled=row["enabled"],
                updated_at=row["updated_at"],
            )
            # Key: category:name
            key = f"{heuristic.category.value}:{heuristic.name}"
            self._cache[key] = heuristic
        
        self._loaded = True
        logger.info(f"Loaded {len(self._cache)} heuristics from database")

    async def reload(self) -> None:
        """Reload heuristics (for admin command)."""
        await self.load()

    def get(self, category: HeuristicCategory, name: str) -> Heuristic | None:
        """
        Get a specific heuristic.
        
        Args:
            category: Heuristic category
            name: Heuristic name
            
        Returns:
            Heuristic or None if not found
        """
        key = f"{category.value}:{name}"
        return self._cache.get(key)

    def get_by_category(self, category: HeuristicCategory) -> list[Heuristic]:
        """
        Get all heuristics in a category.
        
        Args:
            category: Heuristic category
            
        Returns:
            List of heuristics in that category
        """
        return [
            h for h in self._cache.values()
            if h.category == category
        ]

    def get_all(self) -> list[Heuristic]:
        """Get all loaded heuristics."""
        return list(self._cache.values())

    @property
    def is_loaded(self) -> bool:
        """Check if heuristics have been loaded."""
        return self._loaded
