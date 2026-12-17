# Checking CSV import

[CC-03](../IMPLEMENTATION_PLAN.md#cc-03--checking-csv-and-account-coverage) was verified locally with synthetic checking exports. The [import contract](../../SPEC.md#import-and-persistence) distinguishes user-confirmed CSV coverage from reconciled card statements.

## Desktop workflow

1. Choose **File → Import Statement** and open a checking CSV. Use the first five records to identify the transaction date, description and amount columns. Optionally map a provider reference and posting date.
2. Select the source date format and the direction of positive signed amounts, or map separate debit and credit columns. Enter the export's inclusive start and end in YYYY-MM-DD, including days without activity.
3. Select **Validate and preview**. Choose an existing checking account by name and ID or enter a new name. Check the mapping, totals, raw records, normalized amounts and overlaps. Resolve each possible match. Confirm the account, rows, signs and coverage before selecting **Commit import**.
4. Check **Import history** for individual batches and **Account coverage** for combined intervals. Only approved, reconciled or confirmed periods count. Adjacent and overlapping intervals merge per account. Missing ranges appear between intervals. Accounts without verified periods show unknown coverage.

## Supported layout and evidence

- Use a comma-delimited UTF-8 file with an optional BOM, a header of unique nonempty names and at least one transaction. Standard CSV quoting supports embedded commas, double quotes and newlines. Every record must match the header width. Blank records block import.
- Choose YYYY-MM-DD, MM/DD/YYYY or DD/MM/YYYY. The transaction date must be within coverage. A mapped posting date can be blank and otherwise uses the selected format.
- Use plain USD decimals with at most two fractional digits. Currency symbols, grouping separators and parentheses are unsupported. Split rows require one positive amount and a blank or zero opposite side. The ledger records outflows as positive cents and inflows as negative cents.
- `app/ingestors/checking_csv.py` reads one snapshot. `app/core/imports.py` stages the validated rows and uses the shared review and atomic approval path. The batch stores the SHA-256 digest, filename, parser version, account, declared dates and `confirmed_csv` status. Each observation keeps the original record, starting line (header is line 1), description, dates, amount and mapped reference. No control totals are assumed.
- An exact retry for that account leaves the original batch and coverage unchanged. References alone never trigger linking. Economic types remain unresolved for CC-04.

## Verification and limits

`tests/core/test_checking_csv.py` creates synthetic exports in temporary directories for mapping, validation failures, source preservation, duplicate handling, overlap review, rollback and coverage. `tests/test_checking_desktop.py` drives the File menu, both amount layouts, confirmation, history, coverage and retry after restart through `main.py`. See the [work log](../agents.md#2026-12-13--codex-cc-03) for commands and results. Native Windows dialogs and actual bank exports were outside this verification.
