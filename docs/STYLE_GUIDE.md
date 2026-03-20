# CashCompass Style Guide

This document defines code, UI, and architectural conventions. All contributors (human and AI) must follow these standards to maintain consistency.

---

## 1. Code Standards

### Formatting
- **Formatter**: Black, 88-character line width
- **Import sorting**: isort, profile=black
- **Type hints**: Required on all public functions and methods
- **Docstrings**: Google-style on all classes and public methods

### Naming
- `snake_case` for everything: variables, functions, modules, files
- `_panel` suffix for UI panel classes (e.g., `OverviewPanel`)
- `_widget` suffix for reusable components (e.g., `StatCardWidget`)
- `Abstract` prefix for abstract base classes
- Constants: `UPPER_SNAKE_CASE`

### Import Order
```python
# 1. Standard library
import os
import logging
from pathlib import Path

# 2. Third-party
from PySide6.QtWidgets import QWidget
import pdfplumber

# 3. Local
from app.core.models import Transaction
from app.ui.theme import Colors
```

### Error Handling
- Never bare `except:`
- Catch specific exceptions
- Log errors with `logging.error()`, never `print()`
- UI-facing errors: show inline banner via `StatusBar.show_error(msg)`
- Ingestor errors: collect and return as list, don't raise mid-parse

### Logging
```python
import logging
logger = logging.getLogger(__name__)

logger.info("Imported %d transactions from %s", count, filename)
logger.warning("Skipped duplicate transaction: %s", tx_hash)
logger.error("Failed to parse PDF: %s", str(e), exc_info=True)
```

---

## 2. Money Rules

These are non-negotiable. Financial math errors are unacceptable.

1. **Store as integer cents.** `1599` means `$15.99`.
2. **Never use `float` for money.** Not in variables, not in function params, not in DB queries.
3. **Display formatting at UI layer only.** Use `money.format_cents(amount_cents)` → `"$15.99"`.
4. **Use `Decimal` for intermediate display math** (e.g., computing percentages for chart labels). Never for storage.
5. **Positive = debit (money out). Negative = credit (money in).** Convention is from the user's perspective for credit cards; `direction` field disambiguates.

---

## 3. UI Conventions

### Panel Structure
Every panel follows this pattern:
```python
class ExamplePanel(QDockWidget):
    def __init__(self, parent=None):
        super().__init__("Panel Title", parent)
        self._setup_ui()
        self._connect_signals()

    def _setup_ui(self):
        """Build widget tree. No logic here."""

    def _connect_signals(self):
        """Connect Qt signals to slots."""

    def refresh(self, filters: FilterState):
        """Called when global filters change. Re-query DB and update display."""
```

### Theme Usage
```python
from app.ui.theme import Colors, Fonts, Spacing

# Good
label.setStyleSheet(f"color: {Colors.TEXT_PRIMARY};")

# Bad
label.setStyleSheet("color: #E2E2F0;")  # NEVER hardcode
```

### Charts
- Use `pyqtgraph` for all embedded charts
- Category colors must come from `Colors.CATEGORY_PALETTE` (consistent across all views)
- Always show tooltips on hover
- Always include a legend when >1 series
- Y-axis for money: formatted with `$` and comma separators

### Tables
- Numbers right-aligned, monospace font
- Dates in `MMM DD, YYYY` format
- Alternating row shading using `Colors.SURFACE` / `Colors.SURFACE_HOVER`
- Click-to-edit for category assignment

---

## 4. Database Conventions

- All schema changes go through migration files in `app/core/migrations/`
- Migration filenames: `001_initial.sql`, `002_add_budgets.sql`, etc.
- Always use parameterized queries (never f-strings in SQL)
- Use `TEXT` for dates (ISO 8601), `INTEGER` for cents, `TEXT` for enums

---

## 5. Ingestor Conventions

See `docs/INGESTOR_GUIDE.md` for the full walkthrough. Key rules:

- One file per ingestor: `app/ingestors/<institution>_<type>.py`
- Must subclass `AbstractIngestor` and implement all methods
- `signature()` must be narrow enough to avoid false positives
- `parse()` must return `List[RawTransaction]`, never write to DB directly
- Include at least one test fixture (redacted PDF) in `tests/fixtures/`
- Document in `docs/features/<institution>_<type>_ingestor.md`

---

## 6. Git Conventions

- Commit messages: `type: short description` (e.g., `feat: add Discover Card ingestor`)
- Types: `feat`, `fix`, `refactor`, `docs`, `test`, `chore`
- One logical change per commit
- Feature branches: `feature/<short-name>`
