# Testing and Windows builds

[CashCompass CI](../.github/workflows/ci.yml) runs on pull requests and pushes to `main` with read-only repository access. Four checks guard merges.

- **Code and data checks** checks for tracked documents and databases, broken dependencies, formatting, import order and type errors.
- **Windows tests (Python 3.11)** and **Windows tests (Python 3.12)** each run the full suite with strict pytest configuration, branch coverage and offscreen Qt.
- **Windows build and smoke test** runs after the first three checks pass. It builds a portable ZIP in a separate job and tests the extracted executable against both valid and mismatched statements.

Open a pull request for changes to `main`. Keep its branch up to date and resolve review conversations before merging. No second reviewer is required. Force pushes and branch deletion are blocked on `main`, including for administrators.

## Reproduce the checks

From the repository root, use the [project environment](../README.md#run-from-source) in a fresh PowerShell session. Stop on the first failure.

```powershell
$env:PYTHONUTF8 = '1'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:CASHCOMPASS_DATA_DIR = Join-Path $env:TEMP ("cashcompass-ci-" + [guid]::NewGuid())
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -e ".[dev,bundle]"
& $python -m pip check
& $python -m tests.verify_fixtures
& $python -m black --check app tests tools main.py
& $python -m isort --check-only app tests tools main.py
& $python -m mypy app tests tools main.py
& $python -m pytest -q --strict-config --strict-markers --tb=short --cov --cov-report=term:skip-covered
& $python -m tools.build_windows
```

Close this session before opening the app normally. Offscreen Qt hides the window.

## Add a regression test

- Reproduce a bug with the smallest synthetic example first. For a parser change, test both a reconciled statement and a near miss that should block approval. Generate documents in pytest temporary directories. Keep private examples under the ignored `local-samples/` folder. Run the fixture check after staging and before pushing. CI cannot prevent an accidental upload.
- For ledger changes, test migration from an earlier schema, rollback, retries and preservation of manual corrections. Assert exact cents and source links.
- For a user workflow, drive the normal entry point in a child process and verify the saved result after restart. [First use](../tests/test_first_use.py) also tests backup and restore. Coverage counts child processes and branches. The initial floor is 90% across `app`. Run a focused test without `--cov` during development.

## Distribute a build

1. Review the files going to GitHub. Keep personal documents, database files and backups out of Git. Check all four results on the release commit.
2. Use `dist/CashCompass-windows.zip` locally. The build checks SQL migrations and rejects PDFs, CSVs and ledger files. It extracts the ZIP outside the checkout and runs the executable offscreen with in-memory SQLite and generated Discover, Kroger and TriNet PDFs.
3. For a shared candidate, run **Actions → CashCompass CI → Run workflow** on `main` and select the upload checkbox. The ZIP is available to repository readers for seven days. On a public repository this is a public distribution decision. No workflow publishes a release.
4. Before a wider release, try the ZIP on a clean Windows machine without Python. Use the [synthetic walkthrough](../README.md#start-with-a-disposable-example), check native dialogs and restart, and review signing and redistribution requirements. The backup and restore commands currently require the Python source environment. Publish the tested ZIP with a version tag and release notes using [GitHub Releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases).

The current deployment target is a Windows PC. PySide6 draws native windows and SQLite stores one local ledger. A browser version would need a web UI, an API over the existing import and reporting services, and explicit decisions about authentication, data isolation, storage and backups. The desktop release needs no hosted financial data.
