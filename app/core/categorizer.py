"""Rules engine for transaction categorization with LLM fallback."""

import logging
import re
import sqlite3
from typing import Optional

from app.core.models import CategoryRule, Transaction

logger = logging.getLogger(__name__)


class Categorizer:
    """Categorize transactions using rules, with optional LLM fallback."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._rules: list[CategoryRule] = []

    def load_rules(self) -> None:
        """Load category rules from the database, ordered by priority."""
        rows = self._conn.execute(
            "SELECT id, pattern, category_id, subcategory_id, priority, source "
            "FROM category_rules ORDER BY priority DESC"
        ).fetchall()

        self._rules = [
            CategoryRule(
                id=row[0],
                pattern=row[1],
                category_id=row[2],
                subcategory_id=row[3],
                priority=row[4],
                source=row[5],
            )
            for row in rows
        ]
        logger.info("Loaded %d categorization rules", len(self._rules))

    def categorize(self, description: str) -> Optional[tuple[int, Optional[int]]]:
        """Match a transaction description against rules.

        Args:
            description: The raw merchant/description string.

        Returns:
            A (category_id, subcategory_id) tuple if matched, else None.
        """
        for rule in self._rules:
            if re.search(rule.pattern, description, re.IGNORECASE):
                return (rule.category_id, rule.subcategory_id)
        return None
