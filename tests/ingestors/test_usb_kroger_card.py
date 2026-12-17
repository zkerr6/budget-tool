"""Tests for the U.S. Bank Kroger Card ingestor."""

from datetime import datetime
from pathlib import Path

from app.ingestors.usb_kroger_card import USBKrogerCardIngestor


class TestUSBKrogerCardIngestor:
    """Tests for USBKrogerCardIngestor."""

    def test_signature_matches(self, parser_samples: Path):
        """Signature should match sample PDF page 1 text."""
        sample_text = (parser_samples / "usb_kroger_card_page1.txt").read_text()
        assert USBKrogerCardIngestor.signature(sample_text)

    def test_signature_rejects_other(self):
        """Signature should not match other institution text."""
        assert not USBKrogerCardIngestor.signature("Some Random Bank Statement")

    def test_signature_rejects_discover(self):
        """Signature should not match a Discover statement."""
        assert not USBKrogerCardIngestor.signature("DISCOVER CARD ENDING IN 1234")

    def test_parse_returns_transactions(self, parser_samples: Path):
        """Parse should extract expected number of transactions."""
        ingestor = USBKrogerCardIngestor()
        txs = ingestor.parse(str(parser_samples / "USB_Kroger_Card_Sample.pdf"))
        assert len(txs) == 11  # 1 payment + 10 purchases

    def test_amounts_are_cents(self, parser_samples: Path):
        """All amounts should be integers (cents)."""
        ingestor = USBKrogerCardIngestor()
        txs = ingestor.parse(str(parser_samples / "USB_Kroger_Card_Sample.pdf"))
        for tx in txs:
            assert isinstance(tx.amount_cents, int)

    def test_dates_are_iso(self, parser_samples: Path):
        """All dates should be YYYY-MM-DD format."""
        ingestor = USBKrogerCardIngestor()
        txs = ingestor.parse(str(parser_samples / "USB_Kroger_Card_Sample.pdf"))
        for tx in txs:
            datetime.strptime(tx.date, "%Y-%m-%d")

    def test_post_dates_are_iso(self, parser_samples: Path):
        """All post dates should be YYYY-MM-DD format."""
        ingestor = USBKrogerCardIngestor()
        txs = ingestor.parse(str(parser_samples / "USB_Kroger_Card_Sample.pdf"))
        for tx in txs:
            assert tx.post_date is not None
            datetime.strptime(tx.post_date, "%Y-%m-%d")

    def test_no_empty_descriptions(self, parser_samples: Path):
        """No transaction should have an empty description."""
        ingestor = USBKrogerCardIngestor()
        txs = ingestor.parse(str(parser_samples / "USB_Kroger_Card_Sample.pdf"))
        for tx in txs:
            assert tx.description.strip()

    def test_credit_direction(self, parser_samples: Path):
        """Payment transaction should be a credit with negative amount."""
        ingestor = USBKrogerCardIngestor()
        txs = ingestor.parse(str(parser_samples / "USB_Kroger_Card_Sample.pdf"))
        credits = [tx for tx in txs if tx.direction == "credit"]
        assert len(credits) == 1
        assert credits[0].amount_cents == -43210
        assert "PAYMENT" in credits[0].description

    def test_debit_direction(self, parser_samples: Path):
        """Purchase transactions should be debits with positive amounts."""
        ingestor = USBKrogerCardIngestor()
        txs = ingestor.parse(str(parser_samples / "USB_Kroger_Card_Sample.pdf"))
        debits = [tx for tx in txs if tx.direction == "debit"]
        assert len(debits) == 10
        for tx in debits:
            assert tx.amount_cents > 0

    def test_purchases_total(self, parser_samples: Path):
        """Total of all purchase amounts should match statement total."""
        ingestor = USBKrogerCardIngestor()
        txs = ingestor.parse(str(parser_samples / "USB_Kroger_Card_Sample.pdf"))
        debits = [tx for tx in txs if tx.direction == "debit"]
        total = sum(tx.amount_cents for tx in debits)
        assert total == 59000  # $590.00

    def test_spot_check_first_purchase(self, parser_samples: Path):
        """Spot-check first purchase transaction details."""
        ingestor = USBKrogerCardIngestor()
        txs = ingestor.parse(str(parser_samples / "USB_Kroger_Card_Sample.pdf"))
        debits = [tx for tx in txs if tx.direction == "debit"]
        first = debits[0]
        assert first.date == "2026-01-28"
        assert first.post_date == "2026-01-30"
        assert "MARKET #0001" in first.description
        assert first.amount_cents == 6875

    def test_spot_check_example_grocer(self, parser_samples: Path):
        """Spot-check the Example Grocer transaction."""
        ingestor = USBKrogerCardIngestor()
        txs = ingestor.parse(str(parser_samples / "USB_Kroger_Card_Sample.pdf"))
        tj = [tx for tx in txs if "EXAMPLE GROCER" in tx.description]
        assert len(tj) == 1
        assert tj[0].amount_cents == 5250
        assert tj[0].date == "2026-02-15"

    def test_institution_metadata(self):
        """Verify institution and account type metadata."""
        assert USBKrogerCardIngestor.institution() == "U.S. Bank"
        assert USBKrogerCardIngestor.account_type() == "credit_card"
