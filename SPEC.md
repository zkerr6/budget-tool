# CashCompass product and engineering specification

CashCompass is an offline Windows desktop app for understanding personal spending and saving. The first release should let you import checking and card activity, see the month's totals, and open the transactions that explain each number.

## Current baseline

The Windows app opens a local SQLite ledger. **Import statement** previews supported text PDFs and mapped USD checking CSVs, lets the user review overlap, and saves an approved batch atomically. The Transactions, Import history and Account coverage tabs show the saved results. The Review tab separates unresolved types, uncategorized spend and possible transfers. Double-click a transaction to edit its type, category or merchant, or confirm a transfer. Overview shows account and date totals, interactive spending and income charts, and searchable transaction detail. See the [Windows guide](README.md) for first use and SQLite backup and restore.

The synthetic Discover and U.S. Bank Kroger layouts pass the desktop tests. Both earlier layouts also reconciled in a private in-memory staging check. See [CC-02A](docs/IMPLEMENTATION_PLAN.md#cc-02a--card-layout-regressions) for the reproduction and release criteria. The [implementation plan](docs/IMPLEMENTATION_PLAN.md) tracks verification by source.

## Release scope

- Import supported text-based Discover and U.S. Bank Kroger PDFs and a user-mapped USD checking CSV. Map an ISO or explicitly selected date format, description, and a signed amount or separate debit and credit columns. Preview the sign convention, assigned account, and declared coverage before committing.
- Review each import, resolve blockers before saving, and see import history and row provenance. Surface duplicate files, ambiguous overlap, and missing coverage.
- Review transaction types, edit categories, and browse a shared spending view by period, account, category, and merchant. Provide an explicit Uncategorized bucket and a separate queue for unresolved economic types.
- Show spending, take-home income, tracked surplus and surplus rate when supported by the data. Provide a transaction drill-down and a local backup and restore path.
- Extend source support using the [ingestor backlog](docs/IMPLEMENTATION_PLAN.md#remaining-ingestors). The dashboard can use existing checking deposits for income before a paystub is available. Keep OCR, bank APIs, investment performance, multi-currency, splits, budgeting, cloud services, Ollama, and customizable dock layouts outside the first release.

## Ledger and transaction types

Store USD amounts as signed integer cents. Preserve the source description and reference when available. Normalize signs to positive for checking outflows and card charges and negative for checking inflows and card credits. Keep transaction date and optional posting date. Use the transaction date for reporting and the source's posting date when reconciling a posted statement.

Keep economic type separate from amount sign, category, and normalized merchant. Transaction types for the first release are expense, income, refund or expense reimbursement, internal transfer (including card payments), and unresolved. Budget spending includes fees and interest charged. Merchant refunds and expense reimbursements reduce spending on the date the credit occurred. Use the original expense's category and merchant if linked or allow a manual assignment. Allow negative net totals in a refund-heavy period.

Keep both legs of a card payment or internal transfer available for inspection. Known internal transfers stay out of income and spending even if only one leg has been imported. Suggest links using compatible account types, opposite amounts, dates, and source evidence. Ambiguous candidates require review. A category assignment alone does not change a transaction's economic type. Keep user decisions across refreshes and repeat imports.

Suggest categories locally on import and refresh earlier imports on startup. Preserve field-level user overrides, explicit rules and original descriptions. For an otherwise unrecognized merchant, reuse a consistent manually selected purchase category within the same account. Leave conflicting or unknown suggestions for review. Show how many transactions are in the selected review queue and how many expenses and refunds have a category.

## Import and persistence

Keep format detection and extraction in source adapters, normalization and review in application services, persistence in SQLite, and display in Qt. The import service should be usable without Qt.

1. Choose a file and account. Show multiple matches or an unsupported-file reason when detection cannot identify a single supported format. Permit a supported manual choice for ambiguous detection. Present image-only PDFs as an unsupported format.
2. Extract and stage rows with period, parser or CSV mapping version, and source page or row locator. Record expected and extracted totals where the source provides them. Keep distinct outcomes for reconciled statements, structurally validated CSVs with user-confirmed coverage, and failed validation.
3. Preview row counts, totals, warnings, candidate overlaps, and the destination account. For supported PDFs, block commit on a reconciliation mismatch or unreadable transaction data. For CSVs without control totals, require all mapped rows to validate and the user to confirm the coverage window before committing.
4. Save the batch, row provenance, and ledger writes in one SQLite transaction. A retry of the same file for the same account must leave the ledger unchanged. Preserve multiple genuine identical rows. Across files, reuse a provider reference only when it is known to uniquely identify a transaction within that account. Otherwise surface ambiguous matches for a decision. If a ledger row is observed in multiple files, keep all source links.
5. Persist account, coverage range and validation state per batch. Use a user-selected account identity independent of display name. Advance the schema through atomic, numbered migrations that preserve existing records and category edits. Legacy rows with missing provenance remain visible with an unknown source or coverage state.

Statement CSV dates describe declared coverage, which can extend past the first and last activity. Never infer missing days or full coverage from transaction counts. Keep raw statement data on the local machine. Use synthetic data in tests, issue reports, and agent prompts. Avoid logging account identifiers, file paths, raw rows, or amounts.

### Additional source formats

Each supported layout must define its compatible accounts, required reconciliation checks and coverage meaning. A bank PDF and checking CSV can describe the same account. Reuse its identity and count each ledger row once across all linked observations. If one statement lists multiple accounts, let the user select the section and verify its balance independently before granting that account coverage. Show which sections were excluded.

Paystubs can explain one or more deposits. They add no checking coverage or second paycheck. Brokerage trades, valuation changes, cash sweeps and holdings summaries stay outside spending and earned income. Distinguish confirmed transfers between owned accounts from interest, expenses and refunds. See the [adapter guide](docs/INGESTOR_GUIDE.md) for the implementation boundary.

## Payroll

Import one supported TriNet earnings statement through Import Statement. Require the [layout controls](docs/features/trinet_payroll.md) for current and YTD amounts before approval. Preserve paycheck detail and controls separately from transactions and display payroll history without account coverage. Payroll uses inclusive check dates and an optional individual pay period. Display current earnings, employee costs, employer benefits, retirement and net. Use the latest selected printed YTD snapshot. Absent optional values are unavailable.

Review checking candidates for each deposit allocation in either import order. Require explicit confirmation and enforce one-to-one links. Keep unmatched allocations available. A link creates no ledger entries and never changes classifications. Overview continues to count classified bank income only.

## Dashboard and drill-down

Default to all accounts selected for reporting and the current month through today. Provide previous month and custom inclusive date ranges. Show the included accounts, how far each is covered, and gaps or unresolved items that may affect totals. Scope every result to the accounts and dates shown. When a period is partially covered, label available sums as recorded activity.

| Metric | Definition and availability |
| --- | --- |
| Net spending | Recorded expenses less refunded or reimbursed expenses. Card-only results are labeled as card spending. |
| Take-home income | Recorded take-home pay and other confirmed income. Exclude transfers and expense reimbursements. With no included checking account, show unavailable in the first release. |
| Tracked surplus | Take-home income minus net spending. Show only when the selected account set includes checking, has coverage across the selected dates, and no unresolved transaction type could affect the result. |
| Surplus rate | Tracked surplus divided by take-home income when surplus is available and the denominator is positive. |
| Savings transfers | Confirmed transfers into accounts marked as savings, shown separately if available. |

Let the user manage the accounts included in reporting. Coverage requires continuous reconciled PDF or confirmed CSV intervals for every selected account. An account subset describes only that subset. A category or merchant drill-down filters spending detail and leaves headline income and surplus under the global account and date scope. A zero represents a covered scope with no qualifying activity. Show unavailable when the evidence cannot support a metric.

Use the same reporting definitions for headline totals, category and merchant rankings, and the contributing rows. Display date, amount, raw description, merchant, category, type, account, and linked source in the detail view. Show gross spending, refund total, and net spending in the breakdown. Use normalized merchant as a separate field so one merchant can appear in multiple categories. Compare a complete calendar month with the prior complete calendar month. For a month in progress, compare the same number of elapsed days in the prior month when available. Require the same included accounts, complete coverage for the compared windows, and resolved economic types in both. Show comparisons as unavailable for other windows in the first release.

## Release checks

Run the application through its normal entry point with a temporary database and synthetic data. The release check must cover importing, reviewing, reopening history after restart, viewing and correcting transactions, reproducing dashboard totals, and restoring a local backup. The [implementation plan](docs/IMPLEMENTATION_PLAN.md) defines the reference scenario and task-specific tests.
