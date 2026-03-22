"""Citi AAdvantage Platinum Select credit card statement ingestor.

Parses PDF statements from Citi AAdvantage Platinum Select Card.
Statement format: text-based, transactions on pages with "Standard Purchases"
section. Dates are MM/DD only; year inferred from the close date on page 1.
Multi-line entries (airline itineraries, hotel bookings) are handled by
skipping continuation lines that don't match the transaction pattern.

Reference: docs/features/citibank-ingestors.md
"""

import logging
import re
from datetime import date
from decimal import Decimal
from typing import List

import pdfplumber

from app.ingestors.base import AbstractIngestor, RawTransaction

logger = logging.getLogger(__name__)

# Two-date transaction: MM/DD  MM/DD  DESCRIPTION  $AMOUNT
_TX_PATTERN = re.compile(
    r"^(\d{2}/\d{2})\s+"  # transaction date
    r"(\d{2}/\d{2})\s+"  # post date
    r"(.+?)\s+"  # description (lazy — stops at amount)
    r"(-?\$[\d,]+\.\d{2})"  # amount like $1,851.54
)

# Close date from "New balance as of MM/DD/YY:"
_CLOSE_DATE_PATTERN = re.compile(
    r"New balance as of (\d{2}/\d{2}/\d{2}):"
)


class CitiAACardIngestor(AbstractIngestor):
    """Parser for Citi AAdvantage Platinum Select monthly PDF statements."""

    @staticmethod
    def institution() -> str:
        """Return institution name."""
        return "Citibank"

    @staticmethod
    def account_type() -> str:
        """Return account type."""
        return "credit_card"

    @staticmethod
    def display_name() -> str:
        """Human-readable name for this ingestor."""
        return "Citi AAdvantage Platinum Select Card Statement"

    @staticmethod
    def signature(text: str) -> bool:
        """Match Citi AAdvantage Platinum Select statements.

        Checks for AADVANTAGE and PLATINUM SELECT in page 1 text.
        """
        upper = text.upper()
        return "AADVANTAGE" in upper and "PLATINUM SELECT" in upper

    def parse(self, pdf_path: str) -> List[RawTransaction]:
        """Extract all transactions from a Citi AA Card PDF statement."""
        transactions: List[RawTransaction] = []

        with pdfplumber.open(pdf_path) as pdf:
            close_date = self._extract_close_date(pdf)
            logger.info("Statement close date: %s", close_date)

            for page_num, page in enumerate(pdf.pages):
                text = page.extract_text()
                if not text:
                    continue
                page_txs = self._parse_transactions_from_text(
                    text, close_date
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
    def _extract_close_date(pdf: pdfplumber.PDF) -> date:
        """Extract close date from 'New balance as of MM/DD/YY' on page 1."""
        for page in pdf.pages[:2]:
            text = page.extract_text()
            if not text:
                continue
            match = _CLOSE_DATE_PATTERN.search(text)
            if match:
                return _parse_date_mdy_short(match.group(1))

        raise ValueError(
            "Could not find 'New balance as of' date in PDF"
        )

    @staticmethod
    def _resolve_year(month: int, day: int, close_date: date) -> int:
        """Determine the year for a MM/DD date relative to the close date.

        If the candidate date with the close date's year falls after the
        close date, the transaction belongs to the previous year (handles
        Dec transactions on a January statement).
        """
        try:
            candidate = date(close_date.year, month, day)
        except ValueError:
            return close_date.year

        if candidate > close_date:
            return close_date.year - 1
        return close_date.year

    def _parse_transactions_from_text(
        self,
        text: str,
        close_date: date,
    ) -> List[RawTransaction]:
        """Parse transaction lines from a page's extracted text.

        Only parses lines within the Standard Purchases section.
        Stops at Fees Charged or Interest Charged sections.
        """
        transactions: List[RawTransaction] = []
        in_purchases = False

        for line in text.split("\n"):
            stripped = line.strip()

            # Section detection (only on non-date lines)
            if not re.match(r"\d{2}/\d{2}", stripped):
                if "Standard Purchases" in stripped:
                    in_purchases = True
                    continue
                if in_purchases and (
                    "Fees Charged" in stripped
                    or "Interest Charged" in stripped
                ):
                    in_purchases = False
                    continue
                continue

            if not in_purchases:
                continue

            match = _TX_PATTERN.match(stripped)
            if not match:
                continue

            tx_date_str = match.group(1)
            post_date_str = match.group(2)
            description = match.group(3).strip()
            amount_str = match.group(4)

            if not description:
                continue

            month, day = (int(x) for x in tx_date_str.split("/"))
            year = self._resolve_year(month, day, close_date)
            iso_date = date(year, month, day).isoformat()

            post_month, post_day = (
                int(x) for x in post_date_str.split("/")
            )
            post_year = self._resolve_year(
                post_month, post_day, close_date
            )
            iso_post_date = date(
                post_year, post_month, post_day
            ).isoformat()

            amount_cents = _parse_amount(amount_str)
            direction = "credit" if amount_cents < 0 else "debit"

            transactions.append(
                RawTransaction(
                    date=iso_date,
                    post_date=iso_post_date,
                    description=description,
                    amount_cents=amount_cents,
                    direction=direction,
                    raw_line=stripped,
                )
            )

        return transactions


def _parse_date_mdy_short(raw: str) -> date:
    """Parse MM/DD/YY to a date object (2-digit year)."""
    parts = raw.split("/")
    year = int(parts[2])
    if year < 100:
        year += 2000
    return date(year, int(parts[0]), int(parts[1]))


def _parse_amount(raw: str) -> int:
    """Convert '$1,234.56' or '-$1,234.56' to integer cents."""
    clean = raw.replace("$", "").replace(",", "").strip()
    is_negative = clean.startswith("-")
    clean = clean.lstrip("-")
    cents = int(Decimal(clean) * 100)
    return -cents if is_negative else cents
