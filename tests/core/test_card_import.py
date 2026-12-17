"""Exercise the public, Qt-independent import boundary with synthetic text PDFs."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest
from PIL import Image

from app.core.db import get_connection, run_migrations
from app.core.imports import (
    AmbiguousFormat,
    StagedFile,
    commit_preview,
    history,
    preview,
    stage_pdf,
    transactions,
)
from app.ingestors.base import StatementError
from app.ingestors.registry import IngestorRegistry
from tests.card_pdf import DISCOVER, KROGER, discover, kroger, pdf_bytes


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    with closing(get_connection(tmp_path / "test.db")) as db:
        run_migrations(db)
        yield db


def stage(path: Path, pages: list[list[str]]) -> StagedFile:
    path.write_bytes(pdf_bytes(*pages))
    return stage_pdf(path)


@pytest.mark.parametrize("layout", [discover, kroger])
def test_reconcile_retry_and_account_scope(
    conn: sqlite3.Connection, tmp_path: Path, layout
) -> None:
    pages = layout()
    source = stage(tmp_path / "example.pdf", pages)
    assert source.reconciled
    review = preview(conn, source, None)
    assert not history(conn)
    result = commit_preview(conn, review, {}, "Sample")
    (batch,) = history(conn)
    assert result.created and result.import_id == batch["id"]
    assert (
        batch["parser_version"] == source.version and batch["parser"] == source.parser
    )
    assert batch["validation_state"] == "reconciled"
    assert batch["coverage_start"] == source.statement.start
    assert batch["coverage_end"] == source.statement.end
    assert batch["filename"] == "example.pdf"
    assert batch["file_hash"] == source.digest
    totals = conn.execute("SELECT * FROM import_totals").fetchall()
    assert len(totals) == 3
    assert all(t["expected_cents"] == t["extracted_cents"] for t in totals)
    rows = conn.execute("SELECT * FROM source_observations ORDER BY id").fetchall()
    assert len(rows) == len(source.statement.rows) == batch["tx_count"]
    assert all(
        r["economic_type"]
        == (
            "expense"
            if r["amount"] > 0
            else ("unresolved" if layout == discover else "internal_transfer")
        )
        for r in transactions(conn)
    )
    if layout == discover:
        credit, first, second = rows
        assert credit["amount"] == -300 and "credits" in credit["locator"]
        assert first["transaction_id"] != second["transaction_id"]
        assert first["locator"] != second["locator"] and "Page 3" in second["locator"]
        assert (
            first["raw_source"] == second["raw_source"]
            and "Rewards" in first["raw_source"]
        )
        assert first["date"] == "2024-02-29" and first["post_date"] is None
        assert first["description"] == "EXAMPLE $5.00 SHOP" and first["amount"] == 1250
    else:
        payment, charge = rows
        assert payment["amount"] == -400
        assert charge["amount"] == 1500 and charge["description"] == "SAMPLE $1.23 SHOP"
        assert charge["provider_reference"] == payment["provider_reference"] == "A12"
        assert charge["date"] == "2023-12-31" and charge["post_date"] == "2024-01-02"

    before = list(conn.iterdump())
    renamed = stage(tmp_path / "copy.pdf", pages)
    retry = preview(conn, renamed, batch["account_id"])
    assert retry.existing == batch["id"]
    assert not commit_preview(conn, retry, {}).created
    assert list(conn.iterdump()) == before
    assert commit_preview(conn, preview(conn, renamed, None), {}, "Sample").created
    assert len(transactions(conn)) == 2 * len(rows)


@pytest.mark.parametrize("layout", [discover, kroger])
def test_overlap_requires_decisions(
    conn: sqlite3.Connection, tmp_path: Path, layout
) -> None:
    pages = layout()
    path = tmp_path / "example.pdf"
    first = stage(path, pages)
    original = commit_preview(conn, preview(conn, first, None), {}, "Test")
    account = history(conn)[0]["account_id"]
    pages[0].append("Duplicate layout with new metadata")
    review = preview(conn, stage(path, pages), account)
    assert review.overlapping_imports == (original.import_id,)
    assert len(review.candidates) == len(first.statement.rows)
    before = list(conn.iterdump())
    with pytest.raises(StatementError, match="overlap"):
        commit_preview(conn, review, {})
    choices: dict[str, int | None] = {
        key: options[0].transaction_id for key, options in review.candidates.items()
    }
    last = first.statement.rows[-1].locator
    with pytest.raises(StatementError, match="different"):
        commit_preview(conn, review, {**choices, last: 999})
    if layout == discover:
        assert len(review.candidates[last]) == 2
        with pytest.raises(StatementError, match="different"):
            commit_preview(conn, review, choices)
    assert list(conn.iterdump()) == before
    choices[last] = None
    commit_preview(conn, review, choices)
    assert len(transactions(conn)) == len(choices) + 1
    assert conn.execute("SELECT count(*) FROM source_observations").fetchone()[
        0
    ] == 2 * len(choices)
    assert any(
        "#1" in r["sources"] and "#2" in r["sources"] for r in transactions(conn)
    )


def test_earlier_purchase_checked_across_adjacent_statements(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    first = discover()
    first[1][-1] = first[1][-1].replace("02/29", "02/28")
    february = stage(tmp_path / "february.pdf", first)
    commit_preview(conn, preview(conn, february, None), {}, "Sample")
    account = history(conn)[0]["account_id"]

    second = discover()
    second[0][1] = "OPEN TO CLOSE DATE: 03/01/2024 - 03/31/2024"
    second[1][2] = "03/05 TEST CREDIT\t-$3.00"
    second[1][-1] = first[1][-1]
    second[2][-1] = "03/15 NEW PURCHASE\t$12.50"
    march = stage(tmp_path / "march.pdf", second)
    review = preview(conn, march, account)
    assert not review.overlapping_imports
    earlier = march.statement.rows[1]
    assert earlier.date == "2024-02-28" and earlier.post_date is None
    assert list(review.candidates) == [earlier.locator]
    with pytest.raises(StatementError, match="overlap"):
        commit_preview(conn, review, {})
    (candidate,) = review.candidates[earlier.locator]
    commit_preview(conn, review, {earlier.locator: candidate.transaction_id})
    assert len(transactions(conn)) == 5
    assert history(conn)[0]["coverage_start"] == "2024-03-01"


def test_stale_review_and_concurrent_retry(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    with conn:
        conn.execute(
            "INSERT INTO accounts VALUES (7, 'Sample', 'credit_card', 'Discover', NULL, NULL)"
        )
    pages = discover()
    first = preview(conn, stage(tmp_path / "one.pdf", pages), 7)
    pages[0].append("Reprint")
    second = preview(conn, stage(tmp_path / "two.pdf", pages), 7)
    assert commit_preview(conn, first, {}).created
    before = list(conn.iterdump())
    assert not commit_preview(conn, first, {}).created
    with pytest.raises(StatementError, match="ledger changed"):
        commit_preview(conn, second, {})
    assert list(conn.iterdump()) == before


def test_mid_batch_failure_rolls_back_account_and_every_row(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    conn.execute("""CREATE TRIGGER stop AFTER INSERT ON source_observations
                    WHEN NEW.id = 2 BEGIN SELECT RAISE(FAIL, 'forced failure'); END""")
    before = list(conn.iterdump())
    review = preview(conn, stage(tmp_path / "example.pdf", discover()), None)
    with pytest.raises(sqlite3.IntegrityError, match="forced"):
        commit_preview(conn, review, {}, "Test")
    assert not conn.in_transaction
    assert list(conn.iterdump()) == before


@pytest.mark.parametrize("layout", [discover, kroger])
@pytest.mark.parametrize("problem", ["missing row", "credits", "balance"])
def test_mismatch_cannot_commit(
    conn: sqlite3.Connection, tmp_path: Path, layout, problem: str
) -> None:
    pages = layout()
    if problem == "missing row":
        pages[-1].pop()
    elif problem == "balance":
        pages[0][-1] = "New Balance $1.00"
    else:
        pages[0][4] = (
            "Payments and Credits -$1.00" if layout == discover else "Payments $1.00CR"
        )
    source = stage(tmp_path / "example.pdf", pages)
    assert not source.reconciled
    assert any(t.expected_cents != t.extracted_cents for t in source.statement.totals)
    before = list(conn.iterdump())
    with pytest.raises(StatementError, match="reconcile"):
        commit_preview(conn, preview(conn, source, None), {}, "Sample")
    assert list(conn.iterdump()) == before


@pytest.mark.parametrize("layout", [discover, kroger])
@pytest.mark.parametrize(
    "problem",
    [
        "fraction",
        "missing control",
        "extra bad row",
        "invalid date",
        "unsupported",
        "missing date",
        "damaged control",
        "conflicting dates",
        "missing amount",
    ],
)
def test_malformed_statement(tmp_path: Path, layout, problem: str) -> None:
    pages = layout()
    if problem == "fraction":
        pages[-1][-1] = pages[-1][-1].replace(".50", ".501").replace(".00", ".001")
    elif problem == "extra bad row":
        pages[-1].append("01/15 UNREADABLE")
    elif problem == "missing date":
        pages[-1].append("UNREADABLE\t$12.50")
    elif problem == "damaged control":
        pages[0].append("Fees Charged $1.234")
    elif problem == "conflicting dates":
        pages[1].append(pages[0][1].replace("2024", "2025"))
    elif problem == "missing amount":
        pages[-1][-1] = pages[-1][-1].split("\t")[0]
    elif problem == "missing control":
        pages[0].pop(-2)
    elif problem == "unsupported":
        pages[0].append("Cash Advances $4.00")
    else:
        pages[-1][-1] = "02/30" + pages[-1][-1][5:]
    with pytest.raises(StatementError):
        stage(tmp_path / "bad.pdf", pages)


def test_discover_december_continuation_and_rewards(tmp_path: Path) -> None:
    pages = discover()
    pages[0][1] = "OPEN TO CLOSE DATE: 12/15/2023 - 01/14/2024"
    pages[1][2] = "01/02 TEST CREDIT\t-$3.00"
    pages[1][-1] = "12/31 TEST SHOP $1.00\t$12.50\tRewards $0.20"
    pages[-1] = ["\t\tRewards $3.00", "01/01 TEST SHOP\t$12.50"]
    source = stage(tmp_path / "year.pdf", pages)
    assert source.reconciled
    assert [r.date for r in source.statement.rows] == [
        "2024-01-02",
        "2023-12-31",
        "2024-01-01",
    ]


def test_wrong_institution_and_changed_file(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    path = tmp_path / "example.pdf"
    source = stage(path, discover())
    review = preview(conn, source, None)
    other = stage(path, kroger())
    commit_preview(conn, review, {}, "Example")
    (batch,) = history(conn)
    assert batch["file_hash"] == source.digest != other.digest
    with pytest.raises(StatementError, match="institution"):
        preview(conn, other, batch["account_id"])


def test_fees_interest_and_leap_day(tmp_path: Path) -> None:
    pages = kroger()
    pages[0][1] = "Open Date: 03/01/2024 Closing Date: 03/31/2024"
    pages[0][-1:] = [
        "Fees Charged $2.00",
        "Interest Charged $1.00",
        "New Balance $26.00",
    ]
    pages[1] = [
        s.replace("01/02", "03/01").replace("01/01", "02/29").replace("12/31", "02/29")
        for s in pages[1]
    ]
    pages[1] += [
        "Fees Charged",
        "03/02 03/01 F1 TEST FEE $2.00",
        "Interest Charged",
        "03/02 03/01 I1 TEST INTEREST $1.00",
    ]
    source = stage(tmp_path / "test.pdf", pages)
    assert source.reconciled
    assert source.statement.rows[1].date == "2024-02-29"
    assert [r.section for r in source.statement.rows] == [
        "credits",
        "purchases",
        "fees",
        "interest",
    ]


def test_detection_and_manual_choice(tmp_path: Path) -> None:
    path = tmp_path / "sample.pdf"
    path.write_bytes(b"invalid pdf")
    with pytest.raises(StatementError, match="Cannot read"):
        stage_pdf(path)
    Image.new("RGB", (30, 30), "white").save(path, "PDF")
    with pytest.raises(StatementError, match="Image-only"):
        stage_pdf(path)
    with pytest.raises(StatementError, match="Unsupported"):
        stage(path, [["Kroger store receipt", "Discover rewards"]])
    pages = discover()
    pages[0].append(KROGER)
    with pytest.raises(AmbiguousFormat) as exc:
        stage(path, pages)
    assert (
        len(exc.value.choices) == 2
        and IngestorRegistry.detect(DISCOVER + KROGER) is None
    )
    selected = next(name for name in exc.value.choices if "Discover" in name)
    assert stage_pdf(path, selected).reconciled
    with pytest.raises(StatementError, match="does not match"):
        stage_pdf(path, "Unknown")
