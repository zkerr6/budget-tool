"""Synthetic payroll through the same staging and approval boundary as the desktop."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import date
from pathlib import Path
from shutil import copyfile

import pytest

from app.core import db, imports, payroll, reporting
from app.ingestors.base import StatementError
from app.ingestors.checking_csv import Convention, CsvMapping, read_csv
from tests.payroll_pdf import stub


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    with closing(db.get_connection(tmp_path / "pay.db")) as connection:
        db.run_migrations(connection)
        yield connection


def stage(tmp_path: Path, data: bytes) -> imports.StagedFile:
    path = tmp_path / "synthetic.pdf"
    path.write_bytes(data)
    return imports.stage_pdf(path)


def test_adjacent_words_and_split_decimals(tmp_path: Path) -> None:
    source = stage(
        tmp_path,
        stub(
            broken=(
                "Basic Life" + " " * 31 + "5.00",
                "Basic Life" + " " * 28 + "EE 5.00",
            )
        ),
    )
    assert source.reconciled and source.statement.payroll
    assert any(i.label == "Basic Life EE" for i in source.statement.payroll.items)
    split = stage(tmp_path, stub(broken=(" 30.00", "30 .00")))
    assert split.reconciled


def test_competing_amounts_still_block(tmp_path: Path) -> None:
    with pytest.raises(
        StatementError,
        match="Ambiguous amount column in Non-taxable benefits / current",
    ) as error:
        stage(tmp_path, stub(broken=("   30.00", "1.00 30.00")))
    assert "30.00" not in str(error.value) and "v4" in str(error.value)


def test_footer_cannot_hide_financial_rows(tmp_path: Path) -> None:
    with pytest.raises(StatementError):
        stage(
            tmp_path,
            stub(
                footer=True,
                broken=("Call us at the sample office for help", "Fee 3.00"),
            ),
        )


def test_sparse(tmp_path: Path) -> None:
    source = stage(tmp_path, stub(sparse=True, split=False))
    data = source.statement.payroll
    assert source.reconciled and data
    assert [r.current for r in data.items if r.section == "Earnings"] == [300000, None]
    assert [r.current for r in data.items if r.section == "Direct deposit"] == [245000]


def test_near_miss(tmp_path: Path) -> None:
    with pytest.raises(StatementError, match="Unsupported"):
        stage(tmp_path, stub(broken=("Current Hours and Earnings", "Hours")))


def test_layouts(tmp_path: Path) -> None:
    results = []
    for data in (
        stub(),
        stub(filled=False),
        stub(multiple=True),
        stub(footer=True),
        stub(footer=True, filled=False),
    ):
        source = stage(tmp_path, data)
        s = source.statement
        assert source.account_type == "payroll" and source.reconciled and not s.rows
        assert (s.start, s.end) == ("2024-02-01", "2024-02-15")
        assert s.payroll and s.payroll.pay_date == "2024-02-15"
        items = [(i.section, i.label, i.current, i.ytd) for i in s.payroll.items]
        assert ("Before tax", "Medical", 4000, 8000) in items
        assert ("After tax", "Hospital Indemnity", 5000, 10000) in items
        assert ("Summary", "Employer", 33500, 67000) in items
        assert ("Summary", "Net pay", 245000, 490000) in items
        assert ("Taxes", "OH TESTVILLE Withholding", 2000, 4000) in items
        assert ("Earnings", "Bonus", 20000, None) in items
        assert ("Earnings", "Overtime", 10000, None) in items
        assert ("Earnings", "Regular", None, 570000) in items
        assert ("Taxes", "Fed MED/EE", 3000, 6000) in items
        assert ("Taxes", "Fed OASDI/EE", 10000, 20000) in items
        assert "Taylor" not in str(items) and "9876" not in str(items)
        results.append((items, s.totals))
    assert all(result == results[0] for result in results)


@pytest.mark.parametrize(
    "bad",
    [
        ("6,000.00", "6,000.01"),
        ("2,905.00", "2,905.01"),
        ("800.00", "800.01"),
        ("450.00", "450.01"),
        ("335.00", "335.01"),
        ("150.00", "151.00"),
        ("3,000.00", "3,001.00"),
        ("4,900.00", "4,900.01"),
    ],
)
def test_mismatch(
    conn: sqlite3.Connection, tmp_path: Path, bad: tuple[str, str]
) -> None:
    source = stage(tmp_path, stub(broken=bad))
    assert not source.reconciled
    with pytest.raises(StatementError, match="reconcile"):
        imports.commit_preview(conn, imports.preview(conn, source, None), {})
    assert not imports.history(conn)


@pytest.mark.parametrize(
    "bad",
    [
        ("Total Taxes", "Mystery"),
        ("6,000.00", "6,000.xx"),
        ("Year-to-Date", "Current"),
        ("2,000.00", "        "),
    ],
)
def test_incomplete(tmp_path: Path, bad: tuple[str, str]) -> None:
    with pytest.raises(StatementError, match="TriNet.*v4") as error:
        stage(tmp_path, stub(broken=bad))
    assert "Taylor" not in str(error.value) and "9876" not in str(error.value)


def test_retry_and_periods(conn: sqlite3.Connection, tmp_path: Path) -> None:
    for data, created in [
        (stub(), True),
        (stub(), False),
        (stub(filled=False), False),
        (stub(benefits=False, deposit=False, second=True), True),
    ]:
        source = stage(tmp_path, data)
        assert (
            imports.commit_preview(
                conn, imports.preview(conn, source, None), {}
            ).created
            == created
        )
    assert len(imports.history(conn)) == 2
    assert not imports.transactions(conn) and not imports.coverage(conn)
    assert not conn.execute("SELECT * FROM accounts").fetchall()
    checks = payroll.periods(conn)
    result = payroll.report(conn, checks)
    assert result.amounts["Net pay"] == 505000 and result.amounts["Gross pay"] == 600000
    assert (
        result.amounts["Retirement"] == 6000
        and result.amounts["Employer retirement"] == 3000
    )
    assert [r["ytd"] for r in result.snapshot if r["label"] == "Net pay"] == [520000]
    assert sorted(d["amount"] for d in result.allocations) == [45000, 200000, 260000]
    assert "Deductions" in payroll.report(conn, checks[1:]).amounts
    assert imports.history(conn)[0]["coverage_start"] is None


def bank(conn: sqlite3.Connection, path: Path, account: str, rows: str) -> None:
    path.write_text("Date,Memo,Amount\n" + rows)
    mapping = CsvMapping("Date", "Memo", Convention.INFLOW, amount="Amount")
    staged = imports.stage_csv(read_csv(path), mapping, "2024-02-01", "2024-02-29")
    imports.commit_preview(
        conn, imports.preview(conn, staged, None), {}, account, confirm_csv=True
    )


@pytest.mark.parametrize("pay_first", [True, False])
def test_match(conn: sqlite3.Connection, tmp_path: Path, pay_first: bool) -> None:
    source = stage(tmp_path, stub())
    review = imports.preview(conn, source, None)
    if pay_first:
        imports.commit_preview(conn, review, {})
        assert not payroll.candidates(
            conn, payroll.report(conn, payroll.periods(conn)).allocations[0]["id"]
        )
    bank(
        conn,
        tmp_path / "a.csv",
        "One",
        "2024-02-16,Payroll,2000\n2024-02-16,Other,2000\n2024-02-01,Other,2000\n",
    )
    bank(conn, tmp_path / "b.csv", "Two", "2024-02-13,Payroll,450\n")
    with conn:
        conn.execute(
            "UPDATE transactions SET merchant='Mine',merchant_overridden=1 WHERE id=1"
        )
    before = [tuple(r) for r in imports.transactions(conn)]
    if not pay_first:
        imports.commit_preview(conn, review, {})
    a, b = payroll.report(conn, payroll.periods(conn)).allocations
    assert not a["transaction_id"] and len(payroll.candidates(conn, a["id"])) == 2
    with pytest.raises(StatementError):
        payroll.match(conn, a["id"], 3)
    payroll.match(conn, a["id"], 1)
    payroll.match(conn, b["id"], 4)
    assert [tuple(r) for r in imports.transactions(conn)] == before
    assert reporting.report(conn, date(2024, 2, 1), date(2024, 2, 29)).income == 245000
    with closing(db.get_connection(tmp_path / "pay.db")) as reopened:
        db.run_migrations(reopened)
        assert [
            r["transaction_id"]
            for r in payroll.report(reopened, payroll.periods(reopened)).allocations
        ] == [1, 4]
    payroll.match(conn, b["id"], None)
    with conn:
        conn.execute("UPDATE transactions SET economic_type='refund' WHERE id=1")
    assert not conn.execute("SELECT * FROM deposit_links").fetchall()


def test_import_rollback(conn: sqlite3.Connection, tmp_path: Path) -> None:
    source = stage(tmp_path, stub())
    conn.execute(
        "CREATE TRIGGER fail BEFORE INSERT ON payroll_controls BEGIN SELECT RAISE(FAIL,'forced'); END"
    )
    with pytest.raises(sqlite3.IntegrityError):
        imports.commit_preview(conn, imports.preview(conn, source, None), {})
    assert (
        not imports.history(conn)
        and not conn.execute("SELECT * FROM payroll_items").fetchall()
    )


def test_migration_rollback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for path in db._MIGRATIONS_DIR.glob("00[123]*.sql"):
        copyfile(path, tmp_path / path.name)
    with closing(db.get_connection(tmp_path / "upgrade.db")) as conn:
        with monkeypatch.context() as patch:
            patch.setattr(db, "_MIGRATIONS_DIR", tmp_path)
            db.run_migrations(conn)
        bank(conn, tmp_path / "bank.csv", "One", "2024-02-16,Payroll,2000\n")
        conn.execute(
            "CREATE TRIGGER fail AFTER INSERT ON _migrations BEGIN SELECT RAISE(FAIL,'forced'); END"
        )
        original = list(conn.iterdump())
        with pytest.raises(sqlite3.IntegrityError):
            db.run_migrations(conn)
        assert original == list(conn.iterdump())
        conn.execute("DROP TRIGGER fail")
        db.run_migrations(conn)
        assert imports.transactions(conn)[0]["economic_type"] == "income"
        assert not payroll.periods(conn)


def test_same_deposit_cannot_pay_two_allocations(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    # A statement without deposit detail can still be linked by its net pay.
    source = stage(tmp_path, stub(deposit=False))
    imports.commit_preview(conn, imports.preview(conn, source, None), {})
    bank(conn, tmp_path / "bank.csv", "One", "2024-02-15,Other,2450\n")
    (allocation,) = payroll.report(conn, payroll.periods(conn)).allocations
    assert allocation["label"] == "Net pay"
    payroll.match(conn, allocation["id"], 1)
    assert imports.transactions(conn)[0]["economic_type"] == "unresolved"
    assert reporting.report(conn, date(2024, 2, 1), date(2024, 2, 29)).income == 0
    other = stage(tmp_path, stub(deposit=False).replace(b"02/15/2024", b"02/16/2024"))
    imports.commit_preview(conn, imports.preview(conn, other, None), {})
    pending = payroll.report(conn, payroll.periods(conn)).allocations[0]
    assert not payroll.candidates(conn, pending["id"])
    with pytest.raises(StatementError):
        payroll.match(conn, pending["id"], 1)
    payroll.match(conn, allocation["id"], None)
    assert len(payroll.candidates(conn, pending["id"])) == 1


def test_unexpected_deposit_type(conn: sqlite3.Connection, tmp_path: Path) -> None:
    with pytest.raises(StatementError, match="TriNet"):
        stage(tmp_path, stub(broken=("Checking", "Unknown ")))
    assert not imports.history(conn)


@pytest.mark.parametrize(
    "contact",
    [
        "Support 1.800.555.0199",
        "800.555.0199",
        "+1 (800) 555-0199",
        "Example Office | 800-555-0199 | example.invalid",
        "Contact 1.800.TRINET8",
        "Tel: 800 . 555 . 0199",
        "Questions? 800.555.0199 ext 10",
        "800.555.0199  Fax 800.555.0111",
    ],
)
@pytest.mark.parametrize("indent", [0, 84, 110])
def test_contact_geometry(tmp_path: Path, contact: str, indent: int) -> None:
    source = stage(
        tmp_path,
        stub(
            footer=True,
            footer_lines=("Fictional Company", " " * indent + contact, "Page 1 of 1"),
        ),
    )
    assert source.version == "4" and source.reconciled
    assert source.statement.payroll
    assert source.statement.payroll.summary("Net pay").current == 245000
    assert "555" not in repr(source.statement.payroll)


@pytest.mark.parametrize(
    "gap,split,benefits,sparse",
    [
        (0, False, True, True),
        (1, True, False, False),
        (3, False, False, True),
        (5, True, True, False),
    ],
)
def test_footer_preserves_every_field(
    tmp_path: Path, gap: int, split: bool, benefits: bool, sparse: bool
) -> None:
    def document(footer: bool) -> tuple[object, ...]:
        s = stage(
            tmp_path,
            stub(
                footer=footer,
                split=split,
                benefits=benefits,
                sparse=sparse,
                gap=gap,
                footer_lines=(" " * 110 + "Support 800.555.0101",),
            ),
        ).statement
        assert s.payroll
        return (
            s.start,
            s.end,
            s.payroll.pay_date,
            s.totals,
            [(i.section, i.label, i.current, i.ytd) for i in s.payroll.items],
        )

    assert document(True) == document(False)


@pytest.mark.parametrize(
    "tail",
    [
        "Fee 4 .00",
        "Bonus 50",
        "2,000.00",
        "($12.00)",
        "Checking 1234 900.00",
        "Savings 200",
        "Total 300.00",
        "Adjustment 0",
        "USD 17",
        "Support 800.555.0199 | 12.00",
        "Support 800.555.0199 | Fee 45",
        "800.555.0199 2.00",
        "Direct Deposit",
        "Total Deductions 500",
    ],
)
@pytest.mark.parametrize("indent", [0, 90, 110])
def test_post_total_activity_blocks(tmp_path: Path, tail: str, indent: int) -> None:
    with pytest.raises(StatementError, match="TriNet.*v4") as error:
        stage(
            tmp_path,
            stub(
                footer=True, footer_lines=("Support 800.555.0100", " " * indent + tail)
            ),
        )
    assert "555" not in str(error.value)


def test_contact_does_not_override_validation(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    source = stage(tmp_path, stub(footer=True, broken=("800.00", "800.01")))
    assert not source.reconciled
    with pytest.raises(StatementError, match="reconcile"):
        imports.commit_preview(conn, imports.preview(conn, source, None), {})
    assert not imports.history(conn)


@pytest.mark.parametrize("multiple", [False, True])
@pytest.mark.parametrize("split", [False, True])
def test_shared_baselines_and_contact_on_final_page(
    tmp_path: Path, multiple: bool, split: bool
) -> None:
    def parse(contact: tuple[str, ...] | None) -> imports.StagedFile:
        return stage(
            tmp_path, stub(multiple=multiple, split=split, footer_lines=contact)
        )

    plain = parse(None)
    variant = parse(
        (
            " " * 80 + "Help +1.800.555.0199 | example.invalid",
            " " * 108 + "Page 2 of 2" if multiple else "Page 1 of 1",
        )
    )
    assert plain.statement == variant.statement and variant.reconciled
    with pytest.raises(StatementError, match="Possible additional amount"):
        parse((" " * 110 + "800.555.0101 | 7.99",))


@pytest.mark.parametrize("reverse", [False, True])
def test_same_date_supplemental_check(
    tmp_path: Path, conn: sqlite3.Connection, reverse: bool
) -> None:
    regular = stage(tmp_path, stub())
    extra = stage(tmp_path, stub(supplemental=True))
    assert regular.reconciled and extra.reconciled
    controls = {t.name: t for t in extra.statement.totals}
    assert controls["Fed taxable gross (current)"].extracted_cents == 50000
    assert controls["Fed taxable gross (ytd)"].extracted_cents == 581000
    assert "starred" in controls["Fed taxable gross (ytd)"].note
    assert controls["Non-taxable benefits (ytd)"].extracted_cents == 67000
    assert controls["Taxable benefits (ytd)"].extracted_cents == 0
    for source in ([extra, regular] if reverse else [regular, extra]):
        assert imports.commit_preview(
            conn, imports.preview(conn, source, None), {}
        ).created
    assert not imports.commit_preview(
        conn, imports.preview(conn, extra, None), {}
    ).created
    result = payroll.report(conn, payroll.periods(conn))
    assert result.amounts["Gross pay"] == 350000
    assert result.amounts["Net pay"] == 290000
    assert result.amounts["Employer"] == 33500
    assert len(result.allocations) == 3
    assert not imports.coverage(conn) and not imports.transactions(conn)


@pytest.mark.parametrize(
    "bad",
    [
        ("5,810.00", "5,810.01"),
        ("Basic Life*", "Basic Life "),
        ("LTD*", "LTD "),
        ("LTD*", "ABC*"),
        ("6.75", "6.74"),
        ("670.00", "669.99"),
        ("3.25", "3.26"),
        ("450.00", "450.01"),
    ],
)
def test_starred_benefits_do_not_mask_mismatch(
    tmp_path: Path, conn: sqlite3.Connection, bad: tuple[str, str]
) -> None:
    source = stage(tmp_path, stub(supplemental=True, broken=bad))
    assert not source.reconciled
    with pytest.raises(StatementError, match="reconcile"):
        imports.commit_preview(conn, imports.preview(conn, source, None), {})
    assert not imports.history(conn)


def test_starred_benefit_spacing(tmp_path: Path) -> None:
    for filled in (True, False):
        source = stage(
            tmp_path, stub(filled=filled, supplemental=True, broken=("LTD*", "LTD *"))
        )
        assert source.reconciled
