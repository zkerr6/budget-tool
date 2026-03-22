# Agent Work Log

All work on CashCompass is tracked here. Every agent (human or AI) logs what they did, what files they touched, and any context the next agent needs. This is the single source of truth for project continuity.

---

## Format

Each entry follows this structure:

```
### YYYY-MM-DD — [Agent Name]
- **Task**: What was done
- **Files**: List of files created or modified
- **Status**: completed | in-progress | blocked
- **Notes**: Context for the next agent picking this up
```

## Rules

1. **Always log before you finish.** If you touched code, you log here.
2. **Read the last 5 entries before starting work.** Understand current state.
3. **Reference the relevant feature doc.** Link to `docs/features/<name>.md`.
4. **Note breaking changes explicitly.** If you changed an interface, schema, or convention, say so.
5. **If blocked, say why and what's needed to unblock.**

---

## Log

### 2026-03-20 — Claude (Spec Phase)
- **Task**: Created project spec sheet, agents.md, feature template, and style guide scaffolding
- **Files**: `SPEC.md`, `docs/agents.md`, `docs/features/TEMPLATE.md`, `docs/STYLE_GUIDE.md`, `docs/INGESTOR_GUIDE.md`
- **Status**: completed
- **Notes**: Spec is v1.0. Next step is Phase 1 scaffolding — project structure, DB schema, abstract ingestor interface. Discover Card PDF sample still needed from user to build reference ingestor.

### 2026-03-20 — Claude Opus 4.6 (Issue #1: Project Scaffolding)
- **Task**: Full project scaffolding per SPEC.md §3.1. Created directory structure, pyproject.toml with all dependencies, all `__init__.py` files, core modules with real implementations, placeholder widget/component files, initial DB migration (001_initial.sql with full schema + seed categories), Qt stylesheet, and category_rules.json.
- **Files**:
  - `pyproject.toml` — project metadata, dependencies, dev extras, tool config
  - `main.py` — entry point, launches QApplication + MainWindow
  - `app/__init__.py`
  - `app/core/__init__.py`, `app/core/db.py` (connection + migration runner), `app/core/models.py` (all dataclasses), `app/core/categorizer.py` (rules engine), `app/core/settings.py` (JSON config), `app/core/llm_provider.py` (Ollama abstraction)
  - `app/core/migrations/001_initial.sql` — full schema from SPEC.md §4.1 + seed categories
  - `app/ingestors/__init__.py`, `app/ingestors/base.py` (AbstractIngestor + RawTransaction), `app/ingestors/registry.py` (auto-discovery)
  - `app/ui/__init__.py`, `app/ui/theme.py` (Colors, Fonts, Spacing constants), `app/ui/main_window.py` (QMainWindow with menus + status bar)
  - `app/ui/widgets/__init__.py`, `import_panel.py`, `overview_panel.py`, `chart_panel.py`, `table_panel.py`, `category_panel.py`, `habits_panel.py`, `account_panel.py` (all placeholders)
  - `app/ui/components/__init__.py`, `stat_card.py`, `filter_bar.py`, `search_bar.py` (all placeholders)
  - `app/utils/__init__.py`, `app/utils/money.py` (format_cents, cents_to_decimal), `app/utils/date_utils.py` (period math)
  - `tests/__init__.py`, `tests/core/__init__.py`, `tests/ingestors/__init__.py`, `tests/fixtures/` (dir)
  - `resources/category_rules.json`, `resources/theme.qss`, `resources/icons/` (dir)
- **Status**: completed
- **Notes**: Project installs cleanly via `pip install -e ".[dev]"`. All modules import successfully. MainWindow opens an empty dark-themed window with File/View/Help menus. DB migrations create all 6 tables + seed 11 default categories. Widget/component files are module-level docstring placeholders ready for implementation. Next steps: implement the Discover Card ingestor (needs sample PDF), build out the dock panels, wire up the import flow.

### 2026-03-20 — Claude Opus 4.6
- **Task**: Added `.gitignore` covering Python artifacts, venv, IDE files, OS files, testing/coverage, mypy cache, local DB/settings, and `.claude/`
- **Files**: `.gitignore`
- **Status**: completed
- **Notes**: Repo is ready for `git init`. No breaking changes.

### 2026-03-20 — Claude Opus 4.6 (Issue #5: Discover Card Ingestor)
- **Task**: Implemented the Discover Card credit card statement ingestor — the reference implementation for all future ingestors. Analyzed the sample PDF structure, built a text-based regex parser, wrote 15 unit tests, and created test fixtures.
- **Files**:
  - `app/ingestors/discover_card.py` — `DiscoverCardIngestor` class with text-based line-by-line regex parsing
  - `tests/ingestors/test_discover_card.py` — 15 tests covering signature, counts, amounts, dates, directions, spot-checks
  - `tests/fixtures/discover_card_page1.txt` — extracted page 1 text for signature tests
  - `docs/features/discover_card_ingestor.md` — updated status to Complete, documented technical approach
- **Status**: completed
- **Notes**:
  - Feature doc: `docs/features/discover_card_ingestor.md`
  - Parses 30 transactions (4 credits + 26 purchases) matching the Account Summary totals exactly ($731.87 purchases, -$1,624.61 credits)
  - Uses `Decimal` for amount parsing (no float), consistent with STYLE_GUIDE.md §2
  - Key design decision: text-based regex over table extraction because pdfplumber merges right-column cashback text into transaction lines, making table parsing unreliable
  - Regex is not anchored to end-of-line to tolerate this trailing text bleed
  - Year resolution handles statement periods spanning year boundaries (e.g., Dec–Jan)
  - Multi-line descriptions (e.g., GOOGLE *YOUTUBE / P1HSKGFA) handled by skipping non-matching continuation lines
  - No breaking changes. Auto-registers via the existing ingestor registry.

### 2026-03-21 — Claude Opus 4.6 (Project Audit & GitHub Issue Planning)
- **Task**: Audited full project state (16 implemented files, 10 stubs, 1 empty rules file). Created 15 GitHub labels (8 category, 3 size, 4 phase) and 45 GitHub issues covering all work needed to complete CashCompass. Issues organized in dependency order across 8 categories: Database & Data Models (#1-#3), Ingestors (#4-#15), UI & Visualization (#16-#27), Manual Testing (#28), Categorization & Rules Engine (#29-#32), LLM Setup Guides (#33-#38), Build & Distribution (#39-#41), Infrastructure (#42-#45).
- **Files**: `docs/agents.md` (this file — log entry)
- **Status**: completed
- **Notes**:
  - All issues at https://github.com/zkerr6/budget-tool/issues
  - Phase 1 (MVP): #1, #2, #4, #5, #6, #16, #17, #18, #19, #21, #27, #28, #29, #30, #42, #45
  - Phase 2 (Analytics): #3, #7-#12, #20, #22-#25, #32
  - Phase 3 (Intelligence): #13-#15, #31, #33-#38
  - Phase 4 (Polish): #26, #39-#41, #43, #44
  - Key finding: core infrastructure is solid (DB, models, categorizer, settings, LLM provider, ingestors, utils all implemented). Main gaps are all UI panels (stubs only) and the empty category_rules.json.
  - Each ingestor issue notes that a sample PDF is needed from user before work can begin.
  - Citibank issue (#5) flags investigation needed: do user's 2 Citi cards share PDF format?
  - Robinhood issue (#9) flags investigation: do IRA and taxable accounts share format?
  - Best Buy issue (#11) flags investigation: does it share Citibank format?

### 2026-03-21 — Claude Opus 4.6 (U.S. Bank Kroger Card Ingestor)
- **Task**: Implemented the U.S. Bank Kroger Rewards World Elite Mastercard credit card statement ingestor. Analyzed sample PDF structure, built text-based regex parser handling both payment credits (CR suffix) and purchase debits across multiple pages, wrote 14 unit tests, and created test fixtures + feature doc.
- **Files**:
  - `app/ingestors/usb_kroger_card.py` — `USBKrogerCardIngestor` class with text-based line-by-line regex parsing
  - `tests/ingestors/test_usb_kroger_card.py` — 14 tests covering signature, counts, amounts, dates, directions, totals, spot-checks
  - `tests/fixtures/usb_kroger_card_page1.txt` — extracted page 1 text for signature tests
  - `docs/features/usb_kroger_card_ingestor.md` — feature doc with technical approach and open questions
- **Status**: completed
- **Notes**:
  - Feature doc: `docs/features/usb_kroger_card_ingestor.md`
  - Parses 11 transactions (1 credit payment + 10 purchase debits) matching Activity Summary totals exactly ($585.18 purchases, $433.04 credits)
  - Uses `Decimal` for amount parsing (no float), consistent with STYLE_GUIDE.md §2
  - Key difference from Discover: US Bank uses "CR" suffix on credit amounts instead of negative signs, and provides both post date and trans date
  - Statement period extracted from "Open Date: / Closing Date:" header (different format than Discover's "OPEN TO CLOSE DATE:")
  - Both post_date and trans_date are captured (Discover only had trans_date)
  - No breaking changes. Auto-registers via the existing ingestor registry.
