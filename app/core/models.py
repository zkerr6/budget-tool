"""Data classes for CashCompass domain objects."""

from dataclasses import dataclass, field
from typing import Optional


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
    hash: str = ""
    raw_source: Optional[str] = None
    created_at: Optional[str] = None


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
