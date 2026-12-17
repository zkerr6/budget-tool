"""Payroll approval, reporting and explicitly confirmed bank observations."""

import re
import sqlite3
from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.core.db import write_transaction
from app.ingestors.base import StatementError

if TYPE_CHECKING:
    from app.core.imports import StagedFile


def existing(conn: sqlite3.Connection, source: "StagedFile") -> int | None:
    s = source.statement
    stub = s.payroll
    assert stub
    row = conn.execute(
        """SELECT id FROM paychecks WHERE file_hash=? OR
        (provider=? AND period_start=? AND period_end=? AND pay_date=? AND gross=? AND net=?)""",
        (
            source.digest,
            source.institution,
            s.start,
            s.end,
            stub.pay_date,
            stub.summary("Gross pay").current,
            stub.summary("Net pay").current,
        ),
    ).fetchone()
    return row[0] if row else None


def record(conn: sqlite3.Connection, source: "StagedFile") -> int:
    s = source.statement
    stub = s.payroll
    if not conn.in_transaction or not stub or not source.reconciled or s.rows:
        raise StatementError("Reopen and validate the complete paycheck before saving.")
    key = conn.execute(
        """INSERT INTO paychecks(filename,file_hash,provider,parser,parser_version,
        period_start,period_end,pay_date,gross,net) VALUES (?,?,?,?,?,?,?,?,?,?) RETURNING id""",
        (
            source.filename,
            source.digest,
            source.institution,
            source.parser,
            source.version,
            s.start,
            s.end,
            stub.pay_date,
            stub.summary("Gross pay").current,
            stub.summary("Net pay").current,
        ),
    ).fetchone()[0]
    conn.executemany(
        """INSERT INTO payroll_items(paycheck_id,section,label,current,ytd,locator)
        VALUES(?,?,?,?,?,?)""",
        [(key, i.section, i.label, i.current, i.ytd, i.locator) for i in stub.items],
    )
    conn.executemany(
        "INSERT INTO payroll_controls VALUES(?,?,?,?)",
        [(key, t.name, t.expected_cents, t.extracted_cents) for t in s.totals],
    )
    return key


def candidates(conn: sqlite3.Connection, item: int) -> list[sqlite3.Row]:
    return conn.execute(
        """SELECT * FROM payroll_candidates c WHERE item_id=?
        AND NOT EXISTS(SELECT 1 FROM deposit_links l WHERE l.transaction_id=c.transaction_id)
        ORDER BY date, transaction_id""",
        (item,),
    ).fetchall()


def match(conn: sqlite3.Connection, item: int, transaction: int | None) -> None:
    with write_transaction(conn):
        if transaction is None:
            conn.execute("DELETE FROM deposit_links WHERE item_id=?", (item,))
        else:
            try:
                conn.execute(
                    "INSERT INTO deposit_links VALUES (?,?)", (item, transaction)
                )
            except sqlite3.IntegrityError as exc:
                raise StatementError(
                    "Deposit unavailable. Refresh Payroll and review the matches again."
                ) from exc


def periods(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("""SELECT p.*,
        (SELECT current FROM payroll_items WHERE paycheck_id=p.id AND section='Summary' AND label='Taxes') AS taxes,
        (SELECT current FROM payroll_items WHERE paycheck_id=p.id AND section='Summary' AND label='Deductions') AS deductions
        FROM paychecks p ORDER BY pay_date,id""").fetchall()


@dataclass
class PayrollReport:
    amounts: dict[str, int]
    breakdown: dict[tuple[str, str], int]
    snapshot: list[sqlite3.Row]
    allocations: list[sqlite3.Row]


def report(conn: sqlite3.Connection, checks: list[sqlite3.Row]) -> PayrollReport:
    amounts: dict[str, int] = {}
    details: dict[tuple[str, str], int] = {}
    if not checks:
        return PayrollReport(amounts, details, [], [])
    ids = [r["id"] for r in checks]
    marks = ",".join("?" for _ in ids)
    for section, label, value in conn.execute(
        f"""SELECT section,label,sum(current)
        FROM payroll_items WHERE paycheck_id IN ({marks}) AND current IS NOT NULL
        GROUP BY section,label ORDER BY section,label""",
        ids,
    ):
        if section == "Summary":
            amounts[label] = value
        elif section != "Direct deposit":
            details[section, label] = value
            if re.search(
                r"\b(?:401\s*\(?k|403\s*\(?b|457\b|retirement|pension|simple ira|roth\b)",
                label,
                re.I,
            ):
                if section in (
                    "Before tax",
                    "After tax",
                    "Taxable benefits",
                    "Non-taxable benefits",
                ):
                    name = (
                        "Retirement"
                        if section in ("Before tax", "After tax")
                        else "Employer retirement"
                    )
                    amounts[name] = amounts.get(name, 0) + value
    snapshot = conn.execute(
        """SELECT section,label,ytd,locator FROM payroll_items
        WHERE paycheck_id=? AND ytd IS NOT NULL ORDER BY section!='Summary',id""",
        (ids[-1],),
    ).fetchall()
    allocations = conn.execute(
        f"""SELECT d.*,l.transaction_id,a.name AS account,t.date,t.description,t.economic_type
        FROM payroll_allocations d LEFT JOIN deposit_links l ON l.item_id=d.id
        LEFT JOIN transactions t ON t.id=l.transaction_id LEFT JOIN accounts a ON a.id=t.account_id
        WHERE d.paycheck_id IN ({marks}) ORDER BY d.pay_date DESC,d.id""",
        ids,
    ).fetchall()
    return PayrollReport(amounts, details, snapshot, allocations)
