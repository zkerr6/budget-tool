"""Tests for the Discover Card credit card statement ingestor."""

from datetime import datetime
from pathlib import Path

import pytest

from app.ingestors.discover_card import DiscoverCardIngestor

FIXTURE_DIR = Path(__file__).parent.parent / "fixtures"


@pytest.fixture(scope="module")
def transactions():
    """Parse the sample PDF once and share across all tests."""
    ingestor = DiscoverCardIngestor()
    return ingestor.parse(str(FIXTURE_DIR / "discover_card_sample.pdf"))


class TestSignature:
    """Tests for the signature auto-detection method."""

    def test_signature_matches(self):
        """Signature should match Discover Card page 1 text."""
        text = (FIXTURE_DIR / "discover_card_page1.txt").read_text(
            encoding="utf-8"
        )
        assert DiscoverCardIngestor.signature(text)

    def test_signature_rejects_other(self):
        """Signature should not match other institution text."""
        assert not DiscoverCardIngestor.signature("Chase Bank Statement")
        assert not DiscoverCardIngestor.signature("")


class TestParse:
    """Tests for the parse method against the sample PDF."""

    def test_returns_correct_count(self, transactions):
        """Should extract 30 transactions (4 credits + 26 purchases)."""
        assert len(transactions) == 30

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

    def test_credits_are_negative(self, transactions):
        """Credits should have negative amounts and correct direction."""
        credits = [tx for tx in transactions if tx.direction == "credit"]
        assert len(credits) == 4
        for tx in credits:
            assert tx.amount_cents < 0

    def test_purchases_are_positive(self, transactions):
        """Purchases should have positive amounts and correct direction."""
        debits = [tx for tx in transactions if tx.direction == "debit"]
        assert len(debits) == 26
        for tx in debits:
            assert tx.amount_cents > 0

    def test_specific_credit_example_cafe(self, transactions):
        """Spot-check the Example Cafe credit on 01/26."""
        credit = [
            tx
            for tx in transactions
            if tx.direction == "credit" and "EXAMPLE CAFE" in tx.description
        ]
        assert len(credit) == 1
        assert credit[0].date == "2026-01-26"
        assert credit[0].amount_cents == -2750

    def test_specific_purchase_sample_pizza(self, transactions):
        """Spot-check the Sample Pizza purchase on 01/04."""
        pizza = [
            tx for tx in transactions if "SAMPLE PIZZA" in tx.description
        ]
        assert len(pizza) == 1
        assert pizza[0].date == "2026-01-04"
        assert pizza[0].amount_cents == 3525
        assert pizza[0].direction == "debit"

    def test_february_dates_resolve_correctly(self, transactions):
        """Transactions in February should resolve to 2026."""
        feb_txs = [tx for tx in transactions if tx.date.startswith("2026-02")]
        assert len(feb_txs) == 2
        dates = sorted(tx.date for tx in feb_txs)
        assert dates == ["2026-02-02", "2026-02-03"]

    def test_raw_line_populated(self, transactions):
        """All transactions should have a non-empty raw_line."""
        for tx in transactions:
            assert tx.raw_line.strip()

    def test_post_date_is_none(self, transactions):
        """Discover format does not provide post dates."""
        for tx in transactions:
            assert tx.post_date is None

    def test_large_amount_sample_rental(self, transactions):
        """Spot-check the Sample rental car purchase ($329.75)."""
        rental = [
            tx for tx in transactions if "SAMPLE RENT" in tx.description
        ]
        assert len(rental) == 1
        assert rental[0].amount_cents == 32975
        assert rental[0].direction == "debit"

    def test_directpay_payment(self, transactions):
        """Spot-check the DirectPay full balance payment."""
        dp = [
            tx for tx in transactions if "DIRECTPAY" in tx.description
        ]
        assert len(dp) == 1
        assert dp[0].amount_cents == -123456
        assert dp[0].direction == "credit"
