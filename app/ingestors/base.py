"""Statement extraction contract. Adapters never open a database."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import pdfplumber
from pdfplumber.utils import cluster_objects

from app.core.models import ControlTotal, Paystub


class StatementError(ValueError):
    """Safe, actionable feedback. Never include file paths or raw source values."""


@dataclass(frozen=True)
class Line:
    page: int
    number: int
    text: str
    words: tuple[tuple[str, float], ...]

    left_edges: tuple[float, ...] = ()
    centers_y: tuple[float, ...] = ()
    width: float = 612

    def column(self, left: float, right: float) -> "Line":
        """Keep whole words in a horizontal band and retain source coordinates."""
        if not self.words:
            return self
        indices = [
            i
            for i, (_, edge) in enumerate(self.words)
            if edge <= right and (not self.left_edges or self.left_edges[i] >= left)
        ]
        words = tuple(self.words[i] for i in indices)
        starts = tuple(self.left_edges[i] for i in indices) if self.left_edges else ()
        centers = tuple(self.centers_y[i] for i in indices) if self.centers_y else ()
        return Line(
            self.page,
            self.number,
            " ".join(w for w, _ in words),
            words,
            starts,
            centers,
            self.width,
        )

    @property
    def locator(self) -> str:
        return f"Page {self.page}, line {self.number}"


def read_lines(data: bytes) -> tuple[Line, ...]:
    """Retain horizontal positions to separate adjacent PDF columns."""
    lines = []
    with pdfplumber.open(BytesIO(data)) as pdf:
        for page_number, page in enumerate(pdf.pages, 1):
            groups = cluster_objects(page.extract_words(), "top", tolerance=3)
            for number, group in enumerate(groups, 1):
                ordered = sorted(group, key=lambda w: w["x0"])
                words = tuple((w["text"], w["x1"]) for w in ordered)
                lines.append(
                    Line(
                        page_number,
                        number,
                        " ".join(w[0] for w in words),
                        words,
                        tuple(w["x0"] for w in ordered),
                        tuple((w["top"] + w["bottom"]) / 2 for w in ordered),
                        page.width,
                    )
                )
            page.close()
    if not lines:
        raise StatementError(
            "No selectable text. Image-only PDFs are unsupported. Download the original text PDF."
        )
    return tuple(lines)


@dataclass(frozen=True)
class RawTransaction:
    date: str
    post_date: str | None
    description: str
    amount_cents: int
    raw_line: str
    locator: str
    section: str
    provider_reference: str | None = None

    @property
    def direction(self) -> str:
        return "credit" if self.amount_cents < 0 else "debit"


@dataclass(frozen=True)
class Statement:
    start: str
    end: str
    rows: tuple[RawTransaction, ...]
    totals: tuple[ControlTotal, ...]
    payroll: Paystub | None = None


class AbstractIngestor(ABC):
    """Interface shared by registered statement formats."""

    version = "2"
    required_controls: frozenset[str] = frozenset()

    @staticmethod
    @abstractmethod
    def institution() -> str:
        """Return institution name."""

    @staticmethod
    @abstractmethod
    def account_type() -> str:
        """Return the destination account type."""

    @staticmethod
    @abstractmethod
    def signature(text: str) -> bool:
        """Check for unique headers/footers."""

    @staticmethod
    @abstractmethod
    def display_name() -> str:
        """Human-readable name."""

    @abstractmethod
    def extract(self, lines: tuple[Line, ...]) -> Statement:
        """Extract rows, coverage and statement controls."""

    def parse(self, pdf_path: str) -> list[RawTransaction]:
        """Compatibility interface for callers needing only extracted rows."""
        return list(self.extract(read_lines(Path(pdf_path).read_bytes())).rows)
