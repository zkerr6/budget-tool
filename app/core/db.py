"""SQLite connection management and schema migrations."""

import logging
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

logger = logging.getLogger(__name__)

_MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def get_db_path() -> Path:
    """Return the path to the SQLite database file."""
    directory = os.environ.get("CASHCOMPASS_DATA_DIR")
    root = Path(directory) if directory else Path.home() / ".cashcompass"
    return root / "cashcompass.db"


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a connection to the SQLite database.

    Args:
        db_path: Override path for testing. Defaults to the user-data location.

    Returns:
        An open sqlite3.Connection with foreign keys enabled.
    """
    path = db_path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(path))
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    logger.info("Connected to database")
    return conn


@contextmanager
def write_transaction(conn: sqlite3.Connection) -> Iterator[None]:
    """Serialize a read-before-write operation without committing caller work."""
    if conn.in_transaction:
        raise sqlite3.ProgrammingError("Expected an idle connection")
    conn.execute("PRAGMA foreign_keys = ON")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        yield


def _apply_sql(conn: sqlite3.Connection, script: str) -> None:
    # executescript implicitly commits pending work. Let SQLite recognize statement
    # boundaries, including semicolons inside quoted text and trigger bodies.
    start = 0
    for pos, char in enumerate(script, 1):
        if char == ";" and sqlite3.complete_statement(script[start:pos]):
            conn.execute(script[start:pos])
            start = pos
    if script[start:].strip():
        conn.execute(script[start:])


def run_migrations(conn: sqlite3.Connection) -> None:
    """Apply each numbered SQL file and its history entry in one transaction."""
    files = sorted(_MIGRATIONS_DIR.glob("*.sql"))
    if not files:
        raise FileNotFoundError("No SQL migrations found")
    for sql_file in files:
        with write_transaction(conn):
            conn.execute(
                "CREATE TABLE IF NOT EXISTS _migrations ("
                "  name TEXT PRIMARY KEY,"
                "  applied_at TEXT DEFAULT (datetime('now'))"
                ")"
            )
            if conn.execute(
                "SELECT 1 FROM _migrations WHERE name = ?", (sql_file.name,)
            ).fetchone():
                continue
            logger.info("Applying migration: %s", sql_file.name)
            _apply_sql(conn, sql_file.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO _migrations (name) VALUES (?)", (sql_file.name,))

    logger.info("All migrations applied")
