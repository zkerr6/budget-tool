"""SQLite boundary for reviewed imports. No parsing or overlap inference here."""

import sqlite3
from dataclasses import dataclass

from app.core.classification import apply_suggestions
from app.core.db import write_transaction
from app.core.models import ApprovedBatch, SourceObservation


@dataclass(frozen=True)
class CommitResult:
    import_id: int
    created: bool


def find_approved_import(
    conn: sqlite3.Connection, account_id: int, file_hash: str
) -> int | None:
    """Look up an exact retry for preview. Commit repeats this check under lock."""
    row = conn.execute(
        "SELECT id FROM imports WHERE account_id = ? AND file_hash = ? "
        "AND status = 'approved'",
        (account_id, file_hash),
    ).fetchone()
    return row[0] if row else None


def commit_approved_import(
    conn: sqlite3.Connection, batch: ApprovedBatch
) -> CommitResult:
    """Persist a reviewed batch atomically, or return its existing ID unchanged.

    The caller supplies the file digest, validated coverage, and overlap decisions.
    New ledger rows receive suggestions before commit.
    """
    with write_transaction(conn):
        return record_approved_import(conn, batch)


def record_approved_import(
    conn: sqlite3.Connection, batch: ApprovedBatch
) -> CommitResult:
    """Insert under the caller's write lock, after any final review checks."""
    if not conn.in_transaction:
        raise sqlite3.ProgrammingError("Expected an active import transaction")
    existing = find_approved_import(conn, batch.account_id, batch.file_hash)
    if existing is not None:
        return CommitResult(existing, created=False)

    import_id = conn.execute(
        """INSERT INTO imports (
               account_id, filename, file_hash, tx_count, status, validation_state,
               parser, parser_version, coverage_start, coverage_end
           ) VALUES (?, ?, ?, ?, 'approved', ?, ?, ?, ?, ?) RETURNING id""",
        (
            batch.account_id,
            batch.filename,
            batch.file_hash,
            len(batch.observations),
            batch.validation_state,
            batch.parser,
            batch.parser_version,
            batch.coverage_start,
            batch.coverage_end,
        ),
    ).fetchone()[0]

    for total in batch.totals:
        if (
            type(total.expected_cents) is not int
            or type(total.extracted_cents) is not int
        ):
            raise ValueError("Control totals must be integer cents")
        if total.expected_cents != total.extracted_cents:
            raise ValueError("Statement control total mismatch")
        conn.execute(
            "INSERT INTO import_totals (import_id, name, expected_cents, "
            "extracted_cents) VALUES (?, ?, ?, ?)",
            (import_id, total.name, total.expected_cents, total.extracted_cents),
        )

    for row in batch.observations:
        _record_observation(conn, batch.account_id, import_id, row)
    apply_suggestions(conn)
    return CommitResult(import_id, created=True)


def _record_observation(
    conn: sqlite3.Connection, account_id: int, import_id: int, row: SourceObservation
) -> None:
    if type(row.amount_cents) is not int:
        raise ValueError("Amount must be integer cents")

    transaction_id = row.transaction_id
    if transaction_id is None:
        transaction_id = conn.execute(
            """INSERT INTO transactions (
                   account_id, date, post_date, description, amount, direction, raw_source
               ) VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING id""",
            (
                account_id,
                row.date,
                row.post_date,
                row.description,
                row.amount_cents,
                "credit" if row.amount_cents < 0 else "debit",
                row.raw_source,
            ),
        ).fetchone()[0]
    elif not conn.execute(
        "SELECT 1 FROM transactions WHERE id = ? AND account_id = ? AND amount = ?",
        (transaction_id, account_id, row.amount_cents),
    ).fetchone():
        raise ValueError("Linked transaction must match the account and amount")

    conn.execute(
        """INSERT INTO source_observations (
               account_id, import_id, transaction_id, locator, provider_reference,
               date, post_date, description, amount, raw_source
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            account_id,
            import_id,
            transaction_id,
            row.locator,
            row.provider_reference,
            row.date,
            row.post_date,
            row.description,
            row.amount_cents,
            row.raw_source,
        ),
    )
