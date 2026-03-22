"""U.S. Bank Kroger credit card statement ingestor.

Parses PDF statements from the Kroger Rewards World Elite Mastercard
issued by U.S. Bank.
Statement format: text-based, transactions on pages 2+, two sections
(Payments and Other Credits, Purchases and Other Debits).
Dates are MM/DD only; year inferred from the Open/Closing Date header.
Credits are indicated by a "CR" suffix on the amount.

Reference: docs/features/usb_kroger_card_ingestor.md
"""

import logging
import re
from datetime import date
from decimal import Decimal
from typing import List, Optional, Tuple

import pdfplumber

from app.ingestors.base import AbstractIngestor, RawTransaction

logger = logging.getLogger(__name__)

# Matches a transaction line: post_date, trans_date, ref#, description, amount[CR]
_TX_PATTERN = re.compile(
    r"^(\d{2}/\d{2})\s+"  # post date MM/DD
    r"(\d{2}/\d{2})\s+"  # trans date MM/DD
    r"\S+\s+"  # ref # (letters or digits, discarded)
    r"(.+?)\s+"  # description (lazy)
    r"\$([\d,]+\.\d{2})"  # amount like $63.12
    r"(CR)?\s*$"  # optional CR suffix for credits
)

# Matches the statement period header on page 1
_PERIOD_PATTERN = re.compile(
    r"Open Date:\s*(\d{2}/\d{2}/\d{4})\s+"
    r"Closing Date:\s*(\d{2}/\d{2}/\d{4})"
)


class USBKrogerCardIngestor(AbstractIngestor):
    """Parser for U.S. Bank Kroger Rewards Mastercard PDF statements."""

    @staticmethod
    def institution() -> str:
        return "U.S. Bank"

    @staticmethod
    def account_type() -> str:
        return "credit_card"

    @staticmethod
    def display_name() -> str:
        return "Kroger Rewards World Elite Mastercard Statement"

    @staticmethod
    def signature(text: str) -> bool:
        """Match Kroger/US Bank card statements by unique header text."""
        upper = text.upper()
        return (
            "KROGER" in upper
            and "MASTERCARD" in upper
            and "CARDMEMBER SERVICE" in upper
        )

    def parse(self, pdf_path: str) -> List[RawTransaction]:
        """Extract all transactions from a Kroger/US Bank card PDF statement."""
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
        """Extract open/close dates from the Open Date / Closing Date header."""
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
            "Could not find Open Date / Closing Date header in PDF"
        )

    @staticmethod
    def _resolve_year(
        month: int, day: int, open_date: date, close_date: date
    ) -> int:
        """Determine the year for a MM/DD date within the statement period."""
        try:
            candidate = date(close_date.year, month, day)
        except ValueError:
            return close_date.year

        if open_date <= candidate <= close_date:
            return close_date.year

        prev_candidate = date(close_date.year - 1, month, day)
        if open_date <= prev_candidate <= close_date:
            return close_date.year - 1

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

            post_date_str = match.group(1)
            trans_date_str = match.group(2)
            description = match.group(3).strip()
            amount_str = match.group(4)
            is_credit = match.group(5) == "CR"

            if not description:
                continue

            # Resolve trans date year
            t_month, t_day = (int(x) for x in trans_date_str.split("/"))
            t_year = self._resolve_year(t_month, t_day, open_date, close_date)
            iso_trans_date = date(t_year, t_month, t_day).isoformat()

            # Resolve post date year
            p_month, p_day = (int(x) for x in post_date_str.split("/"))
            p_year = self._resolve_year(p_month, p_day, open_date, close_date)
            iso_post_date = date(p_year, p_month, p_day).isoformat()

            amount_cents = _parse_amount(amount_str, is_credit)
            direction = "credit" if is_credit else "debit"

            transactions.append(
                RawTransaction(
                    date=iso_trans_date,
                    post_date=iso_post_date,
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


def _parse_amount(raw: str, is_credit: bool) -> int:
    """Convert '1,234.56' to integer cents. Negate if credit."""
    clean = raw.replace(",", "").strip()
    cents = int(Decimal(clean) * 100)
    return -cents if is_credit else cents
