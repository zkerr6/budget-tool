"""Regression checks for positioned, synthetic card statements."""

from pathlib import Path

import pytest

from app.core.imports import StagedFile, stage_pdf
from app.ingestors.base import StatementError
from tests.card_pdf import (
    discover_columns,
    discover_summary_pair,
    discover_transactions,
    kroger_columns,
    pdf_bytes,
    service_charge,
)


def stage(path: Path, pages: list[list[str]]) -> StagedFile:
    path.write_bytes(pdf_bytes(*pages))
    return stage_pdf(path)


def test_discover_transactions_summary(tmp_path: Path) -> None:
    statements = []
    path = tmp_path / "transactions.pdf"
    for masked in (True, False):
        pages = discover_transactions(masked=masked)
        path.write_bytes(pdf_bytes(*pages, first_page_columns=(272, 288)))
        result = stage_pdf(path)
        assert result.reconciled
        statements.append(result.statement)
    assert statements[0] == statements[1]
    assert [(r.section, r.amount_cents) for r in result.statement.rows] == [
        ("credits", -300),
        ("purchases", 1250),
        ("purchases", 1250),
    ]
    assert {t.name: t.expected_cents for t in result.statement.totals} == {
        "purchases": 2500,
        "credits": -300,
        "closing balance": 3200,
        "advances": 0,
        "fees": 0,
        "interest": 0,
    }


def test_transactions_total_must_match_purchases(tmp_path: Path) -> None:
    pages = discover_transactions(masked=False)
    path = tmp_path / "transactions.pdf"
    pages[0][7] = "Transactions\t+$22.00"
    result = stage(path, pages)
    assert not result.reconciled
    assert [
        t.name for t in result.statement.totals if t.expected_cents != t.extracted_cents
    ] == ["purchases"]
    pages[0][7] = "Transactions\t+$22.001"
    with pytest.raises(StatementError, match="Page 1, line 8.*transactions"):
        stage(path, pages)
    pages[0][7] = "Transactions\t+$25.00"
    pages[0].insert(8, "Purchases\t+$25.00")
    with pytest.raises(StatementError, match="Repeated"):
        stage(path, pages)


def test_transactions_label_is_specific_to_discover(tmp_path: Path) -> None:
    pages = kroger_columns()
    pages[0][6] = "\t\tTransactions + $14.00"
    with pytest.raises(StatementError):
        stage(tmp_path / "unsupported.pdf", pages)


def test_discover_masked_and_populated_layouts(tmp_path: Path) -> None:
    masked = stage(tmp_path / "masked.pdf", discover_summary_pair(masked=True))
    populated = stage(tmp_path / "populated.pdf", discover_summary_pair(masked=False))
    assert masked.reconciled and populated.reconciled
    assert masked.statement == populated.statement
    assert [r.amount_cents for r in populated.statement.rows] == [-300, 1250, 1250]
    assert {t.name: t.expected_cents for t in populated.statement.totals} == {
        "closing balance": 3200,
        "credits": -300,
        "purchases": 2500,
        "fees": 0,
        "interest": 0,
        "transfers": 0,
        "advances": 0,
    }


@pytest.mark.parametrize("offset", [-4, 4])
def test_summary_values_on_offset_baselines(tmp_path: Path, offset: int) -> None:
    pages = discover_summary_pair(masked=False)
    path = tmp_path / "offset.pdf"
    offsets = {
        (i, 1): offset
        for i, row in enumerate(pages[0])
        if row.startswith(("Cash Advances", "New Balance"))
    }
    path.write_bytes(pdf_bytes(*pages, first_page_offsets=offsets))
    result = stage_pdf(path)
    assert result.reconciled
    assert result.statement == stage(tmp_path / "baseline.pdf", pages).statement


def test_unknown_summary_diagnostic_is_safe(tmp_path: Path) -> None:
    pages = discover_summary_pair(masked=False)
    index = next(i for i, row in enumerate(pages[0]) if "Cash Advances" in row)
    pages[0][index] = "PRIVATE NAME 1234\t+$88.33\tLate fee $30.00"
    with pytest.raises(StatementError) as error:
        stage(tmp_path / "private-name.pdf", pages)
    message = str(error.value).lower()
    assert "after balance transfers" in message and "unknown label" in message
    assert "discover" in message and "(v6)" in message
    assert all(s not in message for s in ("private", "name", "1234", "88.33", "$"))


def test_discover_spaced_currency_and_signs(tmp_path: Path) -> None:
    pages = discover_summary_pair(masked=False)
    pages[1][2] = "02/05 TEST CREDIT\t- $ 3.00"
    pages[1][4] = "02/29 EXAMPLE $5.00 SHOP\t+ $ 12.50\tRewards $8.00"
    result = stage(tmp_path / "spaced.pdf", pages)
    assert result.reconciled
    assert [(r.description, r.amount_cents) for r in result.statement.rows] == [
        ("TEST CREDIT", -300),
        ("EXAMPLE $5.00 SHOP", 1250),
        ("EXAMPLE $5.00 SHOP", 1250),
    ]
    pages[1][4] = "02/29 SAMPLE\t- $ 12.50"
    with pytest.raises(StatementError, match="conflicting section"):
        stage(tmp_path / "conflict.pdf", pages)


def test_kroger_masked_and_populated_layouts(tmp_path: Path) -> None:
    masked = kroger_columns()
    populated = kroger_columns()
    for index, row in enumerate(masked[0]):
        if "\t\t" in row:
            masked[0][index] = "\t\t" + row.split("\t\t")[1]
    populated[0].insert(1, "SAMPLE CUSTOMER 1234")
    populated[0][4] = "Minimum Payment $4.00\t\tPreviousBalance + $ 12.00"
    populated[0][5] = "Payment Address\t\tPayments - $ 4.00 CR"
    for pages in (masked, populated):
        pages[1][2] = "01/02 01/01 A12 SAMPLE PAYMENT\t$ 4.00 CR"
    original = stage(tmp_path / "original.pdf", populated)
    reference = stage(tmp_path / "masked.pdf", masked)
    assert original.reconciled and reference.reconciled
    assert original.statement == reference.statement


@pytest.mark.parametrize(
    "broken",
    [
        "Cash Advances\t+$0.001\tLate fee $30.00",
        "Cash Advances\t+$0 0.00\tLate fee $30.00",
        "Cash Advances\t\tLate fee $30.00",
        "Unknown Charge\t+$8.00\tLate fee $30.00",
        "Cash Advances\t+$10.00\tLate fee $30.00",
    ],
)
def test_payment_panel_cannot_supply_summary_value(tmp_path: Path, broken: str) -> None:
    pages = discover_summary_pair(masked=False)
    index = next(i for i, row in enumerate(pages[0]) if "Cash Advances" in row)
    pages[0][index] = broken
    with pytest.raises(StatementError):
        stage(tmp_path / "broken.pdf", pages)


@pytest.mark.parametrize("layout", [discover_columns, kroger_columns])
def test_adjacent_columns(tmp_path: Path, layout) -> None:
    source = stage(tmp_path / "columns.pdf", layout())
    assert source.reconciled
    rows = source.statement.rows
    if layout == discover_columns:
        assert [(r.date, r.amount_cents) for r in rows] == [
            ("2024-02-05", -300),
            ("2024-02-29", 1250),
            ("2024-02-29", 1250),
        ]
        assert rows[-1].description == "EXAMPLE $5.00 SHOP"
        assert "Rewards" in rows[-1].raw_line
    else:
        assert [(r.date, r.post_date, r.amount_cents) for r in rows] == [
            ("2024-01-01", "2024-01-02", -400),
            ("2023-12-31", "2024-01-02", 1500),
        ]
    totals = {t.name: t.expected_cents for t in source.statement.totals}
    assert totals == (
        {
            "closing balance": 3200,
            "credits": -300,
            "purchases": 2500,
            "fees": 0,
            "interest": 0,
        }
        if layout == discover_columns
        else {"closing balance": 2300, "credits": -400, "purchases": 1500}
    )


@pytest.mark.parametrize(
    "heading",
    ["AccountSummary\t\tPaymentInformation", "Account Summary\t\tPayment Information"],
)
def test_discover_separate_payment_panel(tmp_path: Path, heading: str) -> None:
    pages = discover_columns()
    # The payment panel starts beside the account summary but its balance
    # label does not share a line with Previous Balance.
    pages[0][2:6] = [
        heading,
        "PreviousBalance\t$10.00",
        "PaymentsandCredits\t-$3.00",
        "Purchases\t+$25.00",
        "BalanceTransfers\t+$0.00",
        "CashAdvances\t+$0.00\tLate payment warning $30.00",
    ]
    path = tmp_path / "separate.pdf"
    source = stage(path, pages)
    assert source.reconciled and len(source.statement.rows) == 3
    controls = {t.name: t.expected_cents for t in source.statement.totals}
    assert controls["advances"] == 0 and controls["closing balance"] == 3200

    pages[0][7] = "CashAdvances\t+$0.001\tLate payment warning $30.00"
    with pytest.raises(StatementError, match="Page 1, line 8.*unreadable") as error:
        stage(path, pages)
    assert "cash advances" in str(error.value) and "$" not in str(error.value)

    pages[0][7] = "CashAdvances\t+$5.00\tLate payment warning $30.00"
    with pytest.raises(StatementError, match="Advances"):
        stage(path, pages)


def test_undated_fee_blocks_staging(tmp_path: Path) -> None:
    with pytest.raises(StatementError, match="date"):
        stage(tmp_path / "fee.pdf", service_charge(False))


def test_dated_fee_once(tmp_path: Path) -> None:
    source = stage(tmp_path / "fee.pdf", service_charge(True))
    assert source.reconciled and len(source.statement.rows) == 4
    fee = source.statement.rows[-1]
    assert (fee.section, fee.date, fee.amount_cents) == ("fees", "2024-02-28", 400)
    assert [
        (t.expected_cents, t.extracted_cents)
        for t in source.statement.totals
        if t.name == "fees"
    ] == [(400, 400)]


def test_unknown_activity_after_total(tmp_path: Path) -> None:
    pages = service_charge(False)
    pages[0].pop()
    pages[-1][-2] = "Miscellaneous Activity"
    with pytest.raises(StatementError):
        stage(tmp_path / "unknown.pdf", pages)


@pytest.mark.parametrize(
    ("printed", "expected"),
    [
        ("12/31", "2023-12-31"),
        ("12/30", "2023-12-30"),
        ("12/01", "2023-12-01"),
    ],
)
def test_prior_purchase_preserves_coverage(
    tmp_path: Path, printed: str, expected: str
) -> None:
    pages = discover_columns()
    pages[0][1] = "OPEN TO CLOSE DATE: 01/01/2024 - 01/31/2024"
    pages[1][2] = "01/02 CREDIT\t-$3.00"
    pages[1][4] = f"{printed} EARLIER PURCHASE\t$12.50"
    pages[-1][2] = "01/15 STORE\t$12.50"
    source = stage(tmp_path / "prior.pdf", pages)
    assert source.reconciled and source.statement.start == "2024-01-01"
    assert source.statement.end == "2024-01-31"
    assert source.statement.rows[1].date == expected
    assert source.statement.rows[1].post_date is None


def test_discover_two_day_delay_in_transactions_layout(tmp_path: Path) -> None:
    pages = discover_transactions(masked=False)
    # Page 3 begins with rewards information and a separate credits section.
    pages[2][6] = "01/30 EARLIER PURCHASE\t$12.50\tRewards $8.00"
    pages[2][1:1] = ["\t\tRewards details"] * 13
    result = stage(tmp_path / "earlier.pdf", pages)
    assert result.reconciled
    row = result.statement.rows[1]
    assert (row.locator, row.date, row.amount_cents) == (
        "Page 3, line 20",
        "2024-01-30",
        1250,
    )
    assert row.post_date is None
    assert result.statement.start == "2024-02-01"
    assert result.statement.end == "2024-02-29"


@pytest.mark.parametrize(
    ("index", "printed"),
    [
        (6, "12/31"),  # More than 31 days before Feb 1.
        (6, "03/01"),  # After closing.
        (6, "02/30"),  # Invalid calendar day.
        (3, "01/30"),  # Earlier credit, not a purchase.
    ],
)
def test_discover_date_guardrails(tmp_path: Path, index: int, printed: str) -> None:
    pages = discover_transactions(masked=False)
    pages[2][index] = printed + pages[2][index][5:]
    with pytest.raises(StatementError, match="Page 3, line") as error:
        stage(tmp_path / "invalid.pdf", pages)
    assert printed not in str(error.value) and "$" not in str(error.value)


@pytest.mark.parametrize(
    "field",
    [
        "Service Charges +$1.001",
        "Miscellaneous Charges +$1.00",
        "Purchases +$25.00",
        "PaymentsandCredits +$3.00",
    ],
)
def test_bad_summary_with_adjacent_columns(tmp_path: Path, field: str) -> None:
    pages = discover_columns()
    pages[0].insert(-1, field + "\t\tRewards $4.00")
    with pytest.raises(StatementError):
        stage(tmp_path / "bad.pdf", pages)


def test_conflicting_detail_total(tmp_path: Path) -> None:
    pages = kroger_columns()
    pages[-1][-1] = "TOTAL THIS PERIOD\t$14.00"
    with pytest.raises(StatementError, match="section total"):
        stage(tmp_path / "bad.pdf", pages)


def test_missing_fee_detail_fails_reconciliation(tmp_path: Path) -> None:
    pages = service_charge(True)
    pages[-1].pop()
    source = stage(tmp_path / "missing.pdf", pages)
    assert not source.reconciled
    assert any(
        t.name == "fees" and t.expected_cents == 400 and t.extracted_cents == 0
        for t in source.statement.totals
    )
