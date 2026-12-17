"""U.S. Bank Kroger Rewards monthly text statements."""

import re
from datetime import date, timedelta

from app.ingestors import card
from app.ingestors.base import (
    AbstractIngestor,
    Line,
    RawTransaction,
    Statement,
    StatementError,
)

_PERIOD_PATTERN = re.compile(
    rf"Open Date:\s*{card.DATE}\s+Closing Date:\s*{card.DATE}", re.I
)
_TX_PATTERN = re.compile(
    rf"(\d{{2}}/\d{{2}})\s+(\d{{2}}/\d{{2}})\s+(\S+)\s+(.+)\s+({card.MONEY})\s*(CR)?"
)


class USBKrogerCardIngestor(AbstractIngestor):
    version = "4"
    required_controls = frozenset({"purchases", "credits"})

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
        upper = text.upper()
        return (
            "KROGER" in upper
            and "MASTERCARD" in upper
            and "CARDMEMBER SERVICE" in upper
        )

    def extract(self, lines: tuple[Line, ...]) -> Statement:
        start, end = card.period(lines, _PERIOD_PATTERN)
        expected = card.controls(lines)
        rows = []
        section = None
        for line in lines:
            section = card.section_for(line, section, expected)
            if not card.candidate(line, section):
                continue
            match = _TX_PATTERN.fullmatch(line.text)
            if not match:
                raise StatementError(
                    f"{line.locator} is unreadable. Check both dates, reference and amount including CR."
                )
            posted, transacted, reference, description, raw, cr = match.groups()
            post_date = date.fromisoformat(card.resolve(posted, start, end, line))
            # A charge may precede the opening date. Reject implausibly old
            # dates instead of silently moving a future date back a full year.
            earliest = post_date - timedelta(days=min(31, post_date.toordinal() - 1))
            amount = card.cents(raw) * (-1 if cr else 1)
            rows.append(
                RawTransaction(
                    date=card.resolve(transacted, earliest, post_date, line),
                    post_date=post_date.isoformat(),
                    description=description,
                    amount_cents=amount,
                    raw_line=line.text,
                    locator=line.locator,
                    section=card.check_row(line, section, amount),
                    provider_reference=reference,
                )
            )
        return card.reconcile(start, end, rows, expected)
