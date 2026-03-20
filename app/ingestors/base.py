"""Abstract base class for all statement ingestors."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class RawTransaction:
    """A single transaction extracted from a PDF, before DB insertion."""

    date: str  # YYYY-MM-DD
    post_date: Optional[str]  # YYYY-MM-DD or None
    description: str  # Raw merchant string
    amount_cents: int  # Positive = debit, negative = credit
    direction: str  # "debit" or "credit"
    raw_line: str  # Original text for audit trail


class AbstractIngestor(ABC):
    """Interface that all statement ingestors must implement."""

    @staticmethod
    @abstractmethod
    def institution() -> str:
        """Return institution name, e.g. 'Discover'."""

    @staticmethod
    @abstractmethod
    def account_type() -> str:
        """Return 'credit_card', 'bank', or 'payslip'."""

    @staticmethod
    @abstractmethod
    def signature(text: str) -> bool:
        """Return True if this PDF's raw text matches this ingestor.

        Used for auto-detection. Check for unique headers/footers.
        """

    @abstractmethod
    def parse(self, pdf_path: str) -> List[RawTransaction]:
        """Extract all transactions from the PDF file."""

    @staticmethod
    @abstractmethod
    def display_name() -> str:
        """Human-readable name, e.g. 'Discover It Card Statement'."""
