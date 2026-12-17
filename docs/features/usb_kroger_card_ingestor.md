# U.S. Bank Kroger Card statement parser

[CC-02A](../IMPLEMENTATION_PLAN.md#cc-02a--card-layout-regressions) verified parser version 3 against positioned synthetic text PDFs and the earlier layout in memory. Activity, dates and controls matched for 11 rows. The historical input is outside the test suite.

Version 4 groups summary words by vertical center inside the Activity Summary column. It accepts spaced currency signs and compact labels. Masked and populated synthetic copies reconcile identically. The earlier layout still yields the same activity with synthetic customer details added in memory. The Discover-specific Transactions summary label is unsupported here.

## Tested layout

- The signature requires Kroger, Mastercard and Cardmember Service. Open Date and Closing Date bound the posting dates. Each transaction line supplies MM/DD posting and transaction dates, reference, description and a final dollar amount. Attached and spaced `CR` suffixes indicate credits.
- The adapter resolves the posting date first. The transaction date can precede the statement opening, including a December charge posted in January. The supported window runs from 31 days before posting through posting. Longer delays require review.
- The Activity Summary heading locates the column independently of payment information and repeated balances. Separate purchases and other debits combine for the transaction table. Printed period subtotals must agree with the summary.
- Purchases and other debits reconcile separately from total credits. The adapter combines separate payment and other-credit controls when the summary splits them. It checks the closing balance against the opening balance plus signed activity when balances are supplied. Fees and interest reconcile in their own sections.
- Observations retain the reference, raw line and a locator with page, extracted line number and section. Reference uniqueness is unverified. The service presents candidates with the same account, transaction date and amount for explicit review.

## Verification and limits

`tests/card_pdf.py` builds the samples. `tests/core/test_card_layouts.py` checks positioned columns and failure cases. `tests/ingestors/test_usb_kroger_card.py`, `tests/core/test_card_import.py` and `tests/test_card_desktop.py` cover continuation pages, year rollover, leap day, repeated references, credit spacing, embedded amounts, malformed and missing rows, summary mismatches, fees, interest and review.

Support covers the tested selectable-text layouts. Scans, advances and balance transfers remain unsupported.
