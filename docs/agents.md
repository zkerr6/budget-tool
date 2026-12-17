# Agent Work Log

Use this log for changes, verification, and handoff context. The [implementation plan](IMPLEMENTATION_PLAN.md) owns task order and current status. Earlier GitHub planning notes are historical.

---

## Format

Each entry follows this structure:

```
### YYYY-MM-DD — [Agent Name]
- **Task**: Task ID and outcome
- **Files**: List of files created or modified
- **Status**: completed | in-progress | blocked
- **Verification**: Commands or workflow checks and their outcomes
- **Notes**: Context for the next agent picking this up
```

## Rules

Read recent entries before starting and add a handoff when finishing substantive work. Link the task and any affected feature note. Record important interface or schema changes and outstanding acceptance checks. Keep statement contents and account identifiers out of new entries.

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
  - Parses 30 transactions (4 credits + 26 purchases) matching the Account Summary totals exactly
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
  - Parses 11 transactions (1 credit payment + 10 purchase debits) matching Activity Summary totals exactly
  - Uses `Decimal` for amount parsing (no float), consistent with STYLE_GUIDE.md §2
  - Key difference from Discover: US Bank uses "CR" suffix on credit amounts instead of negative signs, and provides both post date and trans date
  - Statement period extracted from "Open Date: / Closing Date:" header (different format than Discover's "OPEN TO CLOSE DATE:")
  - Both post_date and trans_date are captured (Discover only had trans_date)
  - No breaking changes. Auto-registers via the existing ingestor registry.

### 2026-12-13 — Codex (Architecture and Personal Finance Review)
- **Task**: Reviewed the import pipeline, ledger, and dashboard against the goal of understanding spending and saving.
- **Files**: `docs/agents.md`
- **Status**: completed
- **Notes**: All 29 parser tests passed. A desktop smoke test confirmed that the window opens with no dashboard panels. Synthetic checks reproduced a year inference error in the [U.S. Bank parser](features/usb_kroger_card_ingestor.md) and a partially applied migration when recording migration history fails. The recommended first release connects a reconciled checking and card import to a spending and income dashboard with transaction drill-down. No application code changed.

### 2026-12-13 — Codex (Implementation Planning)
- **Task**: Reworked the product spec, contributor instructions, and parser notes around a six-task first release.
- **Files**: `SPEC.md`, `AGENTS.md`, `CLAUDE.md`, `docs/IMPLEMENTATION_PLAN.md`, `docs/STYLE_GUIDE.md`, `docs/INGESTOR_GUIDE.md`, `docs/features/`, `docs/agents.md`
- **Status**: completed
- **Verification**: Checked the documentation links and task dependencies and reran the 29 existing parser tests.
- **Notes**: [CC-01](IMPLEMENTATION_PLAN.md#cc-01--ledger-and-atomic-migrations) is ready. Existing parser code and fixtures are unchanged. The first-release plan keeps a desktop installer, additional institutions, and AI inside the app outside the critical path.

### 2026-12-13 — Codex (Remaining Source Planning)
- **Task**: Added a source backlog and sample preparation instructions for checking and savings, Citi and Best Buy, paystubs, and brokerage exports.
- **Files**: `SPEC.md`, `docs/IMPLEMENTATION_PLAN.md`, `docs/INGESTOR_GUIDE.md`, `docs/agents.md`
- **Status**: completed
- **Notes**: A masked PDF is a layout reference. The local redactor produces image-only PDFs, so automated parser tests still need synthetic PDFs with a text layer. Sample preparation can proceed alongside the first implementation tasks.

### 2026-12-13 — Codex (CC-01)

- Completed [CC-01](IMPLEMENTATION_PLAN.md#cc-01--ledger-and-atomic-migrations) locally. Changes await review.
- Updated `app/core/db.py` and `app/core/models.py`. Added `app/core/migrations/002_ledger.sql`, `app/core/ledger.py`, `tests/core/test_migrations.py` and `tests/core/test_ledger.py`.
- Verified fresh and repeat startup, the 001 upgrade, rollback after SQL and history failures, distinct identical purchases, account-scoped retries, multiple sources, override preservation, transfer constraints and atomic batch writes. All 20 core tests used synthetic data and temporary databases. All 29 existing parser tests passed unchanged. The full suite passed all 49 tests.
- Legacy category assignments are protected because 001 did not record who assigned them. Legacy coverage stays unknown. CC-02 supplies a file digest, validated coverage and reviewed rows. Set `SourceObservation.transaction_id` only for a resolved match. A retry returns the original import ID with `created=False`. Desktop import and parser changes remain in CC-02.
- Black passed per file after the multi-file invocation stalled. isort and mypy passed on all five Python files. No CC-01 checks remain outstanding.

Verification commands run from the repository root

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/core
.\.venv\Scripts\python.exe -m pytest -q tests/ingestors --tb=no
.\.venv\Scripts\python.exe -m pytest -q --tb=no
$files = 'app/core/db.py','app/core/ledger.py','app/core/models.py','tests/core/test_ledger.py','tests/core/test_migrations.py'; foreach ($file in $files) { .\.venv\Scripts\python.exe -m black --check $file; if ($LASTEXITCODE) { exit $LASTEXITCODE } }
.\.venv\Scripts\python.exe -m isort --profile black --check-only app/core/db.py app/core/ledger.py app/core/models.py tests/core/test_ledger.py tests/core/test_migrations.py
.\.venv\Scripts\python.exe -m mypy app/core/db.py app/core/ledger.py app/core/models.py tests/core/test_ledger.py tests/core/test_migrations.py
```

### 2026-12-13 — Codex (CC-02)

- Completed [CC-02](IMPLEMENTATION_PLAN.md#cc-02--card-import-through-the-app) locally, awaiting review. Wired `main.py`, `app/ui/main_window.py` and the import and table widgets to `app/core/imports.py`. Updated `db.py` and `ledger.py` for disposable data directories and atomic approval with account creation. Extended the registry and both adapters in `app/ingestors/`. Updated the adapter guide and feature notes.
- Replaced the four parser sample files with reproducible synthetic equivalents from `tests/card_pdf.py`. All 29 existing parser tests and 20 prior core tests passed. The 34 new core tests cover both layouts, printed controls, provenance, invalid input, retries, stale previews, explicit overlap decisions, identical purchases, rollback, December/January, leap day and embedded amounts.
- `tests/test_card_desktop.py` ran `main.py` in two offscreen Qt processes with a temporary `CASHCOMPASS_DATA_DIR`. The File menu, format selection, malformed and image-only warnings, mismatch block, worker thread, forced write failure, retry and both commits passed. Restart showed two imports and five read-only rows. Reimport added nothing. Resolving an overlapping file added three links and no ledger rows. Initial automation timed out at the file picker. Scheduling the action separately and entering the path in Qt's filename field fixed the test.
- All 84 tests passed. Black, isort and mypy passed on 15 files after fixing test annotations and optional table-item checks. `git diff --check` passed with line-ending warnings only.
- No CC-02 acceptance check remains pending for the synthetic layouts. Native Windows dialogs and real statements were not tested. Kroger posting delays over 31 days are rejected. Provider references are evidence only. Possible matches use account, transaction date and signed amount. No later task was started.

Commands run from `budget-tool` in PowerShell

```powershell
.\.venv\Scripts\python.exe -c "from pathlib import Path; from tests.card_pdf import write_parser_samples; write_parser_samples(Path('tests/fixtures'))"
.\.venv\Scripts\python.exe -m pytest -q tests/core/test_card_import.py --tb=short
.\.venv\Scripts\python.exe -m pytest -q tests/test_card_desktop.py --tb=short
.\.venv\Scripts\python.exe -m pytest -q tests/core/test_ledger.py tests/core/test_migrations.py tests/ingestors --tb=short
.\.venv\Scripts\python.exe -m pytest -q --tb=short
$files = 'main.py app/core/db.py app/core/ledger.py app/core/imports.py app/ingestors/base.py app/ingestors/card.py app/ingestors/discover_card.py app/ingestors/usb_kroger_card.py app/ingestors/registry.py app/ui/main_window.py app/ui/widgets/import_panel.py app/ui/widgets/table_panel.py tests/card_pdf.py tests/core/test_card_import.py tests/test_card_desktop.py'.Split(' '); foreach ($file in $files) { .\.venv\Scripts\python.exe -m black --check $file; if ($LASTEXITCODE) { exit $LASTEXITCODE } }; .\.venv\Scripts\python.exe -m isort --profile black --check-only $files; if ($LASTEXITCODE) { exit $LASTEXITCODE }; .\.venv\Scripts\python.exe -m mypy $files
git diff --check
```

### 2026-12-13 — Codex (CC-03)

- Implemented [CC-03](IMPLEMENTATION_PLAN.md#cc-03--checking-csv-and-account-coverage) locally, awaiting review. Added `app/ingestors/checking_csv.py` and `app/ui/widgets/csv_mapping.py`. Extended `app/core/imports.py`, `app/ui/main_window.py` and the import and table widgets. The [CSV feature note](features/checking_csv.md) describes the supported layout. No schema change.
- All 45 core checks passed on temporary databases and synthetic data. Verified signed and split amounts, original records and references, explicit confirmation, failed validation, rollback, account-scoped retries, repeated rows, overlap decisions, interval merging and gaps. The first run passed 43 of 44 checks because the synthetic approved card batch lacked required parser metadata. Corrected the fixture, reran successfully and added the rollback check.
- The desktop test passed in two offscreen Qt processes running `main.py` with a disposable `CASHCOMPASS_DATA_DIR`. Verified the File menu, coverage error and correction, background validation, confirmation reset, payroll, expense and card payment signs and sources, split columns, a visible gap and duplicate blocking after restart.
- All 84 prior tests passed separately. The full suite passed all 130 tests. Black, isort and mypy passed on eight Python files. No synthetic acceptance checks remain pending. Native Windows dialogs and real exports were not tested. Missing dates are shown only between known intervals. Economic types remain unresolved for CC-04.

Commands run from `budget-tool` in PowerShell

```powershell
.\.venv\Scripts\python.exe -m mypy app/core/imports.py app/ingestors/checking_csv.py app/ui/main_window.py app/ui/widgets/csv_mapping.py app/ui/widgets/import_panel.py app/ui/widgets/table_panel.py; .\.venv\Scripts\python.exe -m pytest -q tests/test_card_desktop.py --tb=short
$files = 'app/core/imports.py app/ingestors/checking_csv.py app/ui/main_window.py app/ui/widgets/csv_mapping.py app/ui/widgets/import_panel.py app/ui/widgets/table_panel.py tests/core/test_checking_csv.py tests/test_checking_desktop.py'.Split(' '); .\.venv\Scripts\python.exe -m isort --profile black $files; foreach ($file in $files) { .\.venv\Scripts\python.exe -m black $file; if ($LASTEXITCODE) { exit $LASTEXITCODE } }
.\.venv\Scripts\python.exe -m pytest -q tests/core/test_checking_csv.py --tb=short
.\.venv\Scripts\python.exe -m pytest -q tests/test_checking_desktop.py --tb=short
.\.venv\Scripts\python.exe -m pytest -q tests/core/test_card_import.py tests/core/test_ledger.py tests/core/test_migrations.py tests/ingestors tests/test_card_desktop.py --tb=short
.\.venv\Scripts\python.exe -m pytest -q --tb=short
$files = 'app/core/imports.py app/ingestors/checking_csv.py app/ui/main_window.py app/ui/widgets/csv_mapping.py app/ui/widgets/import_panel.py app/ui/widgets/table_panel.py tests/core/test_checking_csv.py tests/test_checking_desktop.py'.Split(' '); foreach ($file in $files) { .\.venv\Scripts\python.exe -m black --check $file; if ($LASTEXITCODE) { exit $LASTEXITCODE } }; .\.venv\Scripts\python.exe -m isort --profile black --check-only $files; if ($LASTEXITCODE) { exit $LASTEXITCODE }; .\.venv\Scripts\python.exe -m mypy $files
git diff --check
```

### 2026-12-13 — Codex (CC-01 through CC-03 review)

- Reviewed the current working tree and updated `AGENTS.md`, `SPEC.md`, the [implementation plan](IMPLEMENTATION_PLAN.md), [adapter guide](INGESTOR_GUIDE.md), [Discover](features/discover_card_ingestor.md) and [Kroger](features/usb_kroger_card_ingestor.md) notes and this log. The review is complete. Implementation of the new tasks remains open.
- Ran `.\.venv\Scripts\python.exe -m pytest -q --tb=short`. All 130 tests passed, including both offscreen desktop workflows. An in-memory import of both current synthetic PDF fixtures produced 41 transactions, two coverage ranges and two recognized retries.
- A read-only compatibility check against the earlier PDF layouts failed in both summary parsers. A separate synthetic Discover variant dropped an undated service charge while reporting matching controls. [CC-02A](IMPLEMENTATION_PLAN.md#cc-02a--card-layout-regressions) captures the reproduction and proposed checks. CC-04 can proceed independently.
- All three local redacted references reached the image-only error in `stage_pdf`. Local recognition of layout labels informed the [source backlog](IMPLEMENTATION_PLAN.md#remaining-ingestors). The references remain outside the test suite. Native dialogs and live bank exports remain unverified.

### 2026-12-14 — Codex (CC-02A)

- Reproduced both earlier summary failures in memory before editing. The undated synthetic fee also reproduced the false three-row reconciliation. All five initial synthetic regressions failed before the fix.
- Updated `app/ingestors/base.py`, `card.py` and both card adapters (v3) for summary columns, compact and repeated headings, subtotals, service charges and a one-day purchase lookback on Discover. Added positioned samples in `tests/card_pdf.py`, core checks in `tests/core/test_card_layouts.py` and offscreen workflows in `tests/test_card_desktop.py`.
- Privately read the two prior examples via subprocess into memory and supplied their bytes to `stage_pdf`. Separately compared positioned PDF words, dates, signed activity, coverage, section sums and balance arithmetic. Discover 30 rows and Kroger 11 rows matched. Checkouts missing those blobs can run all synthetic checks independently.
- All 143 tests passed. Qt ran `main.py` on disposable databases for both layout variants, including fee rejection and preview, commit, retry and restart. Native Windows dialogs were not exercised. See the [manual trial](IMPLEMENTATION_PLAN.md#manual-cc-02a-check). No staging or commits.

Commands from `budget-tool` in PowerShell

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/core/test_card_layouts.py --tb=line
.\.venv\Scripts\python.exe -m pytest -q tests/core/test_card_layouts.py tests/test_card_desktop.py --tb=short
.\.venv\Scripts\python.exe -m pytest -q --tb=short
$files = 'app/ingestors/base.py app/ingestors/card.py app/ingestors/discover_card.py app/ingestors/usb_kroger_card.py tests/card_pdf.py tests/core/test_card_layouts.py tests/test_card_desktop.py'.Split(' ')
.\.venv\Scripts\python.exe -m isort --profile black --check-only $files
foreach ($file in $files) { .\.venv\Scripts\python.exe -m black --check $file }
.\.venv\Scripts\python.exe -m mypy $files
git diff --check
```

### 2026-12-14 — Codex (CC-04)

- Added local suggestions, independent ledger overrides and atomic transfer decisions in `app/core/classification.py`. The ledger applies suggestions during import. Startup includes historical rows. The Review tab in `app/ui/widgets/review_panel.py` also opens from Transactions.
- Transfer suggestions require compatible accounts, opposite amounts within five calendar days and evidence of a transfer. Every link requires confirmation. Unlinking preserves both types unless edited. Refunds can inherit a single agreed category for that merchant on the same account. Conflicting purchase categories need review.
- 148 tests passed on disposable data. Both card workflows ran `main.py` offscreen, edited merchant and type, restarted, linked a second observation and verified the edits. Core tests cover prior rows, rules, ambiguous matches, manual categories and rollback during relinking. Native Windows dialogs and real statements were not tested. Black, isort and mypy passed on 11 files. The multi-file Black command stalled and was stopped, then rerun per file.

Verification from `budget-tool` in PowerShell

```powershell
$files = 'app/core/classification.py app/core/categorizer.py app/core/imports.py app/core/ledger.py app/ui/main_window.py app/ui/widgets/review_panel.py tests/core/test_classification.py tests/core/test_card_import.py tests/core/test_checking_csv.py tests/core/test_ledger.py tests/test_card_desktop.py'.Split(' ')
./.venv/Scripts/python.exe -m isort --profile black --check-only $files
foreach ($file in $files) { ./.venv/Scripts/python.exe -m black --check $file }
./.venv/Scripts/python.exe -m mypy $files
./.venv/Scripts/python.exe -m pytest -q --tb=short
```

### 2026-12-14 — Codex (CC-06)

- [Windows steps and format limits](../README.md), sample generator in `tests/reference_month.py`, and a shared SQLite snapshot command in `app/core/backup.py`. CC-05 was pending. Added the all-account report in `app/core/reporting.py` and wired Overview to the existing transaction table and review dialog. Remaining dashboard work is in the plan.
- Windows Python 3.12.4, fresh source copy and venv, **152 passed in 14.15s**. Used current tracked and untracked source because HEAD lacks prior features. Excluded private reference PDFs. Sandbox DNS initially blocked pip. Retrying the same install with network access succeeded. No native Windows dialogs, real statements or installer tested.
- `tests/test_first_use.py` generated February 2024 files and drove `main.py` offscreen. Card alone showed $150 and unavailable surplus. CSV ending Feb 19 rejected row 3 without a new batch. Feb 29 succeeded. Two imports, five rows, two covered accounts, one confirmed transfer. Income detail had payroll only. Spending detail showed $200 and −$50. Totals were $150 spending, $3,000 income, $2,850 surplus and 95.00%. Saved Trial Market and Shopping from detail. Extending through March 1 or withdrawing checking coverage alone blocked surplus and rate while retaining spending.
- Backup and restore ran as separate CLI processes into a distinct new directory. Integrity and foreign keys passed. Full SQLite dumps matched before and after restored startup and both duplicate retries, including five observations, transfer link and both overrides. WAL test included committed changes and excluded pending work. Existing destinations, invalid and missing sources were refused.

PowerShell from `budget-tool` for focused checks (four passed, formatting and types clean)

```powershell
$files = 'app/core/backup.py app/core/reporting.py app/ui/main_window.py app/ui/widgets/overview_panel.py app/ui/widgets/table_panel.py tests/core/test_backup.py tests/reference_month.py tests/test_first_use.py'.Split(' ')
.\.venv\Scripts\python.exe -m isort --profile black --check-only $files
foreach ($file in $files) { .\.venv\Scripts\python.exe -m black --check $file }
.\.venv\Scripts\python.exe -m mypy $files
.\.venv\Scripts\python.exe -m pytest -q tests/core/test_backup.py tests/test_first_use.py --tb=short
```

Clean environment and full suite from `budget-tool`. The same copy command refreshed the source after edits. The suite invokes the [documented commands](../README.md) with temporary paths and runs the entry point via `runpy`.

```powershell
if(Test-Path '..\cc06-clean-7e52'){throw 'exists'}
$trial = '..\cc06-clean-7e52'
git ls-files --cached --others --exclude-standard | Where-Object { $_ -notlike '*Redacted*' } | ForEach-Object { $dest = Join-Path $trial $_; New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null; Copy-Item -LiteralPath $_ -Destination $dest }
Set-Location $trial
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]" --disable-pip-version-check
.\.venv\Scripts\python.exe -m pytest -q --tb=short
```

### 2026-12-14 — Codex (Windows launcher)

- Added `CashCompass.cmd` and documented it in [README.md](../README.md). It runs the existing entry point with the project virtual environment.
- Launched the command file from the parent folder with offscreen Qt and a disposable data directory. Verified the CashCompass window, Overview tab and database creation. All 152 tests passed with `.\.venv\Scripts\python.exe -m pytest -q --tb=short`.

### 2026-12-14 — Codex (CC-02A Discover summary follow-up)

- Updated `app/ingestors/card.py`, `app/ingestors/discover_card.py`, `tests/core/test_card_layouts.py`, the [Discover notes](features/discover_card_ingestor.md) and [plan](IMPLEMENTATION_PLAN.md). Version 4 uses adjacent panel headings when the paired balance labels are unavailable. Summary errors include known field names only.
- Two new synthetic cases reproduced the page 1, line 8 failure before the fix. The new layout passed the offscreen import, restart and retry workflow. Malformed amounts and nonzero cash advances still block staging. Both earlier fixture layouts reconciled. All 154 tests passed with `.\.venv\Scripts\python.exe -m pytest -q --tb=short`. Black, isort and mypy passed on the touched Python files.
- The user's originals stayed private. The precise Discover layout remains unverified. Citi Custom Cash is an open ING-05 layout.

### 2026-12-14 — Codex (CC-02A Discover Transactions summary)

- Inspected the printed labels and columns on the user's redacted image-only reference. The summary calls purchases `Transactions` while the detail table calls them `Purchases`. A populated synthetic text PDF reproduced the page 1, line 8 failure. Discover v5 recognizes that amount as a purchase control and continues to validate credits, fees, interest and balances independently. Kroger v4 retains its own control labels.
- Updated `app/ingestors/base.py`, `card.py`, both card adapters and `app/core/imports.py`. The parser separates the summary panel, aligns slightly displaced text and reports only safe field context and the parser version on failure. Added paired cases to `tests/card_pdf.py`, `tests/core/test_card_layouts.py` and `tests/test_card_desktop.py`. Updated the [adapter guide](INGESTOR_GUIDE.md), both card feature notes and the [plan](IMPLEMENTATION_PLAN.md).
- All 170 tests passed with `.\.venv\Scripts\python.exe -m pytest -q --tb=short`, including offscreen desktop import, restart, duplicate detection and safe errors. Black, isort and mypy passed for the eight touched Python files. The two earlier in-memory references still reconcile with identical activity before and after adding synthetic identifying text (Discover 30 rows, Kroger 11 rows).
- The original text PDF stayed private. The new Discover layout has synthetic desktop verification only. The user can compare the original locally in preview. No redacted file or extracted statement data was added to the repository.

### 2026-12-14 — Codex (CC-02A Discover purchase dates)

- Reproduced the version 5 page 3, line 20 error with a synthetic purchase two days before the cycle opened. Discover v6 in `app/ingestors/discover_card.py` and `card.py` limits purchase date inference to 31 days before opening through closing. Other sections retain the printed period. The preview in `app/ui/widgets/import_panel.py` shows earlier activity without changing coverage or inventing a posting date.
- Used local Windows text recognition on narrow columns of the supplied redacted reference in memory for independent checks. Both period labels agreed. The purchases, credit, fee, interest and balance checks matched. A shifted calendar simulation with fake amounts preserved all 41 relative transaction dates. This verification added no OCR to CashCompass. The original text PDF remains unverified. Both older in-memory layouts still reconcile.
- Added regression coverage in `tests/core/test_card_layouts.py`, `tests/core/test_card_import.py` and `tests/test_card_desktop.py`. Checked year rollover, invalid dates, cutoff dates, adjacent-cycle duplicate review, preserved dates and coverage after restart, and repeat import. All 178 tests passed with `.\.venv\Scripts\python.exe -m pytest -q --tb=short`. Black, isort and mypy passed on all six touched Python files. Updated the [plan](IMPLEMENTATION_PLAN.md), [ingestor guide](INGESTOR_GUIDE.md) and [Discover notes](features/discover_card_ingestor.md).

### 2026-12-14 — Codex (CC-04 and CC-05)

- The user confirmed a successful Discover import. A read-only, counts-only assessment showed that Review displayed the exceptions. No changes were made to the user's ledger during development. Added automatic merchant and service recognition in `app/core/classification.py`, four categories in `003_spending_categories.sql`, and consistent same-account merchant corrections for missing categories. Existing startup and import hooks apply the suggestions. Category accuracy still needs user judgment.
- Added account and date selection, category and merchant filters, text search, signed time and ranking charts, filtered totals, earlier-period comparison and direct corrections in `reporting.py`, `overview_panel.py`, `charts.py`, `review_panel.py`, `main_window.py` and `theme.py`. Updated the spec, Windows guide, Discover notes and plan. Brokerage tracking is optional and deferred.
- Used only synthetic data and disposable databases for writes and offscreen UI verification. Exercised a version 002 upgrade, refresh, correction persistence, coverage gates, negative refunds, chart clicks, search, account filtering and edit refresh. Checked the window at 1024 × 680 and larger. All 190 tests passed with `.\.venv\Scripts\python.exe -m pytest -q --tb=short`. Black, isort and mypy passed on the eleven changed Python files. Native interaction on the user's updated ledger is unverified.

### 2026-12-16 — Codex (ING-06 paystub ingestion)

- Inspected the single-page, image-only TriNet reference for structure and arithmetic. Added `app/ingestors/trinet.py`, payroll models, `004_payroll.sql`, `app/core/payroll.py`, adapter-declared controls and account types, payroll approval and mixed history. The [Payroll tab](../app/ui/widgets/payroll_panel.py) uses printed YTD snapshots and explicit checking links. The matching rule leaves ledger classifications and account coverage intact.
- Built paired PDFs locally in `tests/payroll_pdf.py`. Verified both import orders, split and ambiguous deposits, controls, corrections, retries and rollback. The offscreen main.py test drove the PDF and CSV file picker, mapping, approval, charts, matching and restart in temporary directories. Inspected the synthetic preview and Payroll at 1024 × 680. Fixed a mixed-ID Qt sorting failure and an hours column leaking into earnings labels during testing.
- Ran `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/core/test_payroll.py tests/test_payroll_desktop.py` (23 passed) and `.\.venv\Scripts\python.exe -m pytest -q --tb=short` (213 passed, including cards, CSV and backup). Used offscreen Qt and disposable CASHCOMPASS_DATA_DIR. Black, isort (UTF-8 mode) and mypy passed on 17 Python files.
- Updated the [plan](IMPLEMENTATION_PLAN.md), spec, adapter guide, [Windows trial](../README.md#try-payroll-in-isolation) and [feature notes](features/trinet_payroll.md). Original text export and native Windows interaction remain unverified. No personal ledger or unredacted document was accessed. Private reference PDFs are ignored by Git.

### 2026-12-16 — Codex (ING-06 TriNet v2)

- Reproduced the reported v1 page 1, line 69 ambiguity using a selectable synthetic footer and staggered panel rows in tests/payroll_pdf.py. The original PDF stayed private, so its precise cause remains unverified.
- Updated app/ingestors/trinet.py to separate contact text beneath completed tables, adjacent descriptions and split decimal tokens. Competing values and unexpected monetary rows still block import. Diagnostics show section, column and counts without exposing source values. Updated the README, plan and feature notes.
- Ran .\.venv\Scripts\python.exe -m pytest -q --tb=short with disposable data and offscreen Qt. All 216 tests passed, including the new footer fixture through main.py, restart and retry. Black, isort and mypy passed on the five changed Python files. Awaiting a local original retry with v2.

### 2026-12-16 — Codex (ING-06 TriNet v3)

- Reproduced the reported v2 page 1, line 70 error with synthetic dotted phone numbers. Also found that split decimal fees, whole-dollar bonuses and a repeated deposit heading could escape v2 checks. Updated app/ingestors/trinet.py to check full-width trailing content, recognize contact numbers and reject extra financial activity. The private original remains unverified.
- Expanded tests/payroll_pdf.py, tests/core/test_payroll.py and tests/test_payroll_desktop.py. Covered footer placement, phone formats, staggered and shared rows, multiple pages, unaltered financial results, mixed contact/financial lines, blocked approval, import, linking and restart. Reviewed a rendered synthetic fixture. Updated the guide, feature notes and plan.
- Ran .\.venv\Scripts\python.exe -m pytest -q --tb=short with offscreen Qt and disposable storage. All 291 tests passed, including 101 payroll cases. Black, isort and mypy passed on the five checked Python files. No private statement or personal database was opened.

### 2026-12-16 — Codex (ING-06 TriNet v4)

- User confirmed the original v3 import. A second same-period check showed an isolated YTD federal taxable gross mismatch. Added a narrowly scoped starred-benefit calculation in app/ingestors/trinet.py, control notes in app/core/models.py and wider preview columns with mismatches first in app/ui/widgets/import_panel.py. Updated the plan, guide and feature notes. The supplemental interpretation still requires a local retry.
- Added synthetic paired same-date checks, both import orders, duplicate and one-cent failure cases and desktop preview, commit and restart tests. All 302 tests passed with .\.venv\Scripts\python.exe -m pytest -q --tb=short using disposable data and offscreen Qt. Black, isort and mypy passed on six touched Python files. No original PDF or personal ledger was accessed.

### 2026-12-16 — Codex (CC-04 merchant notes)

- Recorded two [merchant grouping issues](KNOWN_ISSUES.md#merchant-names-across-locations).

### 2026-12-16 — Codex (Sample document housekeeping)

- Recorded the [sample document follow-up](KNOWN_ISSUES.md#redacted-sample-documents). Moved all three notes out of the implementation plan and checked the links. Documentation only.

### 2026-12-16 — Codex (ING-09 and ING-10 planning)

- Proposed an [offline ingestor creator MVP and optional LoRA evaluation](IMPLEMENTATION_PLAN.md#custom-ingestor-creator). Documented profile reuse, synthetic evaluation and approval checks. Planning only. No model or application changes, benchmarks or application tests.

### 2026-12-16 — Codex (ING-09 provider boundary)

- Updated [ING-09](IMPLEMENTATION_PLAN.md#ing-09--offline-ingestor-creator-mvp) to separate profile generation from the Ollama client and leave runtime sharing open for future query or categorization features. Checked provider references and the original project notes. Documentation only, no application tests run.

### 2026-12-16 — Codex (CI-01 Windows testing and delivery)

- Confirmed Actions is enabled with zero workflows. Prepared `.github/workflows/ci.yml`, `pyproject.toml`, fixture verification, `main.py` smoke mode, `tests/test_bundle.py` and `tools/build_windows.py`. Applied Black to four existing files. See the [commands](CI.md#reproduce-the-checks) and [plan](IMPLEMENTATION_PLAN.md).
- Used the existing Python 3.12.4 environment, temporary data and offscreen Qt. The dependency and fixture checks, Black, isort and mypy passed. Ran `.\.venv\Scripts\python.exe -m pytest -q --tb=short --cov --cov-report=term:skip-covered` with 304 passed and 91.99% combined line and branch coverage across app. Parsed the workflow YAML locally and verified the three action commit IDs.
- Installed PyInstaller and PyYAML under ignored `build/ci-tools` for local verification. With that directory on PYTHONPATH, `.\.venv\Scripts\python.exe -m tools.build_windows` passed after excluding unused export dependencies. The extracted executable initialized SQLite in memory and reconciled the three generated PDF layouts. All four migrations shipped. No hosted run, clean-machine check, signing, commit, push or publication. Review older public fixtures separately before sharing releases.

### 2026-12-16 — Codex (CI-02 repository cleanup and merge checks)

- Moved local examples into ignored storage and removed static fixtures. The ingestor tests now create synthetic inputs using `tests/ingestors/conftest.py`. Verified the ignored directory and former fixture path have zero entries in the Git index. Added regression checks for tracked documents and databases.
- Split the [workflow](CI.md) into four required checks. Added a one-cent mismatch to the packaged executable check. On Python 3.12.4, the documented static checks and `python -m pytest -q --strict-config --strict-markers --tb=short --cov --cov-report=term:skip-covered` passed with 311 tests and 91.99% coverage. Ran `python -m tools.build_windows` with the isolated packaging tools and verified the extracted ZIP. Clean-PC and native dialog testing remain open.
