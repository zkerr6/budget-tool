"""Tests for the Citi AAdvantage Platinum Select credit card statement ingestor."""

from datetime import datetime
from pathlib import Path

import pytest

from app.ingestors.citi_aa_card import CitiAACardIngestor

FIXTURE_DIR = Path(__file__).parent.parent / "fixtures"


@pytest.fixture(scope="module")
def transactions():
    """Parse the sample PDF once and share across all tests."""
    ingestor = CitiAACardIngestor()
    return ingestor.parse(str(FIXTURE_DIR / "citi_aa_card_sample.pdf"))


class TestSignature:
    """Tests for the signature auto-detection method."""

    def test_signature_matches(self):
        """Signature should match Citi AA page 1 text."""
        text = (FIXTURE_DIR / "citi_aa_card_page1.txt").read_text(
            encoding="utf-8"
        )
        assert CitiAACardIngestor.signature(text)

    def test_signature_rejects_custom_cash(self):
        """Signature should not match the Citi Custom Cash card."""
        text = (FIXTURE_DIR / "citi_custom_cash_card_page1.txt").read_text(
            encoding="utf-8"
        )
        assert not CitiAACardIngestor.signature(text)

    def test_signature_rejects_other(self):
        """Signature should not match other institution text."""
        assert not CitiAACardIngestor.signature("Chase Bank Statement")
        assert not CitiAACardIngestor.signature("")
        assert not CitiAACardIngestor.signature("Discover Card ending in 1234")


class TestParse:
    """Tests for the parse method against the sample PDF."""

    def test_returns_correct_count(self, transactions):
        """Should extract 4 transactions (all Standard Purchases)."""
        assert len(transactions) == 4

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

    def test_all_purchases_are_debits(self, transactions):
        """All Standard Purchases should be debits with positive amounts."""
        for tx in transactions:
            assert tx.direction == "debit"
            assert tx.amount_cents > 0

    def test_total_matches_account_summary(self, transactions):
        """Sum of all transactions should match Account Summary ($2,817.65)."""
        total = sum(tx.amount_cents for tx in transactions)
        assert total == 281765

    def test_post_dates_populated(self, transactions):
        """All transactions should have post dates."""
        for tx in transactions:
            assert tx.post_date is not None
            datetime.strptime(tx.post_date, "%Y-%m-%d")

    def test_raw_line_populated(self, transactions):
        """All transactions should have a non-empty raw_line."""
        for tx in transactions:
            assert tx.raw_line.strip()

    def test_specific_american_airlines_flight(self, transactions):
        """Spot-check the first American Airlines flight ($1,851.54)."""
        aa_flights = [
            tx
            for tx in transactions
            if "AMERICAN" in tx.description
            and tx.amount_cents == 185154
        ]
        assert len(aa_flights) == 1
        assert aa_flights[0].date == "2026-01-27"
        assert aa_flights[0].post_date == "2026-01-27"

    def test_specific_hampton_inn(self, transactions):
        """Spot-check the Hampton Inn hotel ($163.01)."""
        hotel = [
            tx for tx in transactions if "HAMPTON" in tx.description
        ]
        assert len(hotel) == 1
        assert hotel[0].date == "2026-02-10"
        assert hotel[0].amount_cents == 16301
        assert hotel[0].direction == "debit"

    def test_multiline_airline_not_duplicated(self, transactions):
        """Multi-line airline entries should produce one transaction each."""
        aa_txs = [
            tx
            for tx in transactions
            if "AMERICAN" in tx.description
        ]
        # Three AA transactions in the sample
        assert len(aa_txs) == 3

    def test_january_dates_resolve_to_2026(self, transactions):
        """January transactions should resolve to 2026."""
        jan_txs = [
            tx for tx in transactions if tx.date.startswith("2026-01")
        ]
        assert len(jan_txs) == 1
        assert jan_txs[0].date == "2026-01-27"
