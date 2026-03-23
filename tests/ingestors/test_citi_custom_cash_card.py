"""Tests for the Citi Custom Cash credit card statement ingestor."""

from datetime import datetime
from pathlib import Path

import pytest

from app.ingestors.citi_custom_cash_card import CitiCustomCashCardIngestor

FIXTURE_DIR = Path(__file__).parent.parent / "fixtures"


@pytest.fixture(scope="module")
def transactions():
    """Parse the sample PDF once and share across all tests."""
    ingestor = CitiCustomCashCardIngestor()
    return ingestor.parse(
        str(FIXTURE_DIR / "citi_custom_cash_card_sample.pdf")
    )


class TestSignature:
    """Tests for the signature auto-detection method."""

    def test_signature_matches(self):
        """Signature should match Citi Custom Cash page 1 text."""
        text = (
            FIXTURE_DIR / "citi_custom_cash_card_page1.txt"
        ).read_text(encoding="utf-8")
        assert CitiCustomCashCardIngestor.signature(text)

    def test_signature_rejects_aa_card(self):
        """Signature should not match the Citi AA card."""
        text = (FIXTURE_DIR / "citi_aa_card_page1.txt").read_text(
            encoding="utf-8"
        )
        assert not CitiCustomCashCardIngestor.signature(text)

    def test_signature_rejects_other(self):
        """Signature should not match other institution text."""
        assert not CitiCustomCashCardIngestor.signature(
            "Chase Bank Statement"
        )
        assert not CitiCustomCashCardIngestor.signature("")


class TestParse:
    """Tests for the parse method against the sample PDF."""

    def test_returns_correct_count(self, transactions):
        """Should extract 18 transactions (1 payment + 16 purchases + 1 fee)."""
        assert len(transactions) == 18

    def test_amounts_are_cents(self, transactions):
        """All amounts should be integers (cents)."""
        for tx in transactions:
            assert isinstance(tx.amount_cents, int)

    def test_dates_are_iso(self, transactions):
        """All dates should be valid YYYY-MM-DD format."""
        for tx in transactions:
            datetime.strptime(tx.date, "%Y-%m-%d")

    def test_no_empty_descriptions(self, transactions):
        """No transaction should have an empty description."""
        for tx in transactions:
            assert tx.description.strip()

    def test_payment_is_credit(self, transactions):
        """AUTOPAY payment should be a credit with negative amount."""
        payments = [
            tx for tx in transactions if tx.direction == "credit"
        ]
        assert len(payments) == 1
        assert payments[0].amount_cents < 0
        assert "AUTOPAY" in payments[0].description

    def test_payment_amount(self, transactions):
        """AUTOPAY payment should be -$219.17 (-21917 cents)."""
        payment = [
            tx for tx in transactions if "AUTOPAY" in tx.description
        ]
        assert len(payment) == 1
        assert payment[0].amount_cents == -21917

    def test_purchases_are_debits(self, transactions):
        """Standard purchases should be debits with positive amounts."""
        purchases = [
            tx
            for tx in transactions
            if tx.direction == "debit"
            and "FOREIGN TRANSACTION FEE" not in tx.description
        ]
        assert len(purchases) == 16
        for tx in purchases:
            assert tx.amount_cents > 0

    def test_purchase_total(self, transactions):
        """Sum of purchases should match Account Summary ($1,050.46)."""
        purchases = [
            tx
            for tx in transactions
            if tx.direction == "debit"
            and "FOREIGN TRANSACTION FEE" not in tx.description
        ]
        total = sum(tx.amount_cents for tx in purchases)
        assert total == 105046

    def test_fee_parsed(self, transactions):
        """FOREIGN TRANSACTION FEE should be parsed as a debit."""
        fees = [
            tx
            for tx in transactions
            if "FOREIGN TRANSACTION FEE" in tx.description
        ]
        assert len(fees) == 1
        assert fees[0].amount_cents == 277
        assert fees[0].direction == "debit"

    def test_foreign_tx_uses_usd_amount(self, transactions):
        """Foreign transactions should use USD amount, not foreign currency."""
        petro = [
            tx
            for tx in transactions
            if "PETRO-CANADA" in tx.description
        ]
        assert len(petro) == 3
        # USD amounts from "Subject to Foreign Fee" lines
        amounts = sorted(tx.amount_cents for tx in petro)
        assert amounts == [341, 3865, 5067]

    def test_foreign_tx_has_post_dates(self, transactions):
        """Foreign transactions should have post dates."""
        petro = [
            tx
            for tx in transactions
            if "PETRO-CANADA" in tx.description
        ]
        for tx in petro:
            assert tx.post_date is not None

    def test_raw_line_populated(self, transactions):
        """All transactions should have a non-empty raw_line."""
        for tx in transactions:
            assert tx.raw_line.strip()

    def test_specific_chick_fil_a(self, transactions):
        """Spot-check the first Chick-fil-A purchase ($10.80)."""
        cfa = [
            tx
            for tx in transactions
            if "CHICK-FIL-A" in tx.description
            and tx.amount_cents == 1080
        ]
        assert len(cfa) == 1
        assert cfa[0].date == "2026-02-13"
        assert cfa[0].post_date == "2026-02-14"

    def test_specific_sun_auto(self, transactions):
        """Spot-check the Sun Auto Service purchase ($620.01)."""
        sun = [
            tx
            for tx in transactions
            if "SUN AUTO" in tx.description
        ]
        assert len(sun) == 1
        assert sun[0].amount_cents == 62001
        assert sun[0].direction == "debit"
