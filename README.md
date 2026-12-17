# CashCompass on Windows

If you have a tested **CashCompass-windows.zip**, extract the entire ZIP and run **CashCompass.exe** inside the CashCompass folder. Keep the adjacent `_internal` folder. Python is bundled. The executable uses the same local ledger as the source launcher, so [back up](#back-up-and-test-a-restore) before upgrading. For an isolated trial, set `CASHCOMPASS_DATA_DIR` to a new folder and run the executable from that PowerShell session.

See [testing and Windows builds](docs/CI.md) for local checks, release candidates and GitHub Actions.

## Run from source

After setup, double-click [CashCompass.cmd](CashCompass.cmd) to open the desktop app. The launcher uses the project's Python environment and honors `CASHCOMPASS_DATA_DIR` if set.

Use 64-bit Python 3.11 or newer (tested with 3.12.4). Open PowerShell in `budget-tool` with the full current source, including `tests` and `resources`. Installation needs access to the Python package index. The desktop app runs offline. There is no installer.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]" --disable-pip-version-check
```

## See where your money went

- **Overview** opens on the current month. Choose **Show all activity** for your entire import history, including earlier transactions on later statements. Use the account menu for one or several accounts, or choose a period or custom dates.
- Click a time bar to zoom into that period. Choose a category or merchant bar to see the matching rows. The dropdowns include groups outside the top five. Search checks descriptions, merchants, categories and account names. **Clear filters** clears the detail filters while retaining the date and account choices.
- The headline amounts follow the date and account selection. The caption above the rows shows purchases, refunds and net spending for the filtered results. Card-only views show average and largest purchases and how many expenses and refunds have categories. Include checking to see income and, when coverage allows, surplus and rate.
- **Uncategorized** shows the remaining misses. Double-click a row to correct the type, category or merchant. **Review** starts on **Needs review**, which hides rows with no outstanding issue. Choose **All transactions** to see the full ledger, including payments.

CashCompass applies local rules on import and startup. Restart once after an update to refresh earlier imports without importing the same PDF again. Manual edits take priority. Where rules leave an expense uncategorized, consistent category choices for the same merchant on the same account can fill it in. Conflicting choices keep those misses available for review. Suggestions can be wrong, especially when one merchant sells several kinds of goods.

## Start with a disposable example

Run this block once. Keep this shell open. Copy the printed samples folder into the file picker.

```powershell
$trial = Join-Path $env:TEMP ("cashcompass-" + [guid]::NewGuid())
$env:CASHCOMPASS_DATA_DIR = Join-Path $trial 'original'
$samples = Join-Path $trial 'samples'
.\.venv\Scripts\python.exe -m tests.reference_month $samples
$samples
.\.venv\Scripts\python.exe main.py
```

1. Choose **Import statement…** → **card.pdf**. Check three rows, $200 in purchases and $250 in payments and credits. Name the new Discover card **Trial Card** and choose **Commit import**.
2. Import **checking.csv**. Map transaction date to **Date**, description to **Description** and signed amount to **Amount**. Choose **YYYY-MM-DD** and **Positive amounts are inflows**. Enter **2024-02-01** through **2024-02-19** and click **Validate and preview**. Row 3 falls outside coverage. No checking import should appear.
3. Change the end to **2024-02-29** and validate again. Name the new account **Trial Checking**. Verify payroll is −$3,000 and the outgoing payment is +$200 in the ledger. Tick the confirmation and commit. **Import history** should have two entries and **Account coverage** should show February 1–29 for both accounts.
4. In **Transactions**, double-click the checking payment. Under **Transfer** choose **Link to** the −$200 card payment and **Save changes**. Both payments remain among the five transactions.
5. In **Overview**, set **From** and **Through** to February 1 and 29, 2024. Expect full coverage, zero unresolved types, **$150 net spending, $3,000 take-home income, $2,850 tracked surplus and 95.00% surplus rate**. Click **Take-home income** for payroll, then **Net spending** for the $200 purchase and −$50 refund. Double-click the purchase, enter merchant **Trial Market**, choose **Shopping** and save. Check the **Sources** column on the right.
6. Extend **Through** to March 1. Spending stays $150. Incomplete coverage makes surplus and rate unavailable. Close the app and try the backup steps below.

## Try payroll in isolation

Use a new PowerShell window in `budget-tool`. This creates an isolated data directory on launch. The trial database contains private, unencrypted information if you commit real data.

```powershell
$env:CASHCOMPASS_DATA_DIR = Join-Path $env:TEMP ("cashcompass-payroll-" + [guid]::NewGuid())
$env:CASHCOMPASS_DATA_DIR
.\.venv\Scripts\python.exe main.py
```

1. Choose **File → Import Statement…** and open the original, unlocked TriNet text PDF from outside the project. Image-only copies are unsupported. The user confirmed one original on v3. The supplemental variant needs local verification.
2. Check **TriNet earnings statement v4**, check date, pay period and the USD net. Scroll both tables. Compare gross and every earnings component, federal taxable pay, employee taxes and deductions, employer benefits and allocations against the PDF. Check current and YTD separately. Every control must say **Matches**. Cancel if anything differs. If reporting a failure, share only the parser version and safe error text.
3. **Commit import** opens **Payroll**. Click a pay-date bar or choose a pay period. Click a breakdown bar to filter detail and click again to clear. **Show all** resets the scope. **YTD** shows the latest selected check. A paystub alone should produce one payroll history entry and zero transactions or account coverage.
4. Optionally import a checking CSV for each receiving account. Visit **Payroll → Deposits**, review each exact-amount suggestion by account, date and description, then choose **Confirm** or leave it unmatched. Use **Unlink** to correct a choice. If a credit is unresolved, review its type in Transactions separately. Only bank income contributes to Overview.
5. Close CashCompass. Rerun only the final command in the same window. Check history and try importing the same document again. Expect **Already imported** and disabled approval. Close the trial shell when finished. Remove the printed trial folder when you no longer need its data.

See the [TriNet feature notes](docs/features/trinet_payroll.md) for the supported layout, duplicate rule and five-day matching window.

## Use your own history

Open a fresh PowerShell in the project folder. With `CASHCOMPASS_DATA_DIR` unset, the ledger is `$HOME\.cashcompass\cashcompass.db`. Run `.\.venv\Scripts\python.exe main.py` each time. To use a different ledger, set the environment variable to its **folder** before launch.

- Import one file at a time, oldest first. Create each account on its first import. Reuse its name and ID for later files. Check dates, signs, controls and destination before committing. Choose **Link #** for the same transaction observed twice or **Keep separate** for distinct purchases. An identical file on the same account cannot revise a committed mapping.
- **Account coverage** merges adjacent and overlapping intervals and shows gaps between them. Check both ends against the selected dates in **Overview**. The dashboard uses transaction dates, which can precede posting. Use **Review** to resolve unknown types. Surplus requires checking, full coverage and resolved types. Rate also requires positive income. Prior-month spending comparisons use full months or the same elapsed days in the previous month when both periods have coverage and resolved types.
- PDF adapters cover selectable-text Discover It and U.S. Bank Kroger card layouts and the synthetic-tested TriNet earnings layout. Scans, bank PDFs, other issuers and unsupported layouts need another source. Cancel on a discrepancy.
- [USD checking CSV](docs/features/checking_csv.md) requires UTF-8, commas, unique headers, consistent nonblank rows and plain decimals with up to two fractional digits. Use YYYY-MM-DD, MM/DD/YYYY or DD/MM/YYYY and signed amounts or separate debit/credit columns. Confirm the export's entire inclusive period, including quiet days. CSV coverage relies on your confirmation.

## Back up and test a restore

Close the app. In the same shell as the ledger you want to back up, run the following. For later recovery, set `$backup` to the saved file and run from the `$restored` line onward. Use a new folder for each restore.

```powershell
$backup = Join-Path $HOME ("CashCompass-" + [guid]::NewGuid() + ".db")
.\.venv\Scripts\python.exe -m app.core.backup backup $backup
if ($LASTEXITCODE) { throw "Backup failed" }
$backup
$restored = Join-Path $HOME ("CashCompass-restored-" + [guid]::NewGuid())
.\.venv\Scripts\python.exe -m app.core.backup restore $backup $restored
if ($LASTEXITCODE) { throw "Restore failed" }
$restored
$env:CASHCOMPASS_DATA_DIR = $restored
.\.venv\Scripts\python.exe main.py
```

Both commands use SQLite backup and check integrity and foreign keys. Existing destinations are refused. Protect the unencrypted snapshot and keep original PDFs and CSVs separately. The snapshot includes source records and links, but excludes the input files.

In the restored example, recheck February totals, both history entries, five rows, the transfer link, purchase edits and source locators. Retry each file on its existing account with the same mapping. Expect **Already imported** and disabled commit. Close the shell to leave the trial. To keep using a restored ledger, set `$env:CASHCOMPASS_DATA_DIR` to its printed folder in each new shell.

Run `.\.venv\Scripts\python.exe -m pytest -q tests/test_first_use.py` for an automated walkthrough and full logical database comparison in temporary folders.
