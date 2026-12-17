# Discover Card statement parser

[CC-02A](../IMPLEMENTATION_PLAN.md#cc-02a--card-layout-regressions) verified parser version 3 against positioned synthetic text PDFs and the earlier layout in memory. Activity, dates and controls matched for 30 rows. The historical input is outside the test suite.

Version 5 supports the additional layout seen in the redacted example provided on 2026-12-14. The **Transactions** amount in Account Summary is the control for the dated **Purchases** section. A standalone Transactions heading does not select a section. A second purchase control is an error. A net activity amount that includes credits fails reconciliation. The image-only reference established the labels and column placement. The desktop workflow passed on the corresponding synthetic text PDFs. The user confirmed a successful import of the original with version 6.

Version 6 handles purchases made before the cycle opened. A purchase in the redacted example was dated two days before opening, which reproduced the version 5 date error on page 3, line 20. The preview lists the number of earlier transactions, the earliest date and the unchanged coverage start. Possible matches in adjacent statements still require a decision.

## Tested layout

- The signature requires `DISCOVER` and `CARD ENDING IN`. The `OPEN TO CLOSE DATE` header supplies a single monthly period. For purchases only, the parser looks back at most 31 calendar days from opening, using one monthly cycle as a limit on year inference. This is a CashCompass validation choice. The statement supplies no posting date. Reports use the actual transaction date and the statement's printed coverage stays unchanged.
- Credits, fees and interest must fall within the printed period. Impossible dates, purchases more than 31 days before opening and all activity after closing block staging. The error distinguishes a calendar error from a date outside the supported window.
- Payments and credits have a negative dollar amount. Purchases have a positive amount. The adapter uses the right edge of the table's `Amount` header, with six PDF points of tolerance. It keeps dollar amounts in the description and excludes the rewards column. The original extracted line remains available in the observation.
- The summary ends before the adjacent payment panel. The parser uses paired headings, balance labels or the aligned amounts for credits and purchases. It groups words inside that panel by vertical center within four PDF points. It handles compact or spaced labels, separated currency signs and repeated DATE / section / AMOUNT headings. Service charges require a dated fee row and matching control. Current-period totals are checked separately from year-to-date figures.
- First-page purchase and combined payment/credit totals must reconcile independently. If previous and new balances are present, the balance change must match all extracted activity. Fees and interest require matching summary controls and separately labeled, dated detail when nonzero.
- The observation locator includes the page, extracted line number and section. Card payments and merchant refunds remain unresolved pending classification.

## Verification and limits

`tests/card_pdf.py` builds the samples. `discover_transactions` reproduces the new panel positions, separate TRANS. and DATE headings, continued purchases and period totals. `tests/core/test_card_layouts.py` compares masked and filled synthetic variants, checks displaced amounts and rejects conflicting controls. `tests/ingestors/test_discover_card.py`, `tests/core/test_card_import.py` and `tests/test_card_desktop.py` cover continuation pages, rewards, embedded amounts, year rollover, leap day, identical purchases, missing or malformed rows, control mismatches, retries and review.

For a summary error, the dialog gives the parser version, page, line, any known label and the previous recognized field. Unknown text, amounts and paths stay out of the error. A cropped error box is sufficient to identify the processing step.

Support covers the tested selectable-text layouts. Scans, advances and balance transfers remain unsupported.
