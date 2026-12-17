"""Discover It text statements. The right sidebar is outside the amount column."""

import re

from app.ingestors import card
from app.ingestors.base import (
    AbstractIngestor,
    Line,
    RawTransaction,
    Statement,
    StatementError,
)

_PERIOD_PATTERN = re.compile(
    rf"OPEN TO CLOSE DATE:\s*{card.DATE}\s*-\s*{card.DATE}", re.I
)
_TX_PATTERN = re.compile(
    rf"(\d{{2}}/\d{{2}})\s+(.+?)\s+([+\-\u2212]?)\s*({card.MONEY})"
)
# The purchase table prints transaction dates without posting dates. Allow one
# prior monthly cycle for delayed purchases, never for credits, fees or interest.
_PURCHASE_LOOKBACK_DAYS = 31


class DiscoverCardIngestor(AbstractIngestor):
    version = "6"
    required_controls = frozenset({"purchases", "credits"})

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
        upper = text.upper()
        return "DISCOVER" in upper and "CARD ENDING IN" in upper

    def extract(self, lines: tuple[Line, ...]) -> Statement:
        start, end = card.period(lines, _PERIOD_PATTERN)
        # Some Discover statements call the purchase total "Transactions"
        # while the dated table still explicitly identifies Purchases.
        expected = card.controls(lines, transactions_as_purchases=True)
        rows = []
        section = None
        amount_edge = None
        for original in lines:
            if "DATE" in original.text.upper() and not original.text[:1].isdigit():
                for word, edge in original.words:
                    if word.upper() == "AMOUNT":
                        amount_edge = edge
                        break
            line = (
                original.column(0, amount_edge + 6)
                if amount_edge is not None
                else original
            )
            section = card.section_for(line, section, expected)
            if not card.candidate(line, section):
                continue

            # The right-aligned last field must be the transaction amount.
            # Neither a dollar amount in the description nor rewards can supply it.
            if amount_edge is None:
                raise StatementError(
                    f"{line.locator} has no amount column header. Check the Discover layout."
                )
            match = _TX_PATTERN.fullmatch(line.text)
            if not match or abs(line.words[-1][1] - amount_edge) > 6:
                raise StatementError(
                    f"{line.locator} is unreadable. Check the Discover date, description and amount column."
                )
            mmdd, description, sign, raw = match.groups()
            amount = card.cents(raw) * (-1 if sign in ("-", "\u2212") else 1)
            activity = card.check_row(line, section, amount)
            rows.append(
                RawTransaction(
                    date=card.resolve(
                        mmdd,
                        start,
                        end,
                        line,
                        lookback_days=(
                            _PURCHASE_LOOKBACK_DAYS if activity == "purchases" else 0
                        ),
                    ),
                    post_date=None,
                    description=description,
                    amount_cents=amount,
                    raw_line=original.text,
                    locator=line.locator,
                    section=activity,
                )
            )
        return card.reconcile(start, end, rows, expected)
