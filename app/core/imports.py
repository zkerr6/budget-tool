"""Qt-free staging, account-scoped overlap review and approval."""

import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path

from pdfminer.pdfexceptions import PSException
from pdfplumber.utils.exceptions import PdfminerException

from app.core import payroll
from app.core.db import write_transaction
from app.core.ledger import CommitResult, find_approved_import, record_approved_import
from app.core.models import ApprovedBatch, SourceObservation
from app.ingestors import checking_csv
from app.ingestors.base import Statement, StatementError, read_lines
from app.ingestors.checking_csv import CsvFile, CsvMapping
from app.ingestors.registry import IngestorRegistry


class AmbiguousFormat(StatementError):
    def __init__(self, choices: tuple[str, ...]) -> None:
        super().__init__(
            "Multiple formats match. Choose the statement layout to validate."
        )
        self.choices = choices


@dataclass(frozen=True)
class StagedFile:
    filename: str
    digest: str
    parser: str
    version: str
    institution: str
    statement: Statement
    account_type: str
    required_controls: frozenset[str]
    csv_mapping: CsvMapping | None = None

    @property
    def reconciled(self) -> bool:
        totals = self.statement.totals
        return (
            bool(self.required_controls)
            and self.required_controls <= {t.name for t in totals}
            and all(t.expected_cents == t.extracted_cents for t in totals)
        )


def stage_csv(source: CsvFile, mapping: CsvMapping, start: str, end: str) -> StagedFile:
    """Validate the complete snapshot before offering a coverage confirmation."""
    return StagedFile(
        source.filename,
        source.digest,
        "Checking CSV",
        "1",
        "Checking",
        checking_csv.extract(source, mapping, start, end),
        account_type="checking",
        required_controls=frozenset(),
        csv_mapping=mapping,
    )


def stage_pdf(path: Path, choice: str | None = None) -> StagedFile:
    """Parse and hash one snapshot, independent of any later change on disk."""
    try:
        data = path.read_bytes()
        lines = read_lines(data)
    except StatementError:
        raise
    except (
        OSError,
        PdfminerException,
        PSException,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        OverflowError,
    ) as exc:
        raise StatementError(
            "Cannot read this PDF. Choose an intact, unlocked text statement."
        ) from exc

    matches = IngestorRegistry.matches("\n".join(line.text for line in lines))
    if not matches:
        raise StatementError(
            "Unsupported PDF. Choose a selectable-text TriNet paystub, Discover It or U.S. Bank Kroger statement."
        )
    if choice is not None:
        matches = [adapter for adapter in matches if adapter.display_name() == choice]
        if not matches:
            raise StatementError(
                "The chosen layout does not match. Select the statement again."
            )
    if len(matches) > 1:
        raise AmbiguousFormat(tuple(adapter.display_name() for adapter in matches))
    adapter = matches[0]()
    try:
        statement = adapter.extract(lines)
    except StatementError as exc:
        raise StatementError(
            f"{exc}\n\n{adapter.display_name()} (v{adapter.version})"
        ) from exc
    return StagedFile(
        path.name,
        sha256(data).hexdigest(),
        adapter.display_name(),
        adapter.version,
        adapter.institution(),
        statement,
        account_type=adapter.account_type(),
        required_controls=adapter.required_controls,
    )


@dataclass(frozen=True)
class Candidate:
    transaction_id: int
    description: str
    post_date: str | None
    references: str | None


@dataclass(frozen=True)
class Preview:
    source: StagedFile
    account_id: int | None
    existing: int | None
    overlapping_imports: tuple[int, ...]
    candidates: dict[str, tuple[Candidate, ...]]


def card_accounts(conn: sqlite3.Connection, institution: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT id, name FROM accounts WHERE type = 'credit_card' AND institution = ? ORDER BY name, id",
        (institution,),
    ).fetchall()


def destinations(conn: sqlite3.Connection, source: StagedFile) -> list[sqlite3.Row]:
    if source.account_type == "payroll":
        return []
    if source.account_type == "checking":
        return conn.execute(
            "SELECT id, name FROM accounts WHERE type = 'checking' ORDER BY name, id"
        ).fetchall()
    if source.account_type == "credit_card":
        return card_accounts(conn, source.institution)
    raise StatementError("Unsupported account type. Check the statement format.")


def preview(
    conn: sqlite3.Connection, source: StagedFile, account_id: int | None
) -> Preview:
    """An unverified reference or a matching description never auto-links a row."""
    if (source.statement.payroll is not None) != (source.account_type == "payroll"):
        raise StatementError("Check the destination and statement type.")
    if source.account_type == "payroll":
        if account_id is not None or not source.statement.payroll:
            raise StatementError("Payroll does not use a ledger account.")
        return Preview(source, None, payroll.existing(conn, source), (), {})
    if account_id is None:
        return Preview(source, None, None, (), {})
    if not any(a["id"] == account_id for a in destinations(conn, source)):
        if source.csv_mapping is not None:
            raise StatementError("Choose a checking account for this CSV.")
        if source.account_type == "checking":
            raise StatementError("Choose a checking account for this statement.")
        raise StatementError("Choose a card account for the detected institution.")
    existing = find_approved_import(conn, account_id, source.digest)
    if existing is not None:
        return Preview(source, account_id, existing, (), {})
    statement = source.statement
    overlap = conn.execute(
        """SELECT id FROM imports WHERE account_id = ? AND status = 'approved'
           AND coverage_start <= ? AND coverage_end >= ? ORDER BY id""",
        (account_id, statement.end, statement.start),
    )
    # Look outside the coverage interval too: December activity may post in January.
    index: dict[tuple[str, int], list[Candidate]] = defaultdict(list)
    if statement.rows:
        dates = [row.date for row in statement.rows]
        for item in conn.execute(
            """SELECT t.id, t.date, t.amount, t.description, t.post_date,
                      group_concat(DISTINCT s.provider_reference) AS refs
               FROM transactions t LEFT JOIN source_observations s ON s.transaction_id = t.id
               WHERE t.account_id = ? AND t.date BETWEEN ? AND ?
               GROUP BY t.id ORDER BY t.id""",
            (account_id, min(dates), max(dates)),
        ):
            index[item["date"], item["amount"]].append(
                Candidate(
                    item["id"], item["description"], item["post_date"], item["refs"]
                )
            )
    candidates = {
        row.locator: tuple(index[row.date, row.amount_cents])
        for row in statement.rows
        if (row.date, row.amount_cents) in index
    }
    return Preview(source, account_id, None, tuple(r[0] for r in overlap), candidates)


def commit_preview(
    conn: sqlite3.Connection,
    review: Preview,
    decisions: dict[str, int | None],
    new_account: str = "",
    *,
    confirm_csv: bool = False,
) -> CommitResult:
    """Require a reviewed choice per candidate row. Explicit None means keep separate."""
    source = review.source
    is_csv = source.csv_mapping is not None
    if is_csv:
        if not confirm_csv:
            raise StatementError("Confirm the CSV mapping, account and covered dates.")
    elif not source.reconciled:
        raise StatementError(
            "Totals do not reconcile. Check for missing or unreadable pages."
        )
    with write_transaction(conn):
        account_id = review.account_id
        current = preview(conn, source, account_id)
        if current.existing is not None:
            return CommitResult(current.existing, created=False)
        if current != review:
            raise StatementError(
                "The ledger changed. Reopen this preview to review the latest matches."
            )
        if decisions.keys() != current.candidates.keys():
            raise StatementError(
                "Choose a match or keep separate for every possible overlap."
            )
        if source.account_type == "payroll":
            return CommitResult(payroll.record(conn, source), created=True)
        linked = set()
        for locator, target in decisions.items():
            if target is None:
                continue
            if (
                target
                not in {item.transaction_id for item in current.candidates[locator]}
                or target in linked
            ):
                raise StatementError(
                    "Choose a different ledger row for each match or keep it separate."
                )
            linked.add(target)
        if account_id is None:
            if not new_account.strip():
                raise StatementError("Enter a name for the new account.")
            account_id = conn.execute(
                "INSERT INTO accounts (name, type, institution) VALUES (?, ?, ?) RETURNING id",
                (
                    new_account.strip(),
                    source.account_type,
                    source.institution,
                ),
            ).fetchone()[0]
        statement = source.statement
        observations = tuple(
            SourceObservation(
                locator=f"{row.locator} ({row.section})",
                date=row.date,
                post_date=row.post_date,
                description=row.description,
                amount_cents=row.amount_cents,
                raw_source=row.raw_line,
                provider_reference=row.provider_reference,
                transaction_id=decisions.get(row.locator),
            )
            for row in statement.rows
        )
        batch = ApprovedBatch(
            account_id=account_id,
            filename=source.filename,
            file_hash=source.digest,
            parser=source.parser,
            parser_version=source.version,
            coverage_start=statement.start,
            coverage_end=statement.end,
            validation_state="confirmed_csv" if is_csv else "reconciled",
            observations=observations,
            totals=statement.totals,
        )
        return record_approved_import(conn, batch)


@dataclass(frozen=True)
class CoverageRange:
    account_id: int
    account: str
    status: str
    start: date | None
    end: date | None


def coverage(conn: sqlite3.Connection) -> list[CoverageRange]:
    """Union approved intervals per account. Only interior gaps are known."""
    result: list[CoverageRange] = []
    day = timedelta(days=1)
    for row in conn.execute("""SELECT a.id, a.name, i.coverage_start, i.coverage_end
           FROM accounts a LEFT JOIN imports i ON i.account_id = a.id
             AND i.status = 'approved'
             AND i.validation_state IN ('confirmed_csv', 'reconciled')
           ORDER BY a.id, i.coverage_start, i.coverage_end"""):
        account_id, name, start, end = row
        if start is None:
            result.append(CoverageRange(account_id, name, "Unknown", None, None))
            continue
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        if result and result[-1].account_id == account_id:
            previous = result[-1]
            assert previous.start and previous.end
            if first - previous.end <= day:
                result.pop()
                first, last = previous.start, max(last, previous.end)
            else:
                result.append(
                    CoverageRange(
                        account_id, name, "Missing", previous.end + day, first - day
                    )
                )
        result.append(CoverageRange(account_id, name, "Imported", first, last))
    return result


def history(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("""SELECT i.id,i.account_id,i.filename,i.file_hash,i.tx_count,
           i.imported_at,i.status,i.validation_state,i.parser,i.parser_version,
           i.coverage_start,i.coverage_end,a.name AS account,a.institution FROM imports i
           JOIN accounts a ON a.id = i.account_id
           UNION ALL SELECT p.id,NULL,p.filename,p.file_hash,
           (SELECT count(*) FROM payroll_items WHERE paycheck_id=p.id),p.imported_at,
           'approved','reconciled',p.parser,p.parser_version,NULL,NULL,'Payroll',p.provider
           FROM paychecks p ORDER BY imported_at DESC,id DESC""").fetchall()


def transactions(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        """SELECT t.*, a.name AS account, a.institution, c.name AS category,
                  coalesce(d.credit_id, cr.debit_id) AS partner,
                  group_concat('#' || s.import_id || ' ' || s.locator ||
                      coalesce(' ref ' || s.provider_reference, ''), char(10)) AS sources
           FROM transactions t JOIN accounts a ON a.id = t.account_id
           LEFT JOIN categories c ON c.id = t.category_id
           LEFT JOIN transfer_links d ON d.debit_id=t.id
           LEFT JOIN transfer_links cr ON cr.credit_id=t.id
           LEFT JOIN source_observations s ON s.transaction_id = t.id
           GROUP BY t.id ORDER BY t.date DESC, t.id DESC"""
    ).fetchall()
