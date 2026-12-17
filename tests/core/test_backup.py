"""Snapshot safety and committed-page consistency."""

import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest

from app.core.backup import main, snapshot
from app.core.db import get_connection, run_migrations


def test_live_wal_snapshot(tmp_path: Path) -> None:
    source = tmp_path / "source.db"
    backup = tmp_path / "copies" / "trial.db"
    with closing(get_connection(source)) as conn:
        run_migrations(conn)
        conn.execute("PRAGMA journal_mode=WAL")
        sql = (
            "INSERT INTO accounts(name,type,institution) VALUES (?, 'checking','Test')"
        )
        conn.execute(sql, ("Committed",))
        conn.commit()
        conn.execute(sql, ("Pending",))
        snapshot(source, backup)
        conn.commit()
        with pytest.raises(FileExistsError):
            snapshot(source, backup)
    with closing(sqlite3.connect(backup)) as copy:
        assert copy.execute("SELECT name FROM accounts").fetchall() == [("Committed",)]


def test_invalid_sources(tmp_path: Path) -> None:
    source = tmp_path / "missing.db"
    target = tmp_path / "backup.db"
    with pytest.raises(sqlite3.Error):
        snapshot(source, target)
    assert not source.exists()
    source.write_bytes(b"not sqlite")
    with pytest.raises(sqlite3.Error):
        snapshot(source, target)
    assert not target.exists()


def test_restore_refuses_existing_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "backup.db"
    with closing(get_connection(source)) as conn:
        run_migrations(conn)
    monkeypatch.setattr(sys, "argv", ["backup", "restore", str(source), str(tmp_path)])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code != 0
    assert not (tmp_path / "cashcompass.db").exists()
