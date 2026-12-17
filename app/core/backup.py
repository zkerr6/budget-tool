"""SQLite snapshots for CashCompass. Run with python -m app.core.backup."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from app.core.db import get_db_path


def snapshot(source: Path, target: Path) -> None:
    """Copy committed pages into a new file. Never replace an existing ledger."""
    uri = source.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as original:
        original.execute("SELECT transaction_id FROM source_observations LIMIT 0")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch(exist_ok=False)
        try:
            with closing(sqlite3.connect(target)) as copy:
                original.backup(copy)
                if copy.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise ValueError("Database integrity check failed")
                if copy.execute("PRAGMA foreign_key_check").fetchone():
                    raise ValueError("Database contains broken references")
        except (sqlite3.Error, OSError, ValueError):
            target.unlink()
            raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("backup").add_argument("file", type=Path)
    restore = commands.add_parser("restore")
    restore.add_argument("file", type=Path)
    restore.add_argument("new_directory", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "backup":
            snapshot(get_db_path(), args.file)
        else:
            args.new_directory.mkdir(parents=True, exist_ok=False)
            snapshot(args.file, args.new_directory / get_db_path().name)
    except FileExistsError:
        parser.error("Destination exists. Choose a new file or restore directory.")
    except (OSError, sqlite3.Error, ValueError):
        parser.error("Check the source ledger, destination permissions and free space.")
    print("Snapshot complete. Integrity and foreign key checks passed.")


if __name__ == "__main__":
    main()
