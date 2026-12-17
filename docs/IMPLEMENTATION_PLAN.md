# CashCompass implementation plan

The [spec](../SPEC.md) defines expected behavior. This file owns delivery order and status. The [work log](agents.md) records evidence. Start from the current working tree, which includes local changes beyond the last commit. Check earlier GitHub issues against this plan.

**Verified on 2026-12-16.** All 311 tests passed locally with 91.99% coverage including branches. The extracted Windows build passed offscreen startup, valid PDF and one-cent mismatch checks. A clean-PC trial is pending.

| Task | Status | Depends on | Result |
| --- | --- | --- | --- |
| CC-01 | Reviewed, complete | — | Atomic migrations and a ledger that retains provenance |
| CC-02 | Desktop verified, see CC-02A | CC-01 | Card preview, explicit commit, overlap review and safe retries |
| CC-03 | Reviewed, synthetic exports verified | CC-02 workflow | Mapped checking CSV and confirmed date coverage |
| [CC-02A](#cc-02a--card-layout-regressions) | Verified locally | CC-02 | Restore earlier layouts and prevent silent omissions |
| [CC-04](#cc-04--classification-and-review) | Desktop verified | CC-03 | Reviewable types, transfers, categories, and merchants |
| [CC-05](#cc-05--dashboard-and-detail) | Desktop verified with synthetic data | CC-04 | Scoped totals, chart filters, search, drill-downs and prior-month spending comparisons |
| CC-06 | Verified on current source | CC-05 reference totals, CC-02A | [Windows guide](../README.md) and [restore verification](agents.md#2026-12-14--codex-cc-06) |
| CI-01 | Verified locally | CC-06 | [Windows CI and portable ZIP](CI.md) with optional manual artifact upload |
| CI-02 | Verified locally | CI-01 | Generated parser inputs, private sample storage, two Windows test versions and a build check |

## CC-01 — Ledger and atomic migrations

**Deliver** a numbered SQLite migration, models, and core tests. Add the records and constraints needed for import batches, coverage, source observations, economic type, user overrides, and transfer links. An import batch owns source observations, and a ledger row can be linked to observations from multiple batches. Enable account-scoped exact-file idempotency for approved imports. Define the interfaces that CC-02 will call.

**Accept when** tests prove fresh initialization, repeat startup, preservation of existing rows and classifications, and rollback of both DDL and migration history after a forced failure. Verify that two legitimate identical purchases can coexist and that their source links are distinct. Legacy imports without reliable provenance must stay readable. Work on a disposable database.

**Verified locally on 2026-12-13.** All CC-01 acceptance checks passed on disposable databases. The [work log](agents.md#2026-12-13--codex-cc-01) records the commands and results. CC-02 can call `find_approved_import` for preview and `commit_approved_import` with an `ApprovedBatch` after review. Both functions are in `app/core/ledger.py`.

## CC-02 — Card import through the app

**Deliver** the first working slice using Discover, then apply the same workflow to U.S. Bank Kroger. Wire the File menu to a file and account picker, validation preview, explicit commit, history, and a read-only transaction list. Keep file parsing responsive in Qt. Preserve adapter metadata and reconcile source totals for both formats. Reuse and extend the current parsers. Resolve the documented year and amount extraction defects before marking support complete.

**Accept when** both synthetic statement formats import through the normal entry point, reconcile, and appear after restart. A malformed, image-only, mismatched, or ambiguous source shows an actionable result. Failed commit leaves no partial rows. Test the same-file retry, duplicated same-day purchases, overlapping files with ambiguous matches, a December transaction posted in January, leap day, and an amount embedded in a description. Keep existing parser assertions passing while moving any sensitive fixtures to synthetic equivalents when touched.

**Verified locally on 2026-12-13.** Both synthetic layouts passed the [CC-02 checks](agents.md#2026-12-13--codex-cc-02), including the offscreen File menu workflow and restart in a fresh process. All 84 tests passed. Verification used disposable databases and the tested [Discover](features/discover_card_ingestor.md) and [Kroger](features/usb_kroger_card_ingestor.md) text layouts. Native Windows dialogs and issuer PDFs remain unverified.

## CC-02A — Card layout regressions

**Original reproduction before the fix.** The working tree replaced the two earlier PDFs with simplified synthetic fixtures. Calling `app.core.imports.stage_pdf` on the earlier Discover layout reports missing or ambiguous purchase/credit totals. The earlier Kroger layout fails on an unreadable summary field. Both older layouts have adjacent columns. Also try `tests.card_pdf.discover()` without previous/new balances, add a `Service Charges +$4.00` summary line, then append `Total Purchases`, `Service Charges` and an undated $4.00 fee row to the last page. Before the fix it reported a reconciled three-row statement and dropped the fee.

**Deliver** regression tests and targeted fixes in the card adapters and shared validation. Use synthetic, positioned columns to reproduce the two layouts. Distinguish summary fields, transaction tables, repeated headings, continuations and rewards sidebars. Recognize each material activity section or block the import with a safe explanation. Retain sign, date, amount, duplicate and reconciliation checks. A fee without a reliable date needs review.

**Accept when** both earlier layouts stage with the correct activity, dates and independently verified section totals. Verify 30 Discover rows and 11 Kroger rows against the earlier examples. Use generated samples for routine checks. Keep private content out of the working tree, logs and CI. Keep repeatable tests fully synthetic. Verify the unknown fee case blocks commit, a supported dated fee reconciles exactly once, unrelated rewards text stays excluded, and the desktop import, retry and restart checks pass. Document separately any historical check unavailable in another checkout.

**Verified locally on 2026-12-14.** Both earlier layouts failed as described before the changes. Afterward, activity, dates, coverage and controls matched independently for Discover (30 rows) and Kroger (11 rows). The original private references are excluded from Git and CI. The synthetic suite covers both column layouts, dated and undated fees, a missing fee row, conflicting totals, retries and restart. See the [work log](agents.md#2026-12-14--codex-cc-02a).

**Discover follow-up on 2026-12-14.** Version 5 handled the `Transactions` summary and `Purchases` detail labels. The original advanced to a page 3, line 20 date error. [Discover version 6](features/discover_card_ingestor.md) preserves purchase dates up to 31 days before opening and flags earlier activity in preview. Synthetic tests cover that failure, year rollover, date limits, unchanged coverage, adjacent-statement overlap, import, restart and retry. The redacted image reference supported independent date and control checks. The user subsequently confirmed the original imported. The automatic category update is tracked separately under CC-04.

### Manual CC-02A check

In a fresh PowerShell window in `budget-tool`, generate four synthetic files in a disposable data directory. Copy the printed directory into the file picker.

```powershell
$env:CASHCOMPASS_DATA_DIR = Join-Path ([IO.Path]::GetTempPath()) ("cashcompass-trial-" + [guid]::NewGuid())
.\.venv\Scripts\python.exe -c "import os; from pathlib import Path; from tests.card_pdf import write_layout_samples; write_layout_samples(Path(os.environ['CASHCOMPASS_DATA_DIR']))"
$env:CASHCOMPASS_DATA_DIR
.\.venv\Scripts\python.exe main.py
```

Use **File → Import Statement…** for each file.

1. Open **undated.pdf**. Expect a fee date error and no preview or history entry.
2. Open **dated.pdf**. Verify four rows and one $4.00 fee on February 28, 2024. Click **Cancel** to leave the ledger empty.
3. Open **discover.pdf**. Verify three rows including two $12.50 purchases and one −$3.00 credit. Check that all printed and extracted controls agree. Name the new Discover card **Trial D** and click **Commit import**.
4. Open **kroger.pdf**. Verify two rows, a −$4.00 credit and a $15.00 purchase dated December 31, 2023 and posted January 2, 2024. Name the new U.S. Bank card **Trial K** and commit.
5. Check five transactions, two imports and one coverage interval per card. Close the app and rerun only the last command in the same shell. Open **discover.pdf** again with **Trial D** selected. Expect **Already imported**, a disabled commit button and unchanged counts. Close the test shell when done.

## CC-03 — Checking CSV and account coverage

**Deliver** a CSV mapping preview for a checking account, using either a signed amount or separate debit and credit columns. Let the user confirm the account, sign convention, date format, mapped rows, and covered dates. Reuse CC-02's staging, history, and commit service. Show imported and missing date ranges per account. A file with no control totals has user-confirmed coverage once its rows validate.

**Accept when** a synthetic checking export containing income, an expense, and a card payment imports from the desktop, with correct signs and provenance. Test duplicate file handling, malformed rows, invalid dates and amounts, rows outside the declared coverage, adjacent periods, overlapping periods, and a gap. Adjacent ranges combine and missing dates remain visible.

**Verified locally on 2026-12-13.** Both [checking CSV layouts](features/checking_csv.md) passed the offscreen desktop import and restart check. The [CC-03 work log](agents.md#2026-12-13--codex-cc-03) records 45 core checks, one desktop test and 84 existing tests passing on synthetic data and disposable databases. Account coverage merges adjacent and overlapping intervals and shows gaps between them. Native Windows dialogs and real exports remain unverified.

## CC-04 — Classification and review

**Deliver** deterministic transaction type and category suggestions, normalized merchant separate from category, and a small review view for unresolved types and uncategorized spend. Add manual corrections for type, category and merchant, and confirmation for transfer links. Use a separate review state for an ambiguous economic type. Keep decisions on the ledger so reimport and rules changes preserve them.

**Accept when** tests distinguish an income deposit from a transfer credit, link or manually classify both card payment legs without changing source amounts, handle a known single-sided transfer, and apply a merchant refund to the appropriate category. Transfer candidates with multiple plausible matches require a user decision. Verify correction persistence and that a category change alone leaves type intact.

**Implementation context.** Reuse the three override flags and `transfer_links` constraints in `002_ledger.sql`. The default rule list is empty. Exercise suggestions on a fresh installation and offer review where evidence is ambiguous. Include transactions imported before this feature. Test unlinking, editing and relinking as atomic operations, with rollback on failure. Through the desktop, correct a merchant and type, restart, and link an overlapping observation. Verify both edits persist.

**Follow-up on 2026-12-14.** Added local descriptor matching, DirectPay recognition, four additional spending categories and reuse of consistent corrections for uncategorized purchases at the same merchant and account. Review shows queue and ledger counts. The upgrade and restart checks protect existing corrections. Review the suggested labels for accuracy independently of how many rules matched.

## CC-05 — Dashboard and detail

**Deliver** a default monthly overview with net spending, income, tracked surplus and rate, plus coverage and unresolved counts. Provide category and merchant breakdowns, searchable exact transaction rows, and a comparison with an equivalent prior period once coverage allows. Use shared reporting queries for the cards, breakdown, and detail. Keep the default layout simple.

**Accept when** the reference month below passes as a core reporting test and a desktop smoke test verifies a drill-down and correction. Test covered periods without activity, incomplete coverage, a card-only scope, unmatched refunds, no positive income, filtered account subsets, and comparable versus non-comparable periods.

**Reporting traps.** Count a transaction ID once even when multiple import observations link to it. Compare the requested window to each selected account's approved intervals, including missing days at either edge and accounts with no intervals. The current coverage tab shows interior gaps. Test a December purchase first seen on a January posting statement. Refresh the affected month's totals and show the date basis. Test that category changes redisplay the affected totals and that a category drill-down leaves household income and surplus in their original scope.

**Verified on 2026-12-14.** The Qt workflow exercises date and account selection, signed chart totals, search, category and merchant drill-downs, correction and refresh. Core tests cover coverage gaps, early purchases, incomplete periods, daily through yearly buckets, and comparable full and partial months. Card-only views show purchasing metrics while checking enables income and surplus. See the [dashboard guide](../README.md#see-where-your-money-went).

## CC-06 — First-use and backup verification

**Deliver** concise Windows instructions for running from source, setting up accounts, importing historical files, checking coverage, drilling into a total, and backing up and restoring. Use a consistent SQLite backup mechanism and verify restoration into a distinct test data location. Run the full suite and a first-run walkthrough with synthetic data, including import or coverage errors. Record any limits on supported formats. A packaged installer is outside this release.

**Accept when** a clean checkout can launch and reproduce the reference scenario using the documented steps, and the restored database contains the same rows, source links, and edits. Record exact commands and smoke-test outcomes in the work log.

## Reference month for release verification

Use synthetic checking and card accounts with continuous declared or reconciled coverage for the same calendar month. Use posted/transaction dates from that month for each row.

| Account | Event | Amount |
| --- | --- | ---: |
| Checking | Take-home paycheck | $3,000.00 |
| Card | Purchase | $200.00 |
| Card | Merchant refund on that purchase | $50.00 |
| Checking | Payment to card | $200.00 |
| Card | Matching payment credit | $200.00 |

Verify **$150 net spending, $3,000 take-home income, $2,850 tracked surplus, and 95% surplus rate**. Spend detail contains the purchase and refund and sums to $150. Payment entries remain visible in the ledger. Importing the same files again changes neither totals nor row counts. Checking coverage removed from the test makes surplus and rate unavailable while preserving the recorded card spending. Add a separate fixture with two identical real purchases to verify both survive.

## ING-06 — Payroll

Implemented 2026-12-16 after CC-04. TriNet v3 passed synthetic reproductions of the v1 line 69 and v2 line 70 footer failures. The user confirmed the original imported with v3. Version 4 adds a synthetic same-date supplemental check with starred benefits. The [TriNet layout](features/trinet_payroll.md) passed synthetic extraction, desktop approval, reconciliation and restart. The fourth local reference is image-only. The supplemental export still needs [local testing](../README.md#try-payroll-in-isolation). The shared workflow carries account type and required controls. ING-01 still needs a real bank adapter and cross-format overlap tests.

## Remaining ingestors

The three local redacted references were checked on 2026-12-13. All 15 pages are images. Each file reached the expected image-only error before detection. The labels below describe visible structure. The layouts still need synthetic selectable-text fixtures, then verification against a local text export. Keep the references private. See [how to add an adapter](INGESTOR_GUIDE.md#extend-the-current-import-workflow).

| Task | Readiness | Scope and acceptance |
| --- | --- | --- |
| ING-01 · Bank PDF support | Ready when adding the first bank layout | Carry the source's account type and required controls through preview, destination selection and approval. Verify the same checking account accepts a bank PDF and a checking CSV with explicit overlap decisions, two sources and one ledger row. Preserve the existing card and CSV checks. |
| ING-02 · Liberty Federal Credit Union | Layout reference available, needs ING-01 | Start with checking. Detect the relevant account sections, including savings/share sections when present. Preview and reconcile each selected section independently. Check opening balance + credits − debits = closing balance, including fees and dividends. Test repeated headers, continuations, a second section and a mismatch. Restrict coverage to the selected account and dates. |
| ING-03 · Betterment Cash Reserve | Layout reference available, needs ING-01 | Extract deposits, withdrawals and interest from account activity. Reconcile beginning and ending balances. Exclude duplicate representations in program-bank holdings and sweep summaries. Test that a checking transfer appears once in each account and contributes zero spending or income after review. |
| ING-04 · Robinhood card | Layout reference available, follow CC-02A | The sample has a payment due date, credit limit, purchases and posting dates. Require card-specific detection. Reconcile prior and new balances, credits, purchases, fees and interest. Handle advances explicitly or block unsupported activity. Reject investment account near matches. |
| ING-05 · Citi and Best Buy cards | Citi Custom Cash requested, awaiting a safe layout example | Start with Custom Cash. Use masked summary and table headings to build synthetic fixtures. Verify the billing period, activity sections, payments versus refunds, repeated transactions, fees and printed totals. Confirm other products independently before sharing parsing logic. |
| ING-06 · Paystub | Original confirmed on v3 · supplemental v4 synthetic only | Separate the current pay period from year-to-date values. Verify gross pay, taxes, deductions and net pay. Link a stub to one or more checking deposits, counting earnings once. Support either import order. |
| ING-07 · Robinhood investments | Optional and deferred | Only resume if brokerage tracking is requested. Spending, checking income and surplus have no dependency on investment accounts. If resumed, separate transfers, trading, dividends, fees and holdings. Exclude portfolio value changes from household spending and surplus. |
| ING-08 · Correct an approved import | Follow-up to CC-03 | Exact file retries preserve the original mapping's results. Design an explicit reviewed correction for incorrect signs, account or dates. Preserve shared observations and user edits, recompute coverage, and test rollback. |

**Choosing the next source.** Try the existing mapped checking CSV first if an export is available. If checking is PDF-only, prioritize ING-01 then ING-02. ING-04 can use the card path independently of bank PDF work. Add one layout at a time. Record additional institutions such as Chase here when relevant, with the source format, evidence available, controls and test cases. Follow the [feature template](features/TEMPLATE.md) for each implemented layout.

## Custom ingestor creator

Both epics are proposals. They leave the current release and source backlog unchanged.

### ING-09 — Offline ingestor creator MVP

**Outcome.** A user can teach CashCompass one unfamiliar layout, review the results and reuse the saved profile next month. Start with single-account, selectable-text card PDFs with a transaction table and printed controls. Keep existing adapters and manual CSV mapping available without AI.

1. Define a versioned profile schema for layout markers, column roles, dates, signs, sections and printed control locations. Build a deterministic executor for the supported operations. Reject unknown operations and ambiguous mappings. The application owns required controls and approval rules.
2. Include a stock local model with the creator. Start by evaluating Qwen3-4B Q4_K_M with llama.cpp. CashCompass starts and stops the worker on demand. Verify offline operation on Windows without Ollama, a separate server or model setup. Keep training out of the MVP.
3. Give the model structural evidence and let it propose a profile using known fields and operations. Let the user correct the mapping. Run extraction, completeness checks and reconciliation in Python. Never execute generated code or let a profile waive checks. Block approval on unexplained activity, missing controls or mismatches.
4. Preview through the existing review workflow. Save the approved profile locally. After restart, import a second statement with different activity using the profile with the model unavailable. If the layout changes, return to review. Verify that failed attempts leave the ledger unchanged.

**AI integration.** Give the creator a narrow interface such as `ProfileGenerator.propose(structure) -> ProfileDraft`. The creator owns its prompt, profile schema and validation. The generator needs no ledger access. Verify that a test double can drive profile review without loading a model and that the embedded implementation works with network access disabled.

The existing [LLMProvider](../app/core/llm_provider.py) wraps Ollama's text API. Keep the creator independent of its endpoint and settings. When implementing the embedded worker, update the module's guidance on routing model calls. If natural-language queries or categorization later use the same runtime, share model loading, worker lifetime and cancellation where their requirements match. Keep each feature's prompts, data access and output types separate. Defer a common provider interface until a second use case demonstrates the need.

**Baseline.** Use synthetic Discover and Kroger fixtures for regression checks. Exercise the creator separately with built-in detection bypassed in tests. Reserve unfamiliar layout families for evaluation, keeping all variants of a family together. Compare extracted rows, signs, dates, sections and controls against independently authored expectations. Include a missing charge and matching credit that leave the closing balance unchanged.

Record the model, quantization, prompt, schema and fixture versions, first-pass correct profiles, manual corrections, false approvals, runtime and peak memory on the test PC. Require zero false approvals on the test set. Record whether failures came from document reading, profile selection or execution.

### ING-10 — Evaluate LoRA for profile generation

**Optional, depends on ING-09 results.** Pursue this if the stock model repeatedly selects the wrong mappings for layouts the executor can already handle. Fix missing reader or extraction capabilities in their own components.

- Train a LoRA adapter offline during development on reviewed synthetic pairs of document structure and correct profiles. Keep personal statements, user edits and ledger data out of training. Keep evaluation families out of training and prompt examples.
- Compare the stock and adapted models on the same held-out layouts using the same executor, validation rules and hardware. Check the packaged inference build. Ship the adapter only if it improves first-pass correctness or reduces manual corrections with zero false approvals on the suite and acceptable runtime and memory. Retain the stock model as a fallback.

## How to continue with an AI coding agent

Open `budget-tool` on a branch based on the latest `main`. Keep all local reference documents under the ignored `local-samples/` folder.

### Next tasks

Use the prompt below for a needed source once its dependencies are available. Start each session from the same checkout or a branch containing the verified changes. The Robinhood card and investment layouts are independent and can both be skipped.

```text
Read AGENTS.md, SPEC.md, docs/IMPLEMENTATION_PLAN.md and recent work log
entries. Implement [task ID] through its normal entry point. Check the
dependencies against the current code. Use synthetic data and a disposable
CASHCOMPASS_DATA_DIR. For an adapter, read docs/INGESTOR_GUIDE.md and its
feature note, and distinguish synthetic tests from actual layout verification.
Run focused tests and the full suite. Exercise the new desktop behavior and
restart. Update the task status and work log. Give me the launch command,
exact clicks, expected results, and any checks you could not run.
```

### Review prompt

```text
Review the working tree for [task ID] against its acceptance checks. Read
the new files as well as the Git diff. Use synthetic data to look for
missing or duplicated activity, lost overrides, incorrect signs, false
coverage and double-counted transfers. Report reproducible findings in
priority order with code locations. Keep this review read-only.
```

### Try the current app

From a new PowerShell window in `budget-tool`, run the following to give this session its own test database.

```powershell
$env:CASHCOMPASS_DATA_DIR = Join-Path ([IO.Path]::GetTempPath()) ("cashcompass-trial-" + [guid]::NewGuid())
$samples = Join-Path $env:CASHCOMPASS_DATA_DIR 'samples'
.\.venv\Scripts\python.exe -c "import sys; from pathlib import Path; from tests.card_pdf import write_parser_samples; p=Path(sys.argv[1]); p.mkdir(parents=True); write_parser_samples(p)" $samples
$samples
.\.venv\Scripts\python.exe main.py
```

Choose **Import statement** and select the synthetic Discover PDF in the printed samples folder. Review totals, name a new account and select **Commit import**. Repeat with the synthetic Kroger PDF. Expect 30 and 11 rows respectively, 41 transactions in total, two history entries and one coverage interval per account. Close the app and rerun just the launch command in the same window. Reselect the same file and account. The existing import should be identified without adding rows. Close the test shell when finished. For the reference month, start a separate [first-use trial](../README.md).
