"""SQLite connection management and schema migrations."""

import logging
import sqlite3
from pathlib import Path

logger = logging.getLogger(__name__)

_DB_DIR = Path.home() / ".cashcompass"
_DB_PATH = _DB_DIR / "cashcompass.db"


def get_db_path() -> Path:
    """Return the path to the SQLite database file."""
    return _DB_PATH


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a connection to the SQLite database.

    Args:
        db_path: Override path for testing. Defaults to the user-data location.

    Returns:
        An open sqlite3.Connection with foreign keys enabled.
    """
    path = db_path or _DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(path))
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    logger.info("Connected to database at %s", path)
    return conn


def run_migrations(conn: sqlite3.Connection) -> None:
    """Apply all pending SQL migration files in order.

    Migration files live in app/core/migrations/ and are named
    001_initial.sql, 002_add_budgets.sql, etc.
    """
    migrations_dir = Path(__file__).parent / "migrations"
    if not migrations_dir.exists():
        logger.warning("No migrations directory found at %s", migrations_dir)
        return

    conn.execute(
        "CREATE TABLE IF NOT EXISTS _migrations ("
        "  name TEXT PRIMARY KEY,"
        "  applied_at TEXT DEFAULT (datetime('now'))"
        ")"
    )

    applied = {
        row[0] for row in conn.execute("SELECT name FROM _migrations").fetchall()
    }

    for sql_file in sorted(migrations_dir.glob("*.sql")):
        if sql_file.name not in applied:
            logger.info("Applying migration: %s", sql_file.name)
            conn.executescript(sql_file.read_text(encoding="utf-8"))
            conn.execute(
                "INSERT INTO _migrations (name) VALUES (?)", (sql_file.name,)
            )
            conn.commit()

    logger.info("All migrations applied")
