"""Discover Card credit card statement ingestor.

Parses PDF statements from Discover It Card.
Statement format: text-based, transactions on page 3+, two sections
(Payments and Credits, Purchases). Dates are MM/DD only; year inferred
from the OPEN TO CLOSE DATE header.

Reference: docs/features/discover_card_ingestor.md
"""

import logging
import re
from datetime import date
from decimal import Decimal
from typing import List, Tuple

import pdfplumber

from app.ingestors.base import AbstractIngestor, RawTransaction

logger = logging.getLogger(__name__)

# Matches a transaction line: date, description, amount
# Amount is NOT anchored to end-of-line because pdfplumber merges
# right-column text (cashback rewards info) onto transaction lines.
_TX_PATTERN = re.compile(
    r"^(\d{2}/\d{2})\s+"  # transaction date MM/DD
    r"(.+?)\s+"  # description (lazy — stops at amount)
    r"(-?\$[\d,]+\.\d{2})"  # amount like $30.56 or -$12.62
)

# Matches the statement period header on each page
_PERIOD_PATTERN = re.compile(
    r"OPEN TO CLOSE DATE:\s*(\d{2}/\d{2}/\d{4})\s*-\s*(\d{2}/\d{2}/\d{4})"
)


class DiscoverCardIngestor(AbstractIngestor):
    """Parser for Discover It Card monthly PDF statements."""

    @staticmethod
    def institution() -> str:
        return "Discover"

    @staticmethod
    def account_type() -> str:
        return "credit_card"

    @staticmethod
    def display_name() -> str:
        return "Discover It Card Statement"

    @staticmethod
    def signature(text: str) -> bool:
        """Match Discover card statements by unique header text."""
        upper = text.upper()
        return "DISCOVER" in upper and "CARD ENDING IN" in upper

    def parse(self, pdf_path: str) -> List[RawTransaction]:
        """Extract all transactions from a Discover Card PDF statement."""
        transactions: List[RawTransaction] = []

        with pdfplumber.open(pdf_path) as pdf:
            open_date, close_date = self._extract_statement_period(pdf)
            logger.info(
                "Statement period: %s to %s", open_date, close_date
            )

            for page_num, page in enumerate(pdf.pages):
                text = page.extract_text()
                if not text:
                    continue
                page_txs = self._parse_transactions_from_text(
                    text, open_date, close_date
                )
                if page_txs:
                    logger.debug(
                        "Page %d: found %d transactions",
                        page_num,
                        len(page_txs),
                    )
                transactions.extend(page_txs)

        logger.info(
            "Parsed %d transactions from %s", len(transactions), pdf_path
        )
        return transactions

    @staticmethod
    def _extract_statement_period(
        pdf: pdfplumber.PDF,
    ) -> Tuple[date, date]:
        """Extract open/close dates from the OPEN TO CLOSE DATE header."""
        for page in pdf.pages:
            text = page.extract_text()
            if not text:
                continue
            match = _PERIOD_PATTERN.search(text)
            if match:
                open_date = _parse_date_mdy(match.group(1))
                close_date = _parse_date_mdy(match.group(2))
                return open_date, close_date

        raise ValueError(
            "Could not find OPEN TO CLOSE DATE header in PDF"
        )

    @staticmethod
    def _resolve_year(
        month: int, day: int, open_date: date, close_date: date
    ) -> int:
        """Determine the year for a MM/DD date within the statement period."""
        # Try close_date year first
        try:
            candidate = date(close_date.year, month, day)
        except ValueError:
            # Handle edge cases like Feb 29 in non-leap years
            return close_date.year

        if open_date <= candidate <= close_date:
            return close_date.year

        # If month is after close month, it belongs to the previous year
        # (e.g., Dec transaction on a Jan close date)
        prev_candidate = date(close_date.year - 1, month, day)
        if open_date <= prev_candidate <= close_date:
            return close_date.year - 1

        # Fallback: use close_date year
        return close_date.year

    def _parse_transactions_from_text(
        self,
        text: str,
        open_date: date,
        close_date: date,
    ) -> List[RawTransaction]:
        """Parse transaction lines from a page's extracted text."""
        transactions: List[RawTransaction] = []

        for line in text.split("\n"):
            match = _TX_PATTERN.match(line)
            if not match:
                continue

            date_str = match.group(1)
            description = match.group(2).strip()
            amount_str = match.group(3)

            # Skip non-transaction lines that happen to start with a date
            # pattern (e.g., totals rows)
            if not description:
                continue

            month, day = (int(x) for x in date_str.split("/"))
            year = self._resolve_year(month, day, open_date, close_date)
            iso_date = date(year, month, day).isoformat()

            amount_cents = _parse_amount(amount_str)
            direction = "credit" if amount_cents < 0 else "debit"

            transactions.append(
                RawTransaction(
                    date=iso_date,
                    post_date=None,
                    description=description,
                    amount_cents=amount_cents,
                    direction=direction,
                    raw_line=line.strip(),
                )
            )

        return transactions


def _parse_date_mdy(raw: str) -> date:
    """Parse MM/DD/YYYY to a date object."""
    parts = raw.split("/")
    return date(int(parts[2]), int(parts[0]), int(parts[1]))


def _parse_amount(raw: str) -> int:
    """Convert '$1,234.56' or '-$1,234.56' to integer cents."""
    clean = raw.replace("$", "").replace(",", "").strip()
    is_negative = clean.startswith("-")
    clean = clean.lstrip("-")
    cents = int(Decimal(clean) * 100)
    return -cents if is_negative else cents
