"""Persistence contract for an approved import, independent of parsers and Qt."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from app.core.db import get_connection, run_migrations
from app.core.ledger import CommitResult, commit_approved_import, find_approved_import
from app.core.models import ApprovedBatch, ControlTotal, SourceObservation


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    with closing(get_connection(tmp_path / "ledger.db")) as connection:
        run_migrations(connection)
        with connection:
            connection.execute("""INSERT INTO accounts (id, name, type, institution)
                   VALUES (1, 'Example', 'credit_card', 'Sample'),
                          (2, 'Example', 'checking', 'Sample')""")
        yield connection


PURCHASE = SourceObservation(
    locator="page 1 row 1",
    date="2024-02-29",
    post_date="2024-03-01",
    description="Example shop",
    amount_cents=1250,
    raw_source="Example source line",
    provider_reference="non-unique",
)
BATCH = ApprovedBatch(
    account_id=1,
    filename="sample.pdf",
    file_hash="digest-a",
    parser="synthetic",
    parser_version="1",
    coverage_start="2024-03-01",
    coverage_end="2024-03-31",
    validation_state="reconciled",
    observations=(PURCHASE, replace(PURCHASE, locator="page 1 row 2")),
    totals=(ControlTotal("purchases", 2500, 2500),),
)


def test_identical_purchases_have_distinct_sources_after_restart(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    result = commit_approved_import(conn, BATCH)
    assert result.created
    with closing(get_connection(tmp_path / "ledger.db")) as reopened:
        run_migrations(reopened)
        batch = reopened.execute("SELECT * FROM imports").fetchone()
        assert batch["id"] == result.import_id
        assert batch["tx_count"] == 2
        assert batch["validation_state"] == "reconciled"
        assert batch["coverage_start"] == BATCH.coverage_start
        assert batch["coverage_end"] == BATCH.coverage_end
        assert batch["parser"] == BATCH.parser and batch["parser_version"] == "1"
        assert tuple(reopened.execute("SELECT * FROM import_totals").fetchone()) == (
            result.import_id,
            "purchases",
            2500,
            2500,
        )
        rows = reopened.execute(
            """SELECT t.*, s.locator, s.provider_reference
               FROM transactions t JOIN source_observations s ON t.id = s.transaction_id
               WHERE s.import_id = ? ORDER BY s.locator""",
            (result.import_id,),
        ).fetchall()
        assert [row["locator"] for row in rows] == ["page 1 row 1", "page 1 row 2"]
        assert rows[0]["id"] != rows[1]["id"]
        for row in rows:
            assert row["amount"] == 1250 and row["direction"] == "debit"
            assert row["economic_type"] == "expense"
            assert (
                row["date"] == PURCHASE.date and row["post_date"] == PURCHASE.post_date
            )
            assert row["provider_reference"] == PURCHASE.provider_reference


def test_retry_is_scoped_to_account_and_approved_files(
    conn: sqlite3.Connection,
) -> None:
    with conn:
        conn.execute(
            """INSERT INTO imports (account_id, filename, file_hash, status, validation_state)
               VALUES (1, 'legacy.pdf', 'digest-a', 'legacy', 'unknown'),
                      (1, 'bad.pdf', 'digest-a', 'failed', 'failed')"""
        )
    assert find_approved_import(conn, 1, BATCH.file_hash) is None
    first = commit_approved_import(conn, BATCH)
    assert first.created
    assert find_approved_import(conn, 1, BATCH.file_hash) == first.import_id
    before = list(conn.iterdump())
    retry = commit_approved_import(conn, replace(BATCH, filename="renamed.pdf"))
    assert retry == CommitResult(first.import_id, created=False)
    assert list(conn.iterdump()) == before
    other = commit_approved_import(conn, replace(BATCH, account_id=2))
    assert other.created and other.import_id != first.import_id
    assert conn.execute("SELECT count(*) FROM transactions").fetchone()[0] == 4
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"), conn:
        conn.execute(
            """INSERT INTO imports (account_id, filename, file_hash, tx_count,
                   status, validation_state, parser, parser_version, coverage_start, coverage_end)
               SELECT account_id, filename, file_hash, tx_count, status, validation_state,
                      parser, parser_version, coverage_start, coverage_end
               FROM imports WHERE id = ?""",
            (first.import_id,),
        )


def test_resolved_overlap_keeps_both_sources_and_user_edits(
    conn: sqlite3.Connection,
) -> None:
    first = commit_approved_import(conn, BATCH)
    tx_id = conn.execute("SELECT min(id) FROM transactions").fetchone()[0]
    with conn:
        conn.execute(
            """UPDATE transactions SET category_id = 1, category_overridden = 1,
                   merchant = 'Edited', merchant_overridden = 1,
                   economic_type = 'expense', type_overridden = 1 WHERE id = ?""",
            (tx_id,),
        )
    before = conn.execute("SELECT * FROM transactions ORDER BY id").fetchall()
    linked = replace(PURCHASE, transaction_id=tx_id, raw_source="Second source")
    second = commit_approved_import(
        conn, replace(BATCH, file_hash="digest-b", observations=(linked,), totals=())
    )
    assert conn.execute("SELECT * FROM transactions ORDER BY id").fetchall() == before
    sources = conn.execute(
        "SELECT import_id, raw_source FROM source_observations WHERE transaction_id = ? ORDER BY id",
        (tx_id,),
    )
    assert [tuple(row) for row in sources] == [
        (first.import_id, PURCHASE.raw_source),
        (second.import_id, "Second source"),
    ]


def test_confirmed_coverage_can_have_no_activity(conn: sqlite3.Connection) -> None:
    empty = replace(
        BATCH,
        filename="empty.csv",
        validation_state="confirmed_csv",
        observations=(),
        totals=(),
    )
    result = commit_approved_import(conn, empty)
    row = conn.execute(
        "SELECT validation_state, coverage_start, coverage_end, tx_count "
        "FROM imports WHERE id = ?",
        (result.import_id,),
    ).fetchone()
    assert tuple(row) == ("confirmed_csv", empty.coverage_start, empty.coverage_end, 0)
    assert not conn.execute("SELECT * FROM transactions").fetchall()


@pytest.mark.parametrize(
    "invalid",
    [
        replace(BATCH, observations=(PURCHASE, PURCHASE)),
        replace(BATCH, coverage_end="2024-02-29"),
        replace(BATCH, coverage_end="2024-03-32"),
        replace(BATCH, observations=(replace(PURCHASE, date="2024-02-30"),)),
        replace(BATCH, parser_version=""),
        replace(BATCH, file_hash=""),
        # Exercise runtime checks even when an untyped caller breaks the contract.
        replace(BATCH, validation_state="failed"),  # type: ignore[arg-type]
        replace(
            BATCH,
            observations=(replace(PURCHASE, amount_cents=12.5),),  # type: ignore[arg-type]
        ),
        replace(BATCH, totals=(ControlTotal("purchases", 2501, 2500),)),
    ],
    ids=[
        "duplicate-locator",
        "reversed-period",
        "invalid-period",
        "invalid-date",
        "no-version",
        "no-digest",
        "failed-validation",
        "fractional-cents",
        "mismatch",
    ],
)
def test_invalid_batch_never_leaves_partial_writes(
    conn: sqlite3.Connection, invalid: ApprovedBatch
) -> None:
    before = list(conn.iterdump())
    with pytest.raises((sqlite3.IntegrityError, ValueError)):
        commit_approved_import(conn, invalid)
    assert not conn.in_transaction
    assert list(conn.iterdump()) == before


def test_overlap_requires_same_account_and_amount(conn: sqlite3.Connection) -> None:
    commit_approved_import(conn, BATCH)
    tx_id = conn.execute("SELECT min(id) FROM transactions").fetchone()[0]
    before = list(conn.iterdump())
    for account, cents in [(2, 1250), (1, 999)]:
        linked = replace(PURCHASE, transaction_id=tx_id, amount_cents=cents)
        batch = replace(
            BATCH,
            account_id=account,
            file_hash="digest-b",
            observations=(PURCHASE, linked),
            totals=(),
        )
        with pytest.raises(ValueError, match="account and amount"):
            commit_approved_import(conn, batch)
        assert list(conn.iterdump()) == before

    other = commit_approved_import(conn, replace(BATCH, account_id=2))
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"), conn:
        conn.execute(
            """UPDATE source_observations SET transaction_id = ?
               WHERE import_id = ? AND locator = ?""",
            (tx_id, other.import_id, PURCHASE.locator),
        )


def test_transaction_types_and_transfer_pair_constraints(
    conn: sqlite3.Connection,
) -> None:
    credit = replace(PURCHASE, amount_cents=-1250)
    commit_approved_import(conn, replace(BATCH, observations=(credit,), totals=()))
    commit_approved_import(conn, replace(BATCH, account_id=2))
    credit_id, debit_id, other_id = [
        row[0] for row in conn.execute("SELECT id FROM transactions ORDER BY id")
    ]
    with pytest.raises(sqlite3.IntegrityError), conn:
        conn.execute("UPDATE transactions SET economic_type = 'credit'")
    with pytest.raises(sqlite3.IntegrityError, match="Invalid transfer pair"), conn:
        conn.execute("INSERT INTO transfer_links VALUES (?, ?)", (debit_id, credit_id))
    with conn:
        conn.execute("UPDATE transactions SET economic_type = 'internal_transfer'")
        conn.execute("UPDATE transactions SET category_id = 2")
        conn.execute("INSERT INTO transfer_links VALUES (?, ?)", (debit_id, credit_id))
    legs = conn.execute(
        """SELECT t.amount, t.direction, t.economic_type FROM transactions t
           JOIN transfer_links l ON t.id IN (l.debit_id, l.credit_id) ORDER BY t.amount"""
    )
    assert [tuple(row) for row in legs] == [
        (-1250, "credit", "internal_transfer"),
        (1250, "debit", "internal_transfer"),
    ]
    for pair in [(other_id, credit_id), (other_id, other_id), (credit_id, other_id)]:
        with pytest.raises(sqlite3.IntegrityError), conn:
            conn.execute("INSERT INTO transfer_links VALUES (?, ?)", pair)
    with pytest.raises(sqlite3.IntegrityError, match="Unlink"), conn:
        conn.execute(
            "UPDATE transactions SET economic_type = 'expense' WHERE id = ?",
            (debit_id,),
        )
