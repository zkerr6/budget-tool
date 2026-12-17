# ING-06 · TriNet earnings statements

**Evidence as of 2026-12-16.** The private, single-page reference is an image. Its branding and section geometry identify a TriNet Earnings Statement. The user confirmed the original imported with v3. The second check still needs [local verification](../../README.md#try-payroll-in-isolation). Keep it outside the checkout.

## What the adapter reads

[TriNet v4](../../app/ingestors/trinet.py) detects the statement title plus current earnings and YTD earnings or the taxes and deductions heading. The logo need not be selectable. A complete document needs one check date, one ordered pay period, a USD net headline and both earnings tables. The importer uses one check per file. Employer and employee identity fields above the panels do not drive extraction.

- The left panel ends near 56% of page width. The current and YTD earnings tables each have a right-aligned Earnings column near 54%. The adapter ignores rate, hours, units and annual salary. It preserves separate printed earnings descriptions such as Regular, Overtime and Bonus.
- Below earnings, the left Current and Year-to-Date columns end near 28% and 54%. Plan Year is excluded. Original tax labels preserve jurisdictions. The dashboard expands Fed MED/EE and Fed OASDI/EE. Wrapped labels can continue below the amount.
- The right panel uses Current near 84% and Year-to-Date near 97%. Tax Withholding elections and Time Off are excluded. Company-Paid Benefits are split into taxable and non-taxable sections. Direct Deposit uses only account type and the rightmost amount. No routing or account digits are needed. Each allocation retains a separate source locator.
- The parser uses selectable words, section headings and right edges. Repeated table headings can resume detail on subsequent pages. Missing values stay blank. A blank component contributes nothing to a subtotal, which must still reconcile. Unrecognized amounts, duplicate controls, missing required totals or mismatches block approval. A mismatch remains inspectable in preview. Image-only files fail before adapter selection.

### Version 2 regression

The original v1 trial reported an ambiguous amount on page 1, line 69. An independently positioned synthetic document reproduced the same error when contact text appeared beneath the completed tables. This is a possible cause. The original text layer was not inspected. Version 2 uses the final totals and vertical separation to exclude nonfinancial footer text without assuming a particular line number. It accepts adjacent label words and amounts split at punctuation, and rejects competing amounts or unexpected monetary rows below totals. Ambiguity messages include the section and column, with counts instead of source values.

### Version 3 regression

The original v2 trial stopped after the direct deposit total on page 1, line 70. In synthetic PDFs, dotted phone numbers reproduced that exact error. The original text remains private and the precise cause is unconfirmed. Once both net pay and the direct deposit total have printed, v3 checks the whole line before discarding any words in the panel gutter. It recognizes common phone formats and checks the remaining text for additional financial activity. A second deposit section, a fee or another amount still blocks approval. Footer detection never depends on a particular line number.

The suite checks phone formats at different horizontal positions, sparse and fully populated earnings, variable gaps, single and split allocations, missing optional benefits, shared and staggered panel baselines, and continuation pages. It compares payroll fields and controls with and without footer text. The desktop test rejects an extra fee alongside contact information before importing two valid checks, linking a deposit and reopening the trial database.

### Version 4 supplemental check

A second check for the same period showed a YTD federal taxable gross mismatch. The screenshot showed a starred LTD row in the non-taxable panel. The following interpretation is based on the two layouts and still requires user verification.

When the usual calculation fails for YTD, current employer contributions are zero and no YTD taxable benefits are already counted, v4 considers explicitly starred Basic Life and LTD rows with positive YTD and zero or blank current amounts. Unknown or repeated starred labels disable the adjustment. The entire marked sum must reconcile to the cent. The preview identifies this calculation and lists mismatches first. This leaves the printed groups, current pay, net, deposits and employer totals intact. No other import is required.

## Independent controls

For current and YTD separately, add the earnings column to verify gross, the tax rows to verify total taxes and each employee group to verify its subtotal. Before-tax plus after-tax equals total deductions. Gross less taxes and deductions equals net. Compare current net with the USD headline. Check each employer group and the combined employer total separately. Where printed, federal taxable gross must equal gross less before-tax deductions plus taxable employer benefits, including the narrow YTD exception above. Employer benefits never reduce cash net. If allocations are present, their sum must equal the printed deposit total and current net. All checks use integer cents without a rounding tolerance.

This version does not infer unprinted adjustments, process a check plus partial direct deposit, or guess a different taxable-pay formula. A changed layout may need another adapter version. Retirement totals use explicit plan labels (for example 401(k), 403(b), Roth or pension). Other benefit names remain available as printed. A missing retirement amount is unavailable.

## Storage and matching

[Migration 004](../../app/core/migrations/004_payroll.sql) adds paychecks, line items, controls and deposit links. Payroll uses its own history IDs prefixed with P. Approval writes all rows together. The local record includes base filename, hash, parser/version, dates, printed labels, source locators and cents. No PDF bytes or identity block are stored. The ledger and backups remain unencrypted.

A matching file hash or the same provider, period, check date, gross and net blocks another approval. This conservative rule can conflate two genuinely identical checks. A correction with different amounts may appear separate. Verify history before approving a revised check. There is no replacement workflow.

[Payroll reporting](../../app/core/payroll.py) sums current values by inclusive pay date. YTD is the last selected statement by pay date and then import ID, never a sum across statements or employers. Select an individual period to inspect a different snapshot. The Payroll tab is independent of Overview's account scope.

Deposit suggestions are computed from current ledger rows in either import order. Each positive allocation, or net when no allocations are given, can link to one checking inflow for the exact amount within five calendar days of the check date by transaction or posting date. Only income or unresolved rows qualify. The five-day window is a matching heuristic. No match is automatic. A unique constraint prevents reusing a bank transaction. Reclassifying a linked row as a refund or transfer releases the link. Confirmation does not alter bank classification, category, merchant, coverage or Overview. Unresolved deposits still need classification in Review.

## Repeatable checks

Run from the project root with the existing virtual environment.

```powershell
.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/core/test_payroll.py tests/test_payroll_desktop.py
```

[Fixture generator](../../tests/payroll_pdf.py) builds masked and populated variants with the existing selectable-text PDF writer. Tests compare financial rows and controls independent of line numbers. They also cover sparse salary rows, a split headline, multi-page extraction, payroll detail, omissions, bad controls, exact and regenerated retries, split deposits, competing candidates, link release, both import orders, migration and approval rollback. The offscreen test opens main.py twice, drives the file picker, checks the preview and tests chart selection, date filtering, deposit confirmation, persistence and retry. No personal file is a test dependency.
