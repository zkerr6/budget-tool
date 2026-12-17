"""Dashboard coverage, scope and signed contributions on a disposable ledger."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.core import reporting
from app.core.db import get_connection, run_migrations


def populate(db: sqlite3.Connection) -> None:
    with db:
        db.executescript("""
            INSERT INTO accounts (id,name,institution,type) VALUES
                (1,'Sample card','Discover','credit_card'),
                (2,'Household','Checking','checking');
            INSERT INTO imports (account_id,filename,file_hash,tx_count,status,parser,
                parser_version,coverage_start,coverage_end,validation_state)
            VALUES (1,'example.pdf','card',5,'approved','Example','1','2024-02-01','2024-02-29','reconciled'),
                   (2,'example.csv','bank',2,'approved','Example','1','2024-02-01','2024-02-29','confirmed_csv');
            INSERT INTO transactions (account_id,date,description,amount,direction,
                economic_type,merchant,category_id) VALUES
                (1,'2024-02-10','POS KROGER #123',5000,'debit','expense','Kroger',2),
                (1,'2024-02-12','KROGER REFUND',-1000,'credit','refund','Kroger',2),
                (1,'2024-02-17','CAFE',1001,'debit','expense','Cafe',1),
                (1,'2024-02-29','UNKNOWN SHOP',2000,'debit','expense','Unknown Shop',NULL),
                (1,'2024-02-15','PAYMENT RECEIVED',-20000,'credit','internal_transfer','Payment Received',10),
                (2,'2024-02-05','PAYROLL',-100000,'credit','income','Payroll',9),
                (2,'2024-02-15','CARD PAYMENT',20000,'debit','internal_transfer','Card Payment',10);
        """)


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    with closing(get_connection(tmp_path / "dashboard.db")) as db:
        run_migrations(db)
        populate(db)
        yield db


START = date(2024, 2, 1)
END = date(2024, 2, 29)


def test_calendar_comparisons(ledger: sqlite3.Connection) -> None:
    january = (date(2024, 1, 1), date(2024, 1, 31))
    assert reporting.prior_month_window(START, END, END) == january
    assert reporting.prior_month_window(START, date(2024, 2, 9), date(2024, 2, 9)) == (
        january[0],
        date(2024, 1, 9),
    )
    assert reporting.prior_month_window(START, date(2024, 2, 9), END) is None
    assert (
        reporting.prior_month_window(
            date(2024, 3, 1), date(2024, 3, 30), date(2024, 3, 30)
        )
        is None
    )
    current = reporting.report(ledger, START, END, {1})
    assert (
        reporting.spending_change(current, reporting.report(ledger, *january, {1}))
        is None
    )
    with ledger:
        ledger.execute(
            "UPDATE imports SET coverage_start='2024-01-01' WHERE account_id=1"
        )
    previous = reporting.report(ledger, *january, {1})
    assert reporting.spending_change(current, previous) == 7001
    assert reporting.spending_change(previous, current) == -7001
    previous.unresolved = 1
    assert reporting.spending_change(current, previous) is None


def test_account_scope_and_detail(ledger: sqlite3.Connection) -> None:
    household = reporting.report(ledger, START, END)
    assert (household.net, household.income, household.surplus) == (7001, 100000, 92999)
    assert household.rate == Decimal("0.92999")
    card = reporting.report(ledger, START, END, {1})
    assert card.card_only and card.net == 7001 and card.income is None
    assert card.categorized == 3 and card.average_purchase == 2667
    assert reporting.breakdown(card.spending, "category") == [
        ("Groceries", 4000),
        ("Uncategorized", 2000),
        ("Restaurants", 1001),
    ]
    filtered = reporting.detail_rows(card.spending, "Groceries", "Kroger", "rEfUnD")
    assert reporting.breakdown(filtered, "merchant") == [("Kroger", -1000)]
    assert len(reporting.detail_rows(card.spending, "Uncategorized")) == 1
    assert card.net == 7001
    bank = reporting.report(ledger, START, END, {2})
    assert bank.net == 0 and bank.surplus == 100000
    assert reporting.breakdown(bank.earnings, "merchant", income=True) == [
        ("Payroll", 100000)
    ]
    assert reporting.report(ledger, START, END, set()).net is None


def test_coverage_and_earlier_activity(ledger: sqlite3.Connection) -> None:
    with ledger:
        ledger.execute("UPDATE transactions SET date='2024-01-30' WHERE id=1")
    assert reporting.activity_range(ledger, {1}) == (date(2024, 1, 30), END)
    assert reporting.activity_range(ledger, {2}) == (START, END)
    assert reporting.activity_range(ledger, set()) is None
    partial = reporting.report(ledger, date(2024, 1, 30), END)
    assert partial.net == 7001 and partial.surplus is None and partial.missing
    assert (
        reporting.report(ledger, END + timedelta(days=1), END + timedelta(days=2)).net
        is None
    )
    with ledger:
        ledger.execute("UPDATE transactions SET economic_type='unresolved' WHERE id=7")
    assert reporting.report(ledger, START, END).surplus is None
    assert not reporting.report(ledger, START, END, {1}).unresolved


@pytest.mark.parametrize(
    ("span", "scale"),
    [(29, "Daily"), (75, "Weekly"), (400, "Monthly"), (1200, "Yearly")],
)
def test_timeline_matches_drilldown(
    ledger: sqlite3.Connection, span: int, scale: str
) -> None:
    first = date(2024, 2, 10)
    last = first + timedelta(days=span - 1)
    rows = reporting.report(ledger, START, END).spending
    name, points = reporting.timeline(rows, first, last)
    assert name == scale
    assert points[0].start == first and points[-1].end == last
    assert all(a.end + timedelta(days=1) == b.start for a, b in zip(points, points[1:]))
    assert sum(p.cents for p in points) == 7001
    assert sum(p.count for p in points) == 4
    if scale == "Daily":
        assert points[2].cents == -1000
        assert points[1].count == 0
