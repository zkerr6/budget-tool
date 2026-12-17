# CashCompass source adapter guide

Use the [import contract](../SPEC.md#import-and-persistence) and the [source backlog](IMPLEMENTATION_PLAN.md#remaining-ingestors) before changing an adapter. The [Discover](features/discover_card_ingestor.md), [Kroger](features/usb_kroger_card_ingestor.md) and [checking CSV](features/checking_csv.md) notes define tested formats. The review found [regressions in earlier card layouts](IMPLEMENTATION_PLAN.md#cc-02a--card-layout-regressions).

## Extend the current import workflow

1. **Choose the input path.** Try the existing checking mapper for a compatible CSV. For a text PDF, implement the `AbstractIngestor` methods in `app/ingestors/`. The registry scans subclasses. Test both a unique match and near misses against existing formats. Keep the adapter version tied to the extraction behavior.
2. **Trace the entire path.** `app/core/imports.py` calls `read_lines`, registry matching and `extract`. The resulting `Statement` carries dates, rows and control totals. The compatibility method `parse` returns rows only. Check the full `stage_pdf → preview → commit_preview` path and the Qt file picker. Keep overlap and commit policy in the shared service.
3. **Declare the destination and controls.** PDF adapters supply `account_type()` and `required_controls`. Choose `credit_card`, `checking` or `payroll`. Empty required controls cannot reconcile a PDF. Include all necessary additional checks for any optional sections observed. For payroll, return an empty transaction tuple and a `Paystub` with a check date and `PayItem` records. Use Summary rows for Gross pay, Taxes, Deductions and Net pay, plus Direct deposit items for each allocation. Preserve locators and nullable current/YTD cents. Use [TriNet](features/trinet_payroll.md) as an example. Keep each provider's reconciliation arithmetic in its adapter. Payroll bypasses account creation and uses its own atomic storage and link service. For checking PDFs, ING-01 still requires a bank adapter and CSV overlap verification.
4. **Keep account identity stable.** A CSV-created checking account currently has the generic institution label `Checking`. Offer an explicit user mapping when a bank PDF represents that account. Match on account identity, preserve observations and review date differences between posting and transaction exports. For a multi-account PDF, select one account section at a time, retain a stable section locator, and scope retries to the correct destination. Prove loading another section from the same file does not duplicate the first.
5. **Track evidence.** Record layout-only, synthetic workflow verified, or local source verified for each variant. For the last stage compare activity counts, signed controls, dates and section boundaries privately, then record only the outcome and limits. A passing signature or a rendered page establishes layout clues only.

## Prepare a sample for an AI agent

Start with one representative sample per layout. Keep the original in a private local folder outside the repo. Prepare the smallest sample that preserves the format and verifies the parser's expectations.

- **CSV:** Copy the header and create fake rows using the same column order, date format, separators, quoting, signs, and blank fields. Include only event types the export actually represents. Preserve several identical rows if the layout can contain repeat purchases.
- **PDF layout reference:** Use the sibling statement redactor on a copy. Mask names, addresses, contact details, account and routing numbers, employee or employer identifiers, SSNs, barcodes and QR codes. Replace sensitive financial details in the synthetic fixture, including merchant descriptions, salary figures, balances, and transaction amounts. Review every exported page before sharing the masked PDF. Keep generic section labels, column names, and layout visible where possible.
- **PDF test fixtures** should preserve column placement, printed field names, signs, table headings, continuations and total labels. The redactor exports images inside a PDF. Use the visible layout to build two synthetic, selectable-text versions with fake transactions and matching totals. Leave identifying fields blank or masked in one. Fill those areas with fictitious customer details in the other, including variable-width headers and adjacent payment or rewards panels. Keep source files private.

For paystubs, preserve labels and placement for pay date, period, current and year-to-date columns, gross and net pay, taxes, deductions, and direct-deposit splits if present. For bank and card statements, preserve section labels, date and amount formats, balance summary, and page continuations. Share fake examples with internally consistent amounts to test reconciliation.

Give the agent the source type, masked layout reference or synthetic export, known variants, and the totals it should reconcile. Ask it to implement one adapter and report the supported layouts and limitations. A user can verify their original locally in preview. For a failed import, use a cropped error dialog and a masked layout showing the relevant printed labels. Keep original documents and raw extracted lines out of chat.

## Inspect and model the format

1. Work with a synthetic source that retains the format characteristics. Inspect actual personal statements locally when necessary and record only structural observations.
2. Identify the layout markers, statement period, transaction sections, continued pages, date and amount columns, and printed control totals. Document which product and layout variants the adapter covers.
3. For PDFs, use `pdfplumber` with the extraction approach that preserves column boundaries. Keep format detection narrow. Treat multiple matches or unreadable/image-only files as actionable import results.
4. For a CSV adapter, validate mapping, date format and sign convention with a preview. Preserve CSV row numbers and keep user-confirmed coverage distinguishable from reconciled statement coverage.

## Extract and validate

- Keep extraction separate from persistence and review. Implement PDF adapters with the project's parser interface in `app/ingestors/`. Normalize extracted data at the shared import boundary.
- Emit transaction and posting dates when available, raw descriptions, integer cents, source section/type evidence, and provenance including page or row and provider reference. Preserve multiple identical rows.
- Determine years using the statement period and posting date when available. Distinguish transaction dates from coverage dates. Preserve any delay between purchase and statement opening in synthetic examples, including across New Year. Bound and document any date inference by activity type. Test a possible duplicate in an adjacent statement and keep coverage tied to the printed period. Report invalid or ambiguous dates. Use `Decimal` or direct parsing of numeric text into cents and reject malformed or fractional-cent fields.
- Validate each format against its own controls. For cards reconcile purchases and credits separately, including applicable fees, interest and balances. For deposit accounts compute closing balance as opening balance **minus** the sum of ledger cents, since outflows are positive. Test that an unknown activity section, missing row or missing required total prevents approval. Separate unrelated sidebar or summary amounts using the layout.
- Let the import service apply file idempotency, overlap review, and atomic commit. The parser should provide evidence for those decisions and perform no database writes.

## Verify and document

- Add synthetic end-to-end extraction fixtures plus small cases for the layout's likely failures. Include a specific signature and a near miss, all material transaction sections, multi-page data, and exact reconciled cent totals.
- Run both synthetic variants through `stage_pdf`. Compare account type, dates, signed rows, section assignments and control totals independently of line numbers or file hashes. Verify the filled version in the desktop workflow and test a broken control beside a valid sidebar amount. The sidebar must never supply a missing total. See `tests/core/test_card_layouts.py` and `tests/test_card_desktop.py`.
- Exercise malformed and missing rows, identical legitimate charges, ambiguous overlap, and date and amount edge cases relevant to the layout. Verify a hard validation failure cannot commit.
- Capture layout, mapped fields, reconciliation controls, fixture coverage and supported limitations in [feature notes](features/). Start with the [feature template](features/TEMPLATE.md) for a new adapter. Add the acceptance results to the work log.
