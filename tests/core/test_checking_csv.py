"""Synthetic checking exports through the same preview and approval as cards."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from datetime import date
from hashlib import sha256
from pathlib import Path

import pytest

from app.core.db import get_connection, run_migrations
from app.core.imports import (
    commit_preview,
    coverage,
    history,
    preview,
    stage_csv,
    transactions,
)
from app.ingestors.base import StatementError
from app.ingestors.checking_csv import Convention, CsvMapping, read_csv

HEADER = "Day,Memo,USD\n"
SIGNED = CsvMapping("Day", "Memo", Convention.INFLOW, amount="USD")
SPLIT = CsvMapping("Day", "Memo", Convention.SPLIT, debit="Out", credit="In")
START = "2024-02-01"
END = "2024-02-29"


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    with closing(get_connection(tmp_path / "test.db")) as db:
        run_migrations(db)
        yield db


def test_checking_review_provenance_and_retry(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    path = tmp_path / "checking.csv"
    raw = '02/12/2024,"Shop, ""Blue""\r\nEast",-12.30,001,02/13/2024'
    data = (
        "\ufeffDay,Memo,USD,Ref,Posted\r\n"
        "02/02/2024,Payroll,+3000.00,,\r\n"
        f"{raw}\r\n"
        "02/29/2024,Card payment,-200,ID2,\r\n"
    ).encode()
    path.write_bytes(data)
    snapshot = read_csv(path)
    path.write_text("changed after selection")
    mapping = replace(
        SIGNED, date_format="MM/DD/YYYY", reference="Ref", posted="Posted"
    )
    source = stage_csv(snapshot, mapping, START, END)
    assert not source.reconciled
    review = preview(conn, source, None)
    with pytest.raises(StatementError, match="Confirm"):
        commit_preview(conn, review, {}, "Sample")
    assert not conn.execute("SELECT * FROM accounts").fetchall()
    result = commit_preview(conn, review, {}, "Sample", confirm_csv=True)
    assert result.created
    (batch,) = history(conn)
    assert batch["validation_state"] == "confirmed_csv"
    assert batch["coverage_start"] == START and batch["coverage_end"] == END
    assert batch["file_hash"] == sha256(data).hexdigest()
    assert batch["parser_version"] == "1" and batch["parser"] == "Checking CSV"
    assert batch["tx_count"] == 3 and batch["filename"] == "checking.csv"
    assert not conn.execute("SELECT * FROM import_totals").fetchall()
    assert conn.execute("SELECT type FROM accounts").fetchone()[0] == "checking"
    rows = conn.execute("SELECT * FROM source_observations ORDER BY id").fetchall()
    assert [row["amount"] for row in rows] == [-300000, 1230, 20000]
    assert [row["locator"] for row in rows] == [
        f"Row {line} (checking CSV)" for line in (2, 3, 5)
    ]
    assert rows[1]["provider_reference"] == "001"
    assert rows[1]["post_date"] == "2024-02-13"
    assert rows[1]["description"] == 'Shop, "Blue"\r\nEast'
    assert rows[1]["raw_source"] == raw
    assert [t["economic_type"] for t in transactions(conn)] == [
        "internal_transfer",
        "expense",
        "income",
    ]
    assert [t["direction"] for t in transactions(conn)] == ["debit", "debit", "credit"]
    before = list(conn.iterdump())
    copy = tmp_path / "renamed.csv"
    copy.write_bytes(data)
    retry = preview(
        conn,
        stage_csv(read_csv(copy), mapping, START, "2024-03-01"),
        batch["account_id"],
    )
    assert retry.existing == result.import_id
    assert not commit_preview(conn, retry, {}, confirm_csv=True).created
    assert list(conn.iterdump()) == before
    assert commit_preview(conn, review, {}, "Sample", confirm_csv=True).created
    assert len(transactions(conn)) == 6


def test_failed_csv_commit_rolls_back_coverage_and_account(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    path = tmp_path / "test.csv"
    path.write_text(HEADER + "2024-02-01,Pay,5\n2024-02-10,Purchase,-1\n")
    source = stage_csv(read_csv(path), SIGNED, START, END)
    review = preview(conn, source, None)
    conn.execute(
        """CREATE TEMP TRIGGER fail_csv AFTER INSERT ON source_observations
                    WHEN NEW.id = 2 BEGIN SELECT RAISE(FAIL, 'synthetic failure'); END"""
    )
    before = list(conn.iterdump())
    with pytest.raises(sqlite3.IntegrityError, match="synthetic failure"):
        commit_preview(conn, review, {}, "Sample", confirm_csv=True)
    assert list(conn.iterdump()) == before
    assert not coverage(conn)


def test_signed_outflows_and_split(tmp_path: Path) -> None:
    path = tmp_path / "split.csv"
    path.write_text(
        "Memo,In,Day,Out,USD\nPay,2.5,29/02/2024,0,-2.5\nFee,,01/02/2024,0.01,+0.01\n"
    )
    for mapping in (SPLIT, replace(SIGNED, convention=Convention.OUTFLOW)):
        source = stage_csv(
            read_csv(path), replace(mapping, date_format="DD/MM/YYYY"), START, END
        )
        assert [row.amount_cents for row in source.statement.rows] == [-250, 1]
        assert [row.date for row in source.statement.rows] == [END, START]


@pytest.mark.parametrize(
    "invalid",
    [
        "2024-02-30,Shop,1",
        "2024-2-1,Shop,1",
        "02/11/2024,Shop,1",
        "2024-01-31,Pay,2",
        "2024-03-01,Pay,2",
        "2024-02-10, ,1",
        "2024-02-10,Missing",
        "2024-02-10,Extra,1,2",
        '2024-02-10,Bad"quote,1',
        '2024-02-10,"Missing quote,1',
        "",
        "2024-02-10,Null\0,1",
    ]
    + [
        "2024-02-04,Invalid," + value
        for value in (
            "",
            "1.001",
            "1e2",
            "NaN",
            "inf",
            "1_00",
            "--1",
            "92233720368547758.08",
        )
    ],
)
def test_bad_row_blocks_entire_batch(
    conn: sqlite3.Connection, tmp_path: Path, invalid: str
) -> None:
    path = tmp_path / "bad.csv"
    path.write_text(
        HEADER + "2024-02-02,Valid,2\n" + invalid + "\n2024-02-14,Valid,3\n"
    )
    with pytest.raises(StatementError) as problem:
        stage_csv(read_csv(path), SIGNED, START, END)
    assert "Row 3" in str(problem.value) or "null" in str(problem.value)
    assert not history(conn) and not transactions(conn) and not coverage(conn)


@pytest.mark.parametrize("values", [",", "0,0", "2,1", "-1,", ",-2", "1,x", "1.234,"])
def test_split_requires_one_positive_side(tmp_path: Path, values: str) -> None:
    path = tmp_path / "split.csv"
    path.write_text(f"Day,Memo,Out,In\n2024-02-29,Purchase,{values}\n")
    with pytest.raises(StatementError, match="Row 2"):
        stage_csv(read_csv(path), SPLIT, START, END)


@pytest.mark.parametrize(
    "data", [b"", HEADER.encode(), b"Day,,USD\n1,2,3", b"A,A,B\n1,2,3", b"\xff"]
)
def test_invalid_export(tmp_path: Path, data: bytes) -> None:
    path = tmp_path / "bad.csv"
    path.write_bytes(data)
    with pytest.raises(StatementError):
        read_csv(path)


@pytest.mark.parametrize(
    "mapping,start,end",
    [
        (SIGNED, "", END),
        (SIGNED, END, START),
        (SIGNED, START, "2024-02-30"),
        (replace(SIGNED, description="Day"), START, END),
        (replace(SIGNED, date_format="guess"), START, END),
        (replace(SIGNED, reference="Unknown"), START, END),
        (replace(SIGNED, debit="Memo"), START, END),
        (replace(SPLIT, credit=None), START, END),
    ],
)
def test_invalid_mapping_or_window(
    tmp_path: Path, mapping: CsvMapping, start: str, end: str
) -> None:
    path = tmp_path / "test.csv"
    path.write_text(HEADER + "2024-02-03,Deposit,1\n")
    with pytest.raises(StatementError):
        stage_csv(read_csv(path), mapping, start, end)


def test_identical_rows_overlap_and_account_type(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    path = tmp_path / "test.csv"
    row = "2024-02-10,Repeated,-4.99\n"
    path.write_text(HEADER + row * 2)
    source = stage_csv(read_csv(path), SIGNED, START, END)
    with conn:
        conn.execute(
            "INSERT INTO accounts VALUES (7,'Sample','credit_card','Issuer',NULL,NULL)"
        )
    with pytest.raises(StatementError, match="checking"):
        preview(conn, source, 7)
    commit_preview(conn, preview(conn, source, None), {}, "Sample", confirm_csv=True)
    first, second = transactions(conn)
    assert first["id"] != second["id"]
    path.write_text(HEADER + row)
    second_file = stage_csv(read_csv(path), SIGNED, START, END)
    review = preview(conn, second_file, first["account_id"])
    assert review.overlapping_imports == (1,)
    assert len(review.candidates["Row 2"]) == 2
    with pytest.raises(StatementError, match="every possible overlap"):
        commit_preview(conn, review, {}, confirm_csv=True)
    commit_preview(conn, review, {"Row 2": first["id"]}, confirm_csv=True)
    assert len(transactions(conn)) == 2
    assert conn.execute("SELECT count(*) FROM source_observations").fetchone()[0] == 3


def test_account_coverage(conn: sqlite3.Connection, tmp_path: Path) -> None:
    with conn:
        conn.execute("""INSERT INTO accounts (id,name,type,institution) VALUES
                     (1,'Sample','checking','Bank'),(2,'Sample','credit_card','Issuer'),
                     (3,'Other','checking','Bank')""")
        conn.execute(
            """INSERT INTO imports (account_id,filename,file_hash,tx_count,status,
                     validation_state,coverage_start,coverage_end,parser,parser_version)
                     VALUES (1,'bad','bad',0,'failed','failed','2024-02-01','2024-02-29',NULL,NULL),
                            (2,'card','card',0,'approved','reconciled','2024-02-01','2024-02-29','Card','2')"""
        )
        conn.execute(
            "INSERT INTO imports (account_id,filename,file_hash) VALUES (3,'legacy','legacy')"
        )
    path = tmp_path / "test.csv"
    for start, end in [(22, 29), (1, 8), (9, 14), (11, 20), (12, 13)]:
        day = f"2024-02-{start:02}"
        path.write_text(HEADER + f"{day},Shop,-1\n")
        source = stage_csv(read_csv(path), SIGNED, day, f"2024-02-{end:02}")
        commit_preview(conn, preview(conn, source, 1), {}, confirm_csv=True)
    assert [(r.account_id, r.status, r.start, r.end) for r in coverage(conn)] == [
        (1, "Imported", date(2024, 2, 1), date(2024, 2, 20)),
        (1, "Missing", date(2024, 2, 21), date(2024, 2, 21)),
        (1, "Imported", date(2024, 2, 22), date(2024, 2, 29)),
        (2, "Imported", date(2024, 2, 1), date(2024, 2, 29)),
        (3, "Unknown", None, None),
    ]
