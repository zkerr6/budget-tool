# CashCompass — Personal Finance Dashboard

## Spec Sheet v1.0

---

## 1. Product Overview

**CashCompass** is a fully offline, modular desktop application for ingesting personal financial documents (credit card statements, bank statements, pay slips) and producing a comprehensive view of spending, savings, and financial habits over time.

All data stays local. No cloud dependencies except an optional local LLM via Ollama for ambiguous transaction categorization.

---

## 2. Tech Stack

| Layer | Choice | Rationale |
|---|---|---|
| Language | Python 3.11+ | Debuggable, rich ecosystem, compilable via PyInstaller/Nuitka |
| UI Framework | PySide6 (Qt 6) | Native look, rich widget set, mature, compiles cleanly |
| Database | SQLite (via `sqlite3` stdlib) | Zero config, single-file, fully offline |
| PDF Parsing | `pdfplumber` + `camelot` (tables) | Best-in-class for structured PDF extraction |
| Charts | `pyqtgraph` (primary) + `matplotlib` (fallback for complex plots) | Fast embedded Qt-native charts |
| Local LLM | Ollama (HTTP API at `localhost:11434`) | Easy model management, runs any GGUF model |
| Packaging | PyInstaller (dev) → Nuitka (release) | PyInstaller for fast iteration, Nuitka for optimized binary |

---

## 3. Architecture

### 3.1 High-Level Module Map

```
cashcompass/
├── main.py                     # Entry point
├── app/
│   ├── core/
│   │   ├── db.py               # SQLite connection, migrations, schema
│   │   ├── models.py           # Data classes (Transaction, Account, Category, etc.)
│   │   ├── categorizer.py      # Rules engine + Ollama fallback
│   │   └── settings.py         # App config (paths, preferences, Ollama endpoint)
│   ├── ingestors/
│   │   ├── base.py             # AbstractIngestor interface
│   │   ├── registry.py         # Auto-discovers and registers ingestors
│   │   ├── discover_card.py    # Discover Card statement parser (reference impl)
│   │   └── README.md           # How to write a new ingestor
│   ├── ui/
│   │   ├── main_window.py      # Top-level QMainWindow, tab/dock management
│   │   ├── theme.py            # Color palette, fonts, spacing constants
│   │   ├── widgets/
│   │   │   ├── import_panel.py     # Drag-and-drop PDF import + ingestor selection
│   │   │   ├── overview_panel.py   # Summary cards (total spend, savings rate, etc.)
│   │   │   ├── chart_panel.py      # Time-series, bar, pie charts
│   │   │   ├── table_panel.py      # Detailed transaction table with filtering
│   │   │   ├── category_panel.py   # Category management (broad + narrow)
│   │   │   ├── habits_panel.py     # Time-of-day / day-of-week heatmaps
│   │   │   └── account_panel.py    # Per-account detail view
│   │   └── components/
│   │       ├── stat_card.py        # Reusable metric card widget
│   │       ├── filter_bar.py       # Date range, account, category filters
│   │       └── search_bar.py       # Transaction search
│   └── utils/
│       ├── date_utils.py       # Fiscal week/month boundaries, period math
│       └── money.py            # Decimal money handling (never floats)
├── tests/
│   ├── ingestors/
│   ├── core/
│   └── fixtures/               # Sample PDFs and expected outputs
├── docs/
│   ├── agents.md               # Agent workflow tracking (see §8)
│   ├── features/
│   │   ├── TEMPLATE.md         # Feature spec template
│   │   ├── discover_card_ingestor.md
│   │   └── ...                 # One file per feature
│   ├── STYLE_GUIDE.md          # UI/UX conventions, code standards
│   └── INGESTOR_GUIDE.md       # Step-by-step: adding a new ingestor
├── resources/
│   ├── icons/
│   ├── category_rules.json     # Default categorization rules
│   └── theme.qss               # Qt stylesheet
└── pyproject.toml
```

### 3.2 Data Flow

```
PDF File
  → Ingestor (parses raw text/tables into Transaction objects)
  → Categorizer (rules-based pass, then Ollama for unknowns)
  → SQLite (persisted, deduplicated by hash)
  → UI Panels (query DB, render charts/tables)
```

### 3.3 Modular Window System

The main window uses **QDockWidget** panels that can be:
- Rearranged by dragging
- Detached into floating windows
- Shown/hidden via a View menu
- Layout saved/restored per session

Default layout:
```
┌──────────────────────────────────────────────┐
│  Filter Bar (date range, account, category)  │
├──────────────┬───────────────────────────────┤
│              │                               │
│  Overview    │     Chart Panel               │
│  Cards       │     (time-series, pie, bar)   │
│              │                               │
├──────────────┼───────────────────────────────┤
│              │                               │
│  Categories  │     Transaction Table         │
│  Breakdown   │     (sortable, filterable)    │
│              │                               │
├──────────────┴───────────────────────────────┤
│  Habits Heatmap (time-of-day / day-of-week)  │
└──────────────────────────────────────────────┘
```

---

## 4. Data Model

### 4.1 Schema

```sql
CREATE TABLE accounts (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,           -- "Discover It", "Citi Double Cash"
    type        TEXT NOT NULL,           -- "credit_card", "bank", "payslip"
    institution TEXT NOT NULL,           -- "Discover", "Citibank", "Chase"
    last_import TEXT,                    -- ISO timestamp
    created_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE transactions (
    id              INTEGER PRIMARY KEY,
    account_id      INTEGER NOT NULL REFERENCES accounts(id),
    date            TEXT NOT NULL,       -- ISO date YYYY-MM-DD
    post_date       TEXT,                -- ISO date, if different from transaction date
    description     TEXT NOT NULL,       -- Raw merchant string from statement
    amount          INTEGER NOT NULL,    -- Amount in CENTS (never float)
    direction       TEXT NOT NULL,       -- "debit" or "credit"
    category_id     INTEGER REFERENCES categories(id),
    subcategory_id  INTEGER REFERENCES subcategories(id),
    hash            TEXT UNIQUE NOT NULL, -- SHA256(account_id + date + description + amount)
    raw_source      TEXT,                -- Original line/row from PDF for audit
    created_at      TEXT DEFAULT (datetime('now'))
);

CREATE TABLE categories (
    id      INTEGER PRIMARY KEY,
    name    TEXT UNIQUE NOT NULL,        -- "Restaurants", "Housing", "Groceries"
    icon    TEXT,                        -- emoji or icon ref
    color   TEXT                         -- hex color for charts
);

CREATE TABLE subcategories (
    id          INTEGER PRIMARY KEY,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    name        TEXT NOT NULL,           -- "Chipotle", "Walmart", "Kroger"
    UNIQUE(category_id, name)
);

CREATE TABLE category_rules (
    id              INTEGER PRIMARY KEY,
    pattern         TEXT NOT NULL,       -- regex pattern matched against description
    category_id     INTEGER NOT NULL REFERENCES categories(id),
    subcategory_id  INTEGER REFERENCES subcategories(id),
    priority        INTEGER DEFAULT 0,   -- higher = checked first
    source          TEXT DEFAULT 'user'  -- 'default', 'user', 'llm'
);

CREATE TABLE imports (
    id          INTEGER PRIMARY KEY,
    account_id  INTEGER NOT NULL REFERENCES accounts(id),
    filename    TEXT NOT NULL,
    file_hash   TEXT NOT NULL,           -- detect duplicate imports
    tx_count    INTEGER,
    imported_at TEXT DEFAULT (datetime('now'))
);
```

### 4.2 Money Handling

All monetary values stored as **integers in cents**. Display formatting happens only at the UI layer. No floats ever touch financial data.

```python
# Good
amount_cents: int = 1599  # $15.99

# Bad
amount: float = 15.99  # NEVER
```

---

## 5. Core Features

### 5.1 PDF Import

- Drag-and-drop zone or file picker
- Auto-detect ingestor by matching PDF content against registered ingestor signatures
- Manual ingestor override dropdown
- Import progress bar with line-by-line preview
- Duplicate detection: skip transactions already imported (by hash)
- Import log: every import recorded with filename, hash, timestamp, tx count

### 5.2 Categorization

**Layer 1 — Rules Engine (instant, deterministic)**
- Regex patterns matched against transaction descriptions
- Priority-ordered: first match wins
- Ships with ~200 default rules covering common merchants
- Users can add/edit/delete rules via the Category panel
- Rules stored in `category_rules` table and exportable as JSON

**Layer 2 — Ollama Fallback (optional, local)**
- Uncategorized transactions batched and sent to local Ollama
- Prompt template: "Categorize this transaction: '{description}' for ${amount}. Choose from: [list of categories]. Respond with JSON."
- Model suggestion: `mistral` or `llama3.2` (small, fast, good at classification)
- LLM-suggested categories flagged as `source='llm'` for user review
- User confirmation promotes the suggestion to a permanent rule
- Graceful degradation: if Ollama is unreachable, transactions stay "Uncategorized"

**Category Hierarchy:**

| Broad Category | Example Subcategories |
|---|---|
| Restaurants | Chipotle, Chick-fil-A, Local Pizza |
| Groceries | Kroger, Walmart Grocery, Aldi |
| Housing | Rent, Mortgage, HOA |
| Transportation | Gas, Uber, Car Insurance |
| Utilities | Electric, Water, Internet |
| Entertainment | Netflix, Spotify, Steam |
| Shopping | Amazon, Target, Walmart |
| Health | CVS, Doctor Copay, Gym |
| Income | Paycheck, Bonus, Reimbursement |
| Transfers | Credit Card Payment, Savings Transfer |
| Uncategorized | (default bucket) |

### 5.3 Dashboard Views

**Overview Panel**
- Total spending (period)
- Total income (period)
- Net savings and savings rate %
- Top 5 categories by spend
- Month-over-month trend arrow

**Chart Panel**
- Spending over time: stacked area chart by category (monthly/weekly/yearly toggle)
- Category pie chart: broad categories with drill-down to subcategories
- Income vs. Expenses: grouped bar chart
- All charts interactive (hover tooltips, click to filter)

**Transaction Table**
- Columns: Date, Description, Amount, Category, Subcategory, Account
- Sortable by any column
- Inline category editing (click to reassign)
- Full-text search across descriptions
- Export to CSV

**Habits Panel**
- Day-of-week × time-of-day heatmap (if time data available from source)
- Average transaction size by day of week
- Spending velocity: rolling 7-day average line chart
- "Impulse score": small transactions outside business hours flagged

**Account Panel**
- Per-account summary cards
- Unified "All Accounts" default view
- Account-level filtering propagates to all other panels

### 5.4 Time Filtering

Global filter bar applies to all panels simultaneously:
- Presets: This Month, Last Month, This Quarter, YTD, Last 12 Months, All Time
- Custom date range picker
- Weekly / Monthly / Yearly aggregation toggle

---

## 6. Ingestor System

### 6.1 Abstract Interface

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional

@dataclass
class RawTransaction:
    date: str                    # YYYY-MM-DD
    post_date: Optional[str]     # YYYY-MM-DD or None
    description: str             # Raw merchant string
    amount_cents: int            # Positive = debit, negative = credit
    direction: str               # "debit" or "credit"
    raw_line: str                # Original text for audit trail

class AbstractIngestor(ABC):

    @staticmethod
    @abstractmethod
    def institution() -> str:
        """Return institution name, e.g. 'Discover'"""

    @staticmethod
    @abstractmethod
    def account_type() -> str:
        """Return 'credit_card', 'bank', or 'payslip'"""

    @staticmethod
    @abstractmethod
    def signature(text: str) -> bool:
        """Return True if this PDF's raw text matches this ingestor.
        Used for auto-detection. Check for unique headers/footers."""

    @abstractmethod
    def parse(self, pdf_path: str) -> List[RawTransaction]:
        """Extract all transactions from the PDF file."""

    @staticmethod
    @abstractmethod
    def display_name() -> str:
        """Human-readable name, e.g. 'Discover It Card Statement'"""
```

### 6.2 Ingestor Registry

```python
# registry.py — auto-discovers all ingestors in the ingestors/ package
import importlib, pkgutil

class IngestorRegistry:
    _ingestors: list = []

    @classmethod
    def discover(cls):
        """Import all modules in ingestors/, register AbstractIngestor subclasses."""

    @classmethod
    def detect(cls, pdf_path: str) -> Optional[AbstractIngestor]:
        """Try each registered ingestor's signature() against pdf text."""

    @classmethod
    def all(cls) -> list:
        """Return all registered ingestors for manual selection dropdown."""
```

### 6.3 Writing a New Ingestor

See `docs/INGESTOR_GUIDE.md` for full walkthrough. Summary:

1. Create `app/ingestors/<institution>_<type>.py`
2. Subclass `AbstractIngestor`
3. Implement all 5 methods
4. Add test fixtures in `tests/fixtures/`
5. Add feature doc in `docs/features/<institution>_<type>_ingestor.md`
6. Log work in `docs/agents.md`

The registry auto-discovers it — no manual registration needed.

---

## 7. UI/UX Standards

### 7.1 Visual Design

**Color Palette**
```
Background:     #1E1E2E  (dark surface)
Surface:        #282840  (cards, panels)
Surface Hover:  #313150
Primary:        #7C5CFC  (actions, highlights)
Primary Light:  #9D84FD
Success:        #4ADE80  (income, positive)
Danger:         #F87171  (spending, negative)
Warning:        #FBBF24
Text Primary:   #E2E2F0
Text Secondary: #8888A0
Border:         #3A3A52
```

**Typography**
- Font: "Inter" (bundled) for UI, system monospace for tables/numbers
- Headings: 18px semibold
- Body: 14px regular
- Captions: 12px regular, secondary color
- Numbers: always right-aligned, monospace, with comma separators

**Spacing**
- Base unit: 8px
- Card padding: 16px
- Panel gaps: 12px
- Border radius: 8px (cards), 6px (buttons), 4px (inputs)

### 7.2 Component Standards

- All monetary values show 2 decimal places with `$` prefix
- Negative amounts shown in danger color with `-` prefix
- Positive amounts (income/credits) shown in success color with `+` prefix
- Loading states: skeleton placeholders, not spinners
- Empty states: illustration + helpful text ("Import a statement to get started")
- Error states: inline error banners, not modal popups

### 7.3 Qt Stylesheet

A `resources/theme.qss` file provides the dark theme. All widgets inherit from this. Custom widgets must use palette constants from `ui/theme.py`, never hardcoded hex values.

---

## 8. Agent Workflow System

### 8.1 `docs/agents.md`

This is the **single source of truth** for all work done on the project by any agent (human or AI). It tracks what was done, what's in progress, and what's blocked.

```markdown
# Agent Work Log

## Format
Each entry:
- **Date**: YYYY-MM-DD
- **Agent**: identifier (human name or AI model)
- **Task**: what was done
- **Files touched**: list of files created/modified
- **Status**: completed | in-progress | blocked
- **Notes**: context for next agent picking this up

## Log

### 2026-XX-XX — [Agent Name]
- **Task**: [description]
- **Files**: [list]
- **Status**: completed
- **Notes**: [any context]
```

### 8.2 Feature Docs (`docs/features/`)

Every feature gets its own markdown file. Use `docs/features/TEMPLATE.md`:

```markdown
# Feature: [Name]

## Status
[ ] Not Started / [x] In Progress / [ ] Complete

## Overview
One-paragraph summary of what this feature does.

## Requirements
- Bullet list of functional requirements

## Technical Approach
How it's implemented — which modules, which patterns.

## Data Model Changes
Any new tables, columns, or migrations.

## UI Changes
Which panels are affected, wireframe sketch if relevant.

## Testing
- What test fixtures are needed
- Key assertions

## Open Questions
Anything unresolved.

## Change Log
| Date | Author | Change |
|---|---|---|
```

### 8.3 `docs/STYLE_GUIDE.md`

Covers:
- Code formatting (Black, 88 char lines, isort)
- Naming conventions (snake_case everything, `_panel` suffix for UI classes)
- Import ordering (stdlib → third-party → local, grouped)
- Error handling patterns (never bare `except:`)
- Logging conventions (use `logging`, not `print`)
- UI patterns (how to create a new panel, how to connect signals)
- Money handling rules (cents only, Decimal for display math)

### 8.4 `docs/INGESTOR_GUIDE.md`

Step-by-step guide for adding a new ingestor, including:
- How to analyze a new PDF format (what to look for)
- The abstract interface contract
- Example: walking through the Discover Card ingestor line by line
- How to write the signature matcher
- How to handle edge cases (multi-page, credits vs debits, statement date ranges)
- Testing expectations
- Checklist before marking complete

---

## 9. Build & Distribution

### 9.1 Development

```bash
# Setup
python -m venv .venv
source .venv/bin/activate  # or .venv\Scripts\activate on Windows
pip install -e ".[dev]"

# Run
python main.py

# Test
pytest tests/
```

### 9.2 Compilation

```bash
# Dev builds (fast, larger)
pyinstaller cashcompass.spec

# Release builds (optimized, slower compile)
nuitka --standalone --enable-plugin=pyside6 main.py
```

Target: single-folder distribution for Windows 10/11. Installer via Inno Setup.

---

## 10. Phase Roadmap

### Phase 1 — Foundation (MVP)
- [ ] Project scaffolding, DB schema, migrations
- [ ] Abstract ingestor interface + registry
- [ ] Discover Card ingestor (reference implementation)
- [ ] Rules-based categorizer with default rules
- [ ] Main window with dock layout
- [ ] Import panel (file picker + progress)
- [ ] Transaction table with sorting/filtering
- [ ] Overview panel with summary cards
- [ ] Basic spending-over-time chart

### Phase 2 — Analytics
- [ ] Category pie/bar charts with drill-down
- [ ] Weekly/monthly/yearly aggregation toggle
- [ ] Income vs. expenses chart
- [ ] Savings rate tracking
- [ ] Time-of-day / day-of-week heatmap
- [ ] Habits analysis ("impulse score")

### Phase 3 — Intelligence
- [ ] Ollama integration for ambiguous categorization
- [ ] LLM-suggested rules with user confirmation flow
- [ ] Smart duplicate detection (fuzzy matching)
- [ ] Budget targets and alerts

### Phase 4 — Polish & Distribution
- [ ] Nuitka compiled build
- [ ] Windows installer
- [ ] Onboarding flow (first-run wizard)
- [ ] Export (CSV, PDF reports)
- [ ] Settings panel (Ollama config, theme toggle, category management)

### Ongoing — New Ingestors
Each new ingestor is a standalone task, documented in its own feature MD:
- [ ] Citibank credit card
- [ ] Chase bank statement
- [ ] Generic CSV import (user-mapped columns)
- [ ] Pay stub (ADP, Gusto, etc.)

---

## 11. Key Design Decisions

**Why cents-as-integers?** Floating point causes rounding errors in financial math. $19.99 + $0.01 should always equal $20.00. Storing cents as `int` makes this trivially correct.

**Why SQLite over Postgres?** This is a personal tool. SQLite is zero-config, ships as a single file, backs up by copying, and handles the data volume (even years of statements are <100K rows) without breaking a sweat.

**Why auto-discovery for ingestors?** Adding a new ingestor should be "drop a file in the folder and it works." No touching a central registry, no modifying config files. This makes it maximally easy for future agents to add support for new statement types.

**Why QDockWidget?** Users have different screen sizes and priorities. Some want the chart big, some want the table dominant. Dockable panels let them customize without us building a layout editor.

**Why Ollama over Claude API?** The spec calls for fully offline operation. Financial data should never leave the machine. Ollama runs entirely locally and the categorization task is simple enough for a 7B model.
