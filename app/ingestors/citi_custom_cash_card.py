"""Citi Custom Cash credit card statement ingestor.

Parses PDF statements from Citi Custom Cash Card.
Statement format: text-based, transactions on pages with section headers
(Payments/Credits, Standard Purchases, Fees). Dates are MM/DD only; year
inferred from close date on page 1. Foreign transactions use a multi-line
format with the USD amount on a "Subject to Foreign Fee" line.

Reference: docs/features/citibank-ingestors.md
"""

import logging
import re
from datetime import date
from decimal import Decimal
from typing import List, Optional

import pdfplumber

from app.ingestors.base import AbstractIngestor, RawTransaction

logger = logging.getLogger(__name__)

# Two-date transaction with amount: MM/DD  MM/DD  DESCRIPTION  $AMOUNT
_TWO_DATE_TX = re.compile(
    r"^(\d{2}/\d{2})\s+"  # transaction date
    r"(\d{2}/\d{2})\s+"  # post date
    r"(.+?)\s+"  # description (lazy)
    r"(-?\$[\d,]+\.\d{2})"  # amount
)

# One-date transaction with amount: MM/DD  DESCRIPTION  [-]$AMOUNT
_ONE_DATE_TX = re.compile(
    r"^(\d{2}/\d{2})\s+"  # date
    r"(.+?)\s+"  # description (lazy)
    r"(-?\$[\d,]+\.\d{2})"  # amount
)

# Foreign transaction first line: MM/DD  MM/DD  DESCRIPTION (no $ amount)
_TWO_DATE_NO_AMOUNT = re.compile(
    r"^(\d{2}/\d{2})\s+"  # transaction date
    r"(\d{2}/\d{2})\s+"  # post date
    r"(\S.+)"  # description (rest of line)
)

# "Subject to Foreign Fee $XX.XX" line
_FOREIGN_FEE_LINE = re.compile(
    r"Subject to Foreign Fee\s+\$([0-9,]+\.\d{2})"
)

# Close date from "New balance as of MM/DD/YY:"
_CLOSE_DATE_PATTERN = re.compile(
    r"New balance as of (\d{2}/\d{2}/\d{2}):"
)

# Section markers
_PAYMENT_SECTION = "Payments, Credits and Adjustments"
_PURCHASE_SECTION = "Standard Purchases"
_FEE_SECTION = "Fees charged"


class CitiCustomCashCardIngestor(AbstractIngestor):
    """Parser for Citi Custom Cash Card monthly PDF statements."""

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
        return "Citi Custom Cash Card Statement"

    @staticmethod
    def signature(text: str) -> bool:
        """Match Citi Custom Cash statements.

        Checks for 'Citi Custom Cash' but rejects AAdvantage cards.
        """
        upper = text.upper()
        return "CITI CUSTOM CASH" in upper and "AADVANTAGE" not in upper

    def parse(self, pdf_path: str) -> List[RawTransaction]:
        """Extract all transactions from a Citi Custom Cash PDF statement."""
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
        close date, the transaction belongs to the previous year.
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

        Tracks section headers to determine transaction direction.
        Handles foreign transactions that span multiple lines.
        """
        transactions: List[RawTransaction] = []
        current_section: Optional[str] = None

        # Buffer for foreign transactions (first line without amount)
        pending_foreign: Optional[dict] = None

        lines = text.split("\n")
        for line in lines:
            stripped = line.strip()

            # Check for "Subject to Foreign Fee" to complete pending
            # foreign transaction
            if pending_foreign is not None:
                fee_match = _FOREIGN_FEE_LINE.search(stripped)
                if fee_match:
                    amount_cents = _parse_amount(
                        "$" + fee_match.group(1)
                    )
                    direction = (
                        "credit"
                        if current_section == "payments"
                        else "debit"
                    )
                    transactions.append(
                        RawTransaction(
                            date=pending_foreign["date"],
                            post_date=pending_foreign["post_date"],
                            description=pending_foreign["description"],
                            amount_cents=amount_cents,
                            direction=direction,
                            raw_line=pending_foreign["raw_line"],
                        )
                    )
                    pending_foreign = None
                    continue
                # Skip intermediate lines (foreign currency amount, etc.)
                if not re.match(r"\d{2}/\d{2}", stripped):
                    continue
                # If we hit another date line, drop the pending (malformed)
                logger.warning(
                    "Dropping pending foreign tx — no fee line found: %s",
                    pending_foreign["raw_line"],
                )
                pending_foreign = None

            # Section detection (non-date lines only)
            if not re.match(r"\d{2}/\d{2}", stripped):
                if _PAYMENT_SECTION in stripped:
                    current_section = "payments"
                elif _PURCHASE_SECTION in stripped:
                    current_section = "purchases"
                elif _FEE_SECTION in stripped:
                    current_section = "fees"
                elif current_section and (
                    "Interest charged" in stripped
                    or "Interest charge calculation" in stripped
                ):
                    current_section = None
                continue

            if current_section is None:
                continue

            # Try two-date pattern with amount (regular purchase)
            match = _TWO_DATE_TX.match(stripped)
            if match:
                tx = self._build_transaction(
                    tx_date_str=match.group(1),
                    post_date_str=match.group(2),
                    description=match.group(3).strip(),
                    amount_str=match.group(4),
                    close_date=close_date,
                    raw_line=stripped,
                    section=current_section,
                )
                if tx:
                    transactions.append(tx)
                continue

            # In purchase section, try two-date without amount (foreign tx)
            if current_section == "purchases":
                no_amount_match = _TWO_DATE_NO_AMOUNT.match(stripped)
                if no_amount_match:
                    tx_date_str = no_amount_match.group(1)
                    post_date_str = no_amount_match.group(2)
                    description = no_amount_match.group(3).strip()

                    month, day = (
                        int(x) for x in tx_date_str.split("/")
                    )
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

                    pending_foreign = {
                        "date": iso_date,
                        "post_date": iso_post_date,
                        "description": description,
                        "raw_line": stripped,
                    }
                    continue

            # One-date pattern (payments, fees)
            if current_section in ("payments", "fees"):
                one_match = _ONE_DATE_TX.match(stripped)
                if one_match:
                    tx = self._build_transaction(
                        tx_date_str=one_match.group(1),
                        post_date_str=None,
                        description=one_match.group(2).strip(),
                        amount_str=one_match.group(3),
                        close_date=close_date,
                        raw_line=stripped,
                        section=current_section,
                    )
                    if tx:
                        transactions.append(tx)

        return transactions

    def _build_transaction(
        self,
        tx_date_str: str,
        post_date_str: Optional[str],
        description: str,
        amount_str: str,
        close_date: date,
        raw_line: str,
        section: str,
    ) -> Optional[RawTransaction]:
        """Build a RawTransaction from parsed components."""
        if not description:
            return None

        month, day = (int(x) for x in tx_date_str.split("/"))
        year = self._resolve_year(month, day, close_date)
        iso_date = date(year, month, day).isoformat()

        iso_post_date: Optional[str] = None
        if post_date_str:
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

        # Direction from section context
        if section == "payments":
            direction = "credit"
            # Ensure payment amounts are negative
            if amount_cents > 0:
                amount_cents = -amount_cents
        else:
            direction = "debit"
            # Ensure purchase/fee amounts are positive
            if amount_cents < 0:
                amount_cents = -amount_cents

        return RawTransaction(
            date=iso_date,
            post_date=iso_post_date,
            description=description,
            amount_cents=amount_cents,
            direction=direction,
            raw_line=raw_line,
        )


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
