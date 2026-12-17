"""Transaction-date totals, drill-downs and charts from the same ledger rows."""

import sqlite3
from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from app.core import imports


@dataclass
class Report:
    spending: list[sqlite3.Row]
    earnings: list[sqlite3.Row]
    missing: list[str]
    unresolved: int
    checking: bool
    card_only: bool

    @property
    def net(self) -> int | None:
        if self.missing and not self.spending:
            return None
        return sum(row["amount"] for row in self.spending)

    @property
    def income(self) -> int | None:
        if not self.checking or (self.missing and not self.earnings):
            return None
        return -sum(row["amount"] for row in self.earnings)

    @property
    def purchases(self) -> list[int]:
        return [r["amount"] for r in self.spending if r["economic_type"] == "expense"]

    @property
    def average_purchase(self) -> int | None:
        amounts = self.purchases
        if not amounts:
            return None
        return int(
            (Decimal(sum(amounts)) / len(amounts)).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
        )

    @property
    def categorized(self) -> int:
        return sum(group_name(r, "category") != "Uncategorized" for r in self.spending)

    @property
    def surplus(self) -> int | None:
        if self.missing or self.unresolved or self.income is None or self.net is None:
            return None
        return self.income - self.net

    @property
    def rate(self) -> Decimal | None:
        if self.surplus is None or self.income is None or self.income <= 0:
            return None
        return Decimal(self.surplus) / self.income


def report(
    conn: sqlite3.Connection,
    start: date,
    end: date,
    account_ids: set[int] | None = None,
) -> Report:
    if start > end:
        raise ValueError("Start must be on or before end")
    accounts = conn.execute(
        "SELECT id, name, type FROM accounts ORDER BY id"
    ).fetchall()
    if account_ids is not None:
        accounts = [row for row in accounts if row["id"] in account_ids]
    active = {row["id"] for row in accounts}
    types = {row["type"] for row in accounts}
    covered = {
        interval.account_id
        for interval in imports.coverage(conn)
        if interval.status == "Imported"
        and interval.start
        and interval.end
        and interval.start <= start
        and interval.end >= end
    }
    missing = [f"{name} (#{key})" for key, name, _ in accounts if key not in covered]
    if not accounts:
        missing.append("No accounts")
    first, last = start.isoformat(), end.isoformat()
    rows = [
        r
        for r in imports.transactions(conn)
        if r["account_id"] in active and first <= r["date"] <= last
    ]
    return Report(
        [r for r in rows if r["economic_type"] in ("expense", "refund")],
        [r for r in rows if r["economic_type"] == "income"],
        missing,
        sum(r["economic_type"] == "unresolved" for r in rows),
        "checking" in types,
        types == {"credit_card"},
    )


def activity_range(
    conn: sqlite3.Connection, account_ids: set[int] | None
) -> tuple[date, date] | None:
    """Include both the selected accounts' coverage and delayed purchases."""
    days = [date.fromisoformat(day) for account, day in conn.execute("""
            SELECT account_id, min(date) FROM transactions GROUP BY account_id
            UNION ALL SELECT account_id, max(date) FROM transactions GROUP BY account_id
            UNION ALL SELECT account_id, coverage_start FROM imports WHERE status='approved'
            UNION ALL SELECT account_id, coverage_end FROM imports WHERE status='approved'
        """) if day and (account_ids is None or account in account_ids)]
    return (min(days), max(days)) if days else None


def prior_month_window(start: date, end: date, today: date) -> tuple[date, date] | None:
    """Compare full calendar months or an equal number of elapsed days."""
    if start.day != 1 or start == date.min or end > today or start > end:
        return None
    if (start.year, start.month) != (end.year, end.month):
        return None
    previous = start - timedelta(days=1)
    if end.day != monthrange(end.year, end.month)[1]:
        if end != today or end.day > previous.day:
            return None
        previous = previous.replace(day=end.day)
    return previous.replace(day=1), previous


def spending_change(current: Report, previous: Report) -> int | None:
    for month in (current, previous):
        if month.missing or month.unresolved:
            return None
    net, prior = current.net, previous.net
    return net - prior if net is not None and prior is not None else None


def group_name(row: sqlite3.Row, field: str) -> str:
    return row[field] or (
        "Uncategorized" if field == "category" else "Unknown merchant"
    )


def detail_rows(
    rows: list[sqlite3.Row], category: str = "", merchant: str = "", query: str = ""
) -> list[sqlite3.Row]:
    needle = query.casefold().strip()
    return [
        row
        for row in rows
        if (not category or group_name(row, "category") == category)
        and (not merchant or group_name(row, "merchant") == merchant)
        and (
            not needle
            or any(
                needle in (row[field] or "").casefold()
                for field in ("description", "merchant", "account", "category")
            )
        )
    ]


def breakdown(
    rows: list[sqlite3.Row], field: str, *, income: bool = False
) -> list[tuple[str, int]]:
    """Rank signed contributions. Do not lose a net refund or count transfers."""
    result: dict[str, int] = defaultdict(int)
    for row in rows:
        result[group_name(row, field)] += -row["amount"] if income else row["amount"]
    return sorted(result.items(), key=lambda item: (-item[1], item[0].casefold()))


@dataclass(frozen=True)
class Interval:
    start: date
    end: date
    cents: int
    count: int


def timeline(
    rows: list[sqlite3.Row], start: date, end: date, *, income: bool = False
) -> tuple[str, list[Interval]]:
    """Bucket the filtered rows, clipping both ends to the displayed period."""
    days = (end - start).days + 1
    if days <= 45:
        scale = "Daily"
    elif days <= 182:
        scale = "Weekly"
    elif days <= 1096:
        scale = "Monthly"
    else:
        scale = "Yearly"
    values: dict[date, list[int]] = defaultdict(list)
    for row in rows:
        day = date.fromisoformat(row["date"])
        if not start <= day <= end:
            continue
        if scale == "Weekly":
            day -= timedelta(days=(day - start).days % 7)
        elif scale == "Monthly":
            day = max(start, day.replace(day=1))
        elif scale == "Yearly":
            day = max(start, day.replace(month=1, day=1))
        values[day].append(-row["amount"] if income else row["amount"])
    result = []
    cursor = start
    while cursor <= end:
        if scale == "Yearly":
            last = min(end, date(cursor.year, 12, 31))
        elif scale == "Monthly":
            last = min(
                end, cursor.replace(day=monthrange(cursor.year, cursor.month)[1])
            )
        else:
            last = cursor + timedelta(
                days=min((end - cursor).days, 6 if scale == "Weekly" else 0)
            )
        totals = values[cursor]
        result.append(Interval(cursor, last, sum(totals), len(totals)))
        if last == end:
            break
        cursor = last + timedelta(days=1)
    return scale, result
