"""Classification, prior imports, and atomic review on disposable ledgers."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from app.core.classification import (
    refresh_suggestions,
    review_reason,
    save_review,
    transfer_candidates,
)
from app.core.db import get_connection, run_migrations
from app.core.imports import transactions
from app.core.ledger import commit_approved_import
from tests.core.test_ledger import BATCH, PURCHASE


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    with closing(get_connection(tmp_path / "review.db")) as db:
        run_migrations(db)
        with db:
            db.execute("""INSERT INTO accounts (name,type,institution) VALUES
                ('Card','credit_card','Test'), ('Checking','checking','Test'),
                ('Savings','savings','Test')""")
        yield db


def add(db: sqlite3.Connection, account: int, *items: tuple[str, int]) -> None:
    rows = tuple(
        replace(PURCHASE, locator=str(i), description=text, amount_cents=cents)
        for i, (text, cents) in enumerate(items)
    )
    commit_approved_import(
        db, replace(BATCH, account_id=account, observations=rows, totals=())
    )


def ledger(db: sqlite3.Connection) -> dict[int, sqlite3.Row]:
    return {r["id"]: r for r in transactions(db)}


def test_default_suggestions_and_queues(conn: sqlite3.Connection) -> None:
    assert not conn.execute("SELECT * FROM category_rules").fetchall()
    add(
        conn,
        2,
        ("Payroll deposit", -300000),
        ("Transfer from savings", -300000),
        ("Deposit", -500),
        ("Card payment", 20000),
        ("POS KROGER #123", 1750),
    )
    add(
        conn,
        1,
        ("Example Goods", 20000),
        ("REFUND Example Goods", -5000),
        ("Online payment thank you", -20000),
        ("Statement credit", -400),
    )
    rows = ledger(conn)
    assert [rows[i]["economic_type"] for i in range(1, 10)] == [
        "income",
        "internal_transfer",
        "unresolved",
        "internal_transfer",
        "expense",
        "expense",
        "refund",
        "internal_transfer",
        "unresolved",
    ]
    assert rows[2]["partner"] is None
    assert (rows[5]["merchant"], rows[5]["category"]) == ("Kroger", "Groceries")
    matches = transfer_candidates(conn)
    assert matches == {4: [8], 8: [4]}
    assert review_reason(rows[3], matches) == "Unresolved type"
    assert review_reason(rows[6], matches) == "Uncategorized spend"
    assert review_reason(rows[8], matches) == "Transfer match"
    save_review(conn, 6, category_id=2)
    rows = ledger(conn)
    assert rows[6]["economic_type"] == "expense" and not rows[6]["type_overridden"]
    assert rows[7]["category"] == "Groceries" and rows[7]["merchant"] == "Example Goods"
    assert (
        sum(
            r["amount"]
            for r in rows.values()
            if r["economic_type"] in ("expense", "refund")
        )
        == 16750
    )
    save_review(conn, 3, category_id=9)
    assert ledger(conn)[3]["economic_type"] == "unresolved"


def test_card_descriptors_and_compact_payments(conn: sqlite3.Connection) -> None:
    add(
        conn,
        1,
        ("DIRECTPAY FULL BALANCE", -7000),
        ("DIRECTPAYFULLBALANCE", -7000),
        ("INTERNET PAYMENT - THANK YOU", -7000),
        ("DIRECTPAY REFUND", -800),
        ("STATEMENT CREDIT", -1000),
        ("DIRECTPAY SERVICES", 500),
        ("UNFAMILIAR MERCHANT", 1600),
    )
    rows = ledger(conn)
    for index in (1, 2, 3):
        assert rows[index]["economic_type"] == "internal_transfer"
        assert rows[index]["category"] == "Transfers"
    for index in (4, 5):
        assert rows[index]["economic_type"] == "unresolved"
        assert not rows[index]["category"]
    for index in (6, 7):
        assert rows[index]["economic_type"] == "expense"
        assert review_reason(rows[index], {}) == "Uncategorized spend"
    add(conn, 2, ("DIRECTPAY SERVICES", 7000))
    assert ledger(conn)[8]["economic_type"] == "unresolved"


def test_merchant_descriptors_and_category_precedence(conn: sqlite3.Connection) -> None:
    cases = [
        ("AMZN MKTP US*EXAMPLE", "Shopping"),
        ("AMAZON.COM*EXAMPLE", "Shopping"),
        ("WM SUPERCENTER #0123", "Shopping"),
        ("KROGER1234 SAMPLE CITY", "Groceries"),
        ("KROGER FUEL #123", "Transportation"),
        ("SHELL OIL 123456", "Transportation"),
        ("UBER *EATS HELP.UBER.COM", "Restaurants"),
        ("UBER *TRIP HELP.UBER.COM", "Transportation"),
        ("DD *DOORDASH SAMPLE", "Restaurants"),
        ("CHICK-FIL-A #123", "Restaurants"),
        ("CHIPOTLE0123 SAMPLE CITY", "Restaurants"),
        ("CVS/PHARMACY #123", "Health"),
        ("SPOTIFYUSA", "Entertainment"),
        ("EXAMPLE AIRWAYS", "Travel"),
        ("FRONTIER ONLINE DS", "Travel"),
        ("THEME PARK DINING", "Restaurants"),
        ("GIV*EXAMPLE FUND", "Giving"),
        ("FEDEX OFFICE #0000", "Services"),
        ("EVENT TICKETS", "Entertainment"),
        ("GOOGLE *YOUTUBE", "Entertainment"),
        ("ANNUAL FEE", "Fees and interest"),
        ("BUDGET RENT A CAR", "Transportation"),
        ("RENT", "Housing"),
        ("SHELL CRAFTS", None),
        ("TARGETED ADS", None),
        ("AMAZONIA", None),
        ("CAPITAL MARKETS", None),
        ("SQ *SAMPLE MARKETS", "Groceries"),
        ("TST*UNKNOWN VENDOR", None),
    ]
    add(conn, 1, *((description, 1250) for description, _ in cases))
    rows = ledger(conn)
    for index, (description, category) in enumerate(cases, 1):
        assert rows[index]["description"] == description
        assert rows[index]["category"] == category, description
        assert rows[index]["economic_type"] == "expense"


def test_corrections_help_matching_purchases_without_spreading_conflicts(
    conn: sqlite3.Connection,
) -> None:
    add(conn, 1, ("SQ *EXAMPLE #123", 750), ("EXAMPLE #456", 320), ("EXAMPLE", 800))
    add(conn, 2, ("POS EXAMPLE", 400))
    save_review(conn, 3, category_id=2)
    rows = ledger(conn)
    assert rows[1]["category"] == rows[2]["category"] == "Groceries"
    assert rows[3]["category_overridden"] and not rows[1]["category_overridden"]
    assert rows[4]["category"] is None
    refresh_suggestions(conn)
    assert ledger(conn)[1]["category"] == "Groceries"
    save_review(conn, 2, category_id=1)
    refresh_suggestions(conn)
    rows = ledger(conn)
    assert rows[1]["category"] is None
    assert rows[2]["category"] == "Restaurants" and rows[3]["category"] == "Groceries"


def test_backfill_overrides_and_changed_rules(conn: sqlite3.Connection) -> None:
    with conn:
        conn.execute("""INSERT INTO transactions
            (account_id,date,description,amount,direction) VALUES
            (1,'2023-01-01','CAFE',350,'debit'),(1,'2023-01-02','CAFE',450,'debit')""")
    refresh_suggestions(conn)
    assert ledger(conn)[1]["category"] == "Restaurants"
    save_review(
        conn, 1, merchant="Other", economic_type="internal_transfer", category_id=10
    )
    with conn:
        conn.execute(
            "INSERT INTO category_rules(pattern,category_id) VALUES ('cafe',3)"
        )
    refresh_suggestions(conn)
    rows = ledger(conn)
    assert rows[2]["category"] == "Housing"
    assert rows[1]["category"] == "Transfers"
    assert rows[1]["merchant"] == "Other" and rows[1]["description"] == "CAFE"
    assert rows[1]["economic_type"] == "internal_transfer"
    assert all(
        rows[1][f"{field}_overridden"] for field in ("category", "type", "merchant")
    )


def test_confirm_unlink_edit_relink_and_rollback(conn: sqlite3.Connection) -> None:
    add(conn, 2, ("Card payment", 1250), ("Payroll", -1250), ("Deposit", -1250))
    add(
        conn,
        1,
        ("Payment received", -1250),
        ("Payment received", -1250),
        ("Refund", -1250),
    )
    add(conn, 3, ("Transfer from checking", -1250))
    assert transfer_candidates(conn)[1] == [4, 5]
    assert all(r["partner"] is None for r in transactions(conn))
    sources = conn.execute("SELECT * FROM source_observations").fetchall()
    save_review(conn, 4, link=1)
    refresh_suggestions(conn)
    assert ledger(conn)[1]["partner"] == 4
    assert 1 not in transfer_candidates(conn).get(5, [])
    before = list(conn.iterdump())
    with pytest.raises(sqlite3.IntegrityError):
        save_review(conn, 1, economic_type="expense")
    with pytest.raises(sqlite3.IntegrityError):
        save_review(conn, 1, unlink=4, economic_type="expense", category_id=999)
    assert list(conn.iterdump()) == before
    conn.execute("""CREATE TEMP TRIGGER fail_link BEFORE INSERT ON transfer_links
        BEGIN SELECT RAISE(FAIL,'synthetic'); END""")
    with pytest.raises(sqlite3.IntegrityError, match="synthetic"):
        save_review(conn, 1, unlink=4, merchant="Edit", link=5)
    assert list(conn.iterdump()) == before
    conn.execute("DROP TRIGGER fail_link")
    save_review(conn, 1, unlink=4, merchant="Edit", link=5)
    rows = ledger(conn)
    assert rows[4]["partner"] is None and rows[1]["merchant"] == "Edit"
    assert rows[5]["partner"] == 1 and rows[1]["partner"] == 5
    assert all(rows[i]["type_overridden"] for i in (1, 5))
    save_review(conn, 1, unlink=5, economic_type="expense")
    assert ledger(conn)[1]["economic_type"] == "expense"
    assert ledger(conn)[5]["partner"] is None
    assert conn.execute("SELECT * FROM source_observations").fetchall() == sources
    assert all(
        ledger(conn)[s["transaction_id"]]["amount"] == s["amount"] for s in sources
    )


def test_transfer_window_and_ambiguous_credit(conn: sqlite3.Connection) -> None:
    add(conn, 2, ("Card payment", 1000))
    add(conn, 1, ("Statement credit", -1000), ("Payment received", -1000))
    with conn:
        conn.execute("UPDATE transactions SET date='2024-02-24' WHERE id=2")
        conn.execute("UPDATE transactions SET date='2024-02-23' WHERE id=3")
    assert transfer_candidates(conn) == {1: [2], 2: [1]}
    assert ledger(conn)[2]["economic_type"] == "unresolved"
    with pytest.raises(ValueError, match="unavailable"):
        save_review(conn, 1, link=3)
    save_review(conn, 1, link=2)
    assert ledger(conn)[2]["economic_type"] == "internal_transfer"
    assert ledger(conn)[2]["partner"] == 1


def test_multiple_purchase_categories_require_refund_review(
    conn: sqlite3.Connection,
) -> None:
    add(conn, 1, ("Kroger #1", 2000), ("Kroger #2", 1000), ("Kroger refund", -500))
    save_review(conn, 2, category_id=4)
    refund = ledger(conn)[3]
    assert review_reason(refund, {}) == "Uncategorized spend"
    save_review(conn, 3, category_id=4)
    refresh_suggestions(conn)
    assert ledger(conn)[3]["category"] == "Transportation"
    assert ledger(conn)[3]["economic_type"] == "refund"
