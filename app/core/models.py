"""Data classes for CashCompass domain objects."""

from dataclasses import dataclass
from typing import Literal, Optional

EconomicType = Literal["expense", "income", "refund", "internal_transfer", "unresolved"]
ApprovedValidation = Literal["reconciled", "confirmed_csv"]


@dataclass
class Account:
    """A financial account (credit card, bank, etc.)."""

    id: Optional[int] = None
    name: str = ""
    type: str = ""  # "credit_card", "bank", "payslip"
    institution: str = ""
    last_import: Optional[str] = None
    created_at: Optional[str] = None


@dataclass
class Category:
    """A broad spending category."""

    id: Optional[int] = None
    name: str = ""
    icon: Optional[str] = None
    color: Optional[str] = None


@dataclass
class Subcategory:
    """A narrow subcategory within a broad category."""

    id: Optional[int] = None
    category_id: int = 0
    name: str = ""


@dataclass
class Transaction:
    """A single financial transaction."""

    id: Optional[int] = None
    account_id: int = 0
    date: str = ""  # YYYY-MM-DD
    post_date: Optional[str] = None
    description: str = ""
    amount: int = 0  # cents — NEVER float
    direction: str = ""  # "debit" or "credit"
    category_id: Optional[int] = None
    subcategory_id: Optional[int] = None
    hash: Optional[str] = None
    raw_source: Optional[str] = None
    created_at: Optional[str] = None
    economic_type: EconomicType = "unresolved"
    merchant: Optional[str] = None
    type_overridden: bool = False
    category_overridden: bool = False
    merchant_overridden: bool = False


@dataclass
class CategoryRule:
    """A rule mapping transaction descriptions to categories."""

    id: Optional[int] = None
    pattern: str = ""  # regex
    category_id: int = 0
    subcategory_id: Optional[int] = None
    priority: int = 0
    source: str = "user"  # "default", "user", "llm"


@dataclass
class ImportRecord:
    """Record of a file import operation."""

    id: Optional[int] = None
    account_id: int = 0
    filename: str = ""
    file_hash: str = ""
    tx_count: Optional[int] = None
    imported_at: Optional[str] = None
    status: Literal["legacy", "failed", "approved"] = "legacy"
    validation_state: Literal["unknown", "failed"] | ApprovedValidation = "unknown"
    parser: str | None = None
    parser_version: str | None = None
    coverage_start: str | None = None
    coverage_end: str | None = None


@dataclass(frozen=True)
class SourceObservation:
    """One source occurrence. Supply a ledger ID only for a resolved overlap."""

    locator: str
    date: str
    description: str
    amount_cents: int
    raw_source: str
    post_date: str | None = None
    provider_reference: str | None = None
    transaction_id: int | None = None


@dataclass(frozen=True)
class ControlTotal:
    """One named statement total and its extracted counterpart."""

    name: str
    expected_cents: int
    extracted_cents: int
    note: str = ""


@dataclass(frozen=True)
class ApprovedBatch:
    """Reviewed rows and declared coverage supplied by the import service."""

    account_id: int
    filename: str
    file_hash: str
    parser: str
    parser_version: str
    coverage_start: str
    coverage_end: str
    validation_state: ApprovedValidation
    observations: tuple[SourceObservation, ...]
    totals: tuple[ControlTotal, ...] = ()


@dataclass(frozen=True)
class PayItem:
    section: str
    label: str
    current: int | None
    ytd: int | None
    locator: str


@dataclass(frozen=True)
class Paystub:
    pay_date: str
    items: tuple[PayItem, ...]

    def summary(self, label: str) -> PayItem:
        return next(
            i for i in self.items if i.section == "Summary" and i.label == label
        )
