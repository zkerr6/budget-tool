# Ingestor Guide — Adding a New Statement Parser

This guide walks through adding a new ingestor from scratch. Follow every step. When you're done, any PDF from the target institution should auto-detect and import cleanly.

---

## Prerequisites

Before starting, you need:
1. At least one sample PDF statement (redacted of sensitive data for test fixtures)
2. The `AbstractIngestor` interface in `app/ingestors/base.py`
3. Familiarity with `pdfplumber` for text/table extraction

---

## Step 1: Analyze the PDF

Open the sample PDF with pdfplumber and understand its structure:

```python
import pdfplumber

with pdfplumber.open("sample_statement.pdf") as pdf:
    for i, page in enumerate(pdf.pages):
        print(f"=== Page {i} ===")
        print(page.extract_text())
        print("--- Tables ---")
        for table in page.extract_tables():
            for row in table:
                print(row)
```

Key things to identify:
- **Unique header/footer text** for the `signature()` method (e.g., "Discover" + "Account Summary")
- **Transaction table structure**: column count, column order, header row text
- **Date format**: MM/DD, MM/DD/YYYY, etc.
- **Amount format**: does it use parentheses for credits? Separate debit/credit columns?
- **Multi-page behavior**: do tables span pages? Is there a "continued" header?
- **Non-transaction rows**: subtotals, section headers, blank rows to skip
- **Statement period**: usually on page 1, useful for validation

---

## Step 2: Create the Ingestor File

Create `app/ingestors/<institution>_<type>.py`:

```python
"""
<Institution> <Type> Statement Ingestor

Parses PDF statements from <Institution> <product name>.
Statement format: [describe layout briefly]

Reference: docs/features/<institution>_<type>_ingestor.md
"""

import re
import logging
from typing import List, Optional
from datetime import datetime

import pdfplumber

from app.ingestors.base import AbstractIngestor, RawTransaction

logger = logging.getLogger(__name__)


class InstitutionTypeIngestor(AbstractIngestor):

    @staticmethod
    def institution() -> str:
        return "Institution Name"

    @staticmethod
    def account_type() -> str:
        return "credit_card"  # or "bank", "payslip"

    @staticmethod
    def display_name() -> str:
        return "Institution Product Statement"

    @staticmethod
    def signature(text: str) -> bool:
        # Match unique identifiers from this statement type.
        # Be specific enough to avoid false positives.
        # Check first 500 chars of page 1 text.
        return "UNIQUE HEADER TEXT" in text and "ANOTHER IDENTIFIER" in text

    def parse(self, pdf_path: str) -> List[RawTransaction]:
        transactions = []
        errors = []

        with pdfplumber.open(pdf_path) as pdf:
            for page_num, page in enumerate(pdf.pages):
                try:
                    page_txs = self._parse_page(page, page_num)
                    transactions.extend(page_txs)
                except Exception as e:
                    logger.error("Error parsing page %d: %s", page_num, e)
                    errors.append(f"Page {page_num}: {e}")

        if errors:
            logger.warning("Completed with %d errors", len(errors))

        logger.info("Parsed %d transactions from %s", len(transactions), pdf_path)
        return transactions

    def _parse_page(self, page, page_num: int) -> List[RawTransaction]:
        """Parse a single page. Override this with format-specific logic."""
        raise NotImplementedError
```

---

## Step 3: Implement the Parser

The `_parse_page` method is where all the format-specific logic lives. Common patterns:

### Table-Based Statements
```python
def _parse_page(self, page, page_num: int) -> List[RawTransaction]:
    tables = page.extract_tables()
    transactions = []
    for table in tables:
        for row in table:
            if self._is_transaction_row(row):
                tx = self._row_to_transaction(row)
                if tx:
                    transactions.append(tx)
    return transactions
```

### Text-Based Statements (line-by-line regex)
```python
TX_PATTERN = re.compile(
    r'(\d{2}/\d{2})\s+'        # date
    r'(\d{2}/\d{2})\s+'        # post date
    r'(.+?)\s+'                 # description
    r'(-?\$[\d,]+\.\d{2})'     # amount
)

def _parse_page(self, page, page_num: int) -> List[RawTransaction]:
    text = page.extract_text()
    transactions = []
    for line in text.split('\n'):
        match = self.TX_PATTERN.search(line)
        if match:
            tx = self._match_to_transaction(match, line)
            transactions.append(tx)
    return transactions
```

### Amount Parsing Helper

Always return cents as integer:

```python
def _parse_amount(self, raw: str) -> int:
    """Convert '$1,234.56' or '($1,234.56)' to integer cents."""
    clean = raw.replace('$', '').replace(',', '').strip()
    is_negative = '(' in raw or '-' in clean
    clean = clean.replace('(', '').replace(')', '').replace('-', '')
    cents = int(round(float(clean) * 100))
    return -cents if is_negative else cents
```

---

## Step 4: Write Tests

Create `tests/ingestors/test_<institution>_<type>.py`:

```python
import pytest
from pathlib import Path
from app.ingestors.<module> import InstitutionTypeIngestor

FIXTURE_DIR = Path(__file__).parent.parent / "fixtures"

class TestInstitutionTypeIngestor:

    def test_signature_matches(self):
        """Signature should match sample PDF text."""
        sample_text = (FIXTURE_DIR / "institution_type_page1.txt").read_text()
        assert InstitutionTypeIngestor.signature(sample_text)

    def test_signature_rejects_other(self):
        """Signature should not match other institution text."""
        assert not InstitutionTypeIngestor.signature("Some Random Bank Statement")

    def test_parse_returns_transactions(self):
        """Parse should extract expected number of transactions."""
        ingestor = InstitutionTypeIngestor()
        txs = ingestor.parse(str(FIXTURE_DIR / "institution_type_sample.pdf"))
        assert len(txs) > 0

    def test_amounts_are_cents(self):
        """All amounts should be integers (cents)."""
        ingestor = InstitutionTypeIngestor()
        txs = ingestor.parse(str(FIXTURE_DIR / "institution_type_sample.pdf"))
        for tx in txs:
            assert isinstance(tx.amount_cents, int)

    def test_dates_are_iso(self):
        """All dates should be YYYY-MM-DD format."""
        ingestor = InstitutionTypeIngestor()
        txs = ingestor.parse(str(FIXTURE_DIR / "institution_type_sample.pdf"))
        for tx in txs:
            datetime.strptime(tx.date, "%Y-%m-%d")

    def test_no_empty_descriptions(self):
        """No transaction should have an empty description."""
        ingestor = InstitutionTypeIngestor()
        txs = ingestor.parse(str(FIXTURE_DIR / "institution_type_sample.pdf"))
        for tx in txs:
            assert tx.description.strip()
```

---

## Step 5: Add Test Fixtures

Place in `tests/fixtures/`:
- `<institution>_<type>_sample.pdf` — redacted sample statement
- `<institution>_<type>_page1.txt` — extracted text from page 1 (for signature tests)

**Redaction**: Replace account numbers with `XXXX-XXXX-XXXX-1234`. Replace names with "JOHN DOE". Keep merchant names and amounts intact (they're needed for parsing validation).

---

## Step 6: Write the Feature Doc

Create `docs/features/<institution>_<type>_ingestor.md` using `TEMPLATE.md`. Key sections:

- **Overview**: What institution/product this covers
- **Technical Approach**: Table-based vs text-based, regex patterns, edge cases
- **Testing**: What the fixture covers, known limitations
- **Open Questions**: Anything weird about this format

---

## Step 7: Log Your Work

Add an entry to `docs/agents.md` with:
- What you built
- Files created/modified
- Status
- Any gotchas the next person should know

---

## Checklist Before Done

- [ ] Ingestor file created in `app/ingestors/`
- [ ] All 5 abstract methods implemented
- [ ] `signature()` is specific (no false positives on other PDFs)
- [ ] `parse()` handles multi-page statements
- [ ] Amounts are integer cents, dates are ISO, no empty descriptions
- [ ] Test file with ≥5 test cases
- [ ] Test fixture (redacted PDF + page 1 text)
- [ ] Feature doc in `docs/features/`
- [ ] Entry in `docs/agents.md`
- [ ] All tests pass
