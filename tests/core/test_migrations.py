"""Upgrade the actual 001 schema using only disposable SQLite files."""

import sqlite3
from contextlib import closing
from pathlib import Path
from shutil import copyfile

import pytest

from app.core import db
from app.core.models import ImportRecord, Transaction


def test_category_upgrade_backfills_existing_import_and_retains_corrections(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.classification import refresh_suggestions

    with closing(db.get_connection(tmp_path / "upgrade.db")) as conn:
        for name in ("001_initial.sql", "002_ledger.sql"):
            copyfile(db._MIGRATIONS_DIR / name, tmp_path / name)
        with monkeypatch.context() as patch:
            patch.setattr(db, "_MIGRATIONS_DIR", tmp_path)
            db.run_migrations(conn)
        with conn:
            conn.execute(
                "INSERT INTO accounts (id,name,type,institution) VALUES (1,'Test','credit_card','Discover')"
            )
            conn.execute("""INSERT INTO transactions
                (account_id,date,description,amount,direction,economic_type,category_id,category_overridden)
                VALUES (1,'2024-02-03','EXAMPLE AIRWAYS',1000,'debit','expense',NULL,0),
                       (1,'2024-02-04','EXAMPLE AIRWAYS',2000,'debit','expense',4,1)""")
        db.run_migrations(conn)
        refresh_suggestions(conn)
        assert (
            [
                tuple(row)
                for row in conn.execute(
                    """SELECT c.name,t.amount,t.category_overridden
               FROM transactions t JOIN categories c ON c.id=t.category_id ORDER BY t.id"""
                )
            ]
            == [("Travel", 1000, 0), ("Transportation", 2000, 1)]
        )
        before = list(conn.iterdump())
        db.run_migrations(conn)
        refresh_suggestions(conn)
        assert list(conn.iterdump()) == before


def test_fresh_database_and_repeat_startup(tmp_path: Path) -> None:
    path = tmp_path / "fresh.db"
    with closing(db.get_connection(path)) as conn:
        db.run_migrations(conn)
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert [
            row[0] for row in conn.execute("SELECT name FROM _migrations ORDER BY name")
        ] == [
            "001_initial.sql",
            "002_ledger.sql",
            "003_spending_categories.sql",
            "004_payroll.sql",
        ]
        assert conn.execute("SELECT count(*) FROM categories").fetchone()[0] == 15
        for table in (
            "imports",
            "transactions",
            "source_observations",
            "transfer_links",
        ):
            assert conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
        before = list(conn.iterdump())

    with closing(db.get_connection(path)) as conn:
        db.run_migrations(conn)
        assert list(conn.iterdump()) == before
        assert not conn.in_transaction


@pytest.fixture
def legacy_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "legacy.db"
    copyfile(db._MIGRATIONS_DIR / "001_initial.sql", tmp_path / "001_initial.sql")
    with closing(db.get_connection(path)) as conn, monkeypatch.context() as patch:
        patch.setattr(db, "_MIGRATIONS_DIR", tmp_path)
        db.run_migrations(conn)
        conn.executescript("""
            INSERT INTO accounts (id, name, type, institution)
                VALUES (7, 'Example', 'bank', 'Sample');
            UPDATE categories SET name = 'Edited' WHERE id = 1;
            INSERT INTO subcategories VALUES (23, 1, 'Sample subcategory');
            INSERT INTO category_rules (pattern, category_id, subcategory_id)
                VALUES ('Sample', 1, 23);
            INSERT INTO transactions VALUES (
                49, 7, '2024-02-29', '2024-03-01', 'Sample', -940, 'credit',
                1, 23, 'old-hash', 'original line', '2024-03-02 12:00:00'
            );
            INSERT INTO transactions (id, account_id, date, description, amount,
                                      direction, hash)
                VALUES (50, 7, '2024-03-02', 'Other', 450, 'debit', 'other-hash');
            INSERT INTO imports (id, account_id, filename, file_hash, tx_count)
                VALUES (5, 7, 'example.pdf', 'repeated', 2),
                       (9, 7, 'renamed.pdf', 'repeated', NULL);
            """)
    return path


def test_upgrade_preserves_values_and_never_guesses_provenance(legacy_db: Path) -> None:
    with closing(db.get_connection(legacy_db)) as conn:
        tables = (
            "accounts",
            "categories",
            "subcategories",
            "category_rules",
            "imports",
            "transactions",
        )
        original = {}
        for table in tables:
            rows = conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
            original[table] = [dict(row) for row in rows]

        db.run_migrations(conn)
        for table, records in original.items():
            fields = ", ".join(records[0])
            upgraded = conn.execute(f"SELECT {fields} FROM {table} ORDER BY id")
            if table == "categories":
                assert [
                    dict(row) for row in upgraded.fetchmany(len(records))
                ] == records
                assert {row["name"] for row in upgraded} == {
                    "Giving",
                    "Travel",
                    "Services",
                    "Fees and interest",
                }
                continue
            assert [dict(row) for row in upgraded] == records

        edited, other = [
            Transaction(**row)
            for row in conn.execute("SELECT * FROM transactions ORDER BY id")
        ]
        assert edited.category_overridden and not other.category_overridden
        assert edited.economic_type == other.economic_type == "unresolved"
        assert other.raw_source is None
        for row in conn.execute("SELECT * FROM imports"):
            record = ImportRecord(**row)
            assert record.status == "legacy" and record.validation_state == "unknown"
            assert record.coverage_start is record.coverage_end is None
        assert not conn.execute("SELECT * FROM source_observations").fetchall()
        assert not conn.execute("PRAGMA foreign_key_check").fetchall()

        # Even an exact copy of the old content hash no longer collides.
        conn.execute(
            """INSERT INTO transactions (account_id, date, description, amount, direction, hash)
               SELECT account_id, date, description, amount, direction, hash
               FROM transactions WHERE id = 50"""
        )
        assert conn.execute("SELECT count(*) FROM transactions").fetchone()[0] == 3


def test_history_failure_restores_legacy_schema_and_all_rows(legacy_db: Path) -> None:
    with closing(db.get_connection(legacy_db)) as conn:
        # FAIL leaves the inserted history row intact until the runner rolls back.
        conn.execute("""CREATE TRIGGER fail_history AFTER INSERT ON _migrations
               BEGIN SELECT RAISE(FAIL, 'forced history failure'); END""")
        before = list(conn.iterdump())
        with pytest.raises(sqlite3.IntegrityError, match="forced history failure"):
            db.run_migrations(conn)
        assert not conn.in_transaction
        assert list(conn.iterdump()) == before

    with closing(db.get_connection(legacy_db)) as conn:
        assert list(conn.iterdump()) == before
        conn.execute("DROP TRIGGER fail_history")
        db.run_migrations(conn)
        assert conn.execute("SELECT count(*) FROM _migrations").fetchone()[0] == 4
        assert conn.execute("SELECT count(*) FROM transactions").fetchone()[0] == 2


def test_sql_failure_rolls_back_only_pending_file(
    tmp_path: Path, legacy_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(db, "_MIGRATIONS_DIR", tmp_path)
    (tmp_path / "002_broken.sql").write_text(
        "CREATE TABLE partial (x TEXT); INSERT INTO partial VALUES ('a;b');"
        "UPDATE accounts SET name = 'changed'; INSERT INTO missing VALUES (1);",
        encoding="utf-8",
    )
    with closing(db.get_connection(legacy_db)) as conn:
        before = list(conn.iterdump())
        with pytest.raises(sqlite3.OperationalError, match="missing"):
            db.run_migrations(conn)
        assert list(conn.iterdump()) == before


def test_runner_does_not_commit_caller_work(legacy_db: Path) -> None:
    with closing(db.get_connection(legacy_db)) as conn:
        conn.execute("UPDATE accounts SET name = 'pending'")
        with pytest.raises(sqlite3.ProgrammingError, match="idle"):
            db.run_migrations(conn)
        conn.rollback()
        assert conn.execute("SELECT name FROM accounts").fetchone()[0] == "Example"
