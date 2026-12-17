# Working on CashCompass

CashCompass is an offline Windows personal-finance app built with Python, PySide6, and SQLite.

- Read [SPEC.md](SPEC.md) for product behavior and the ledger/reporting contract.
- Read [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) for ready tasks and acceptance checks. Follow the dependency order. Read the latest entries in [docs/agents.md](docs/agents.md) for handoff context.
- Use [docs/STYLE_GUIDE.md](docs/STYLE_GUIDE.md) for code conventions. Consult the [ingestor guide](docs/INGESTOR_GUIDE.md) and relevant [feature notes](docs/features/) when changing an adapter.

## Build and test from the repository root

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe main.py
```

Reuse the existing virtual environment when available. Use an isolated database path or in-memory SQLite for automated tests. For a desktop smoke test, set `CASHCOMPASS_DATA_DIR` to a disposable directory for the child process. The two `tests/test_*_desktop.py` workflows demonstrate launching `main.py` and checking persistence after restart.

## Implement and hand off

- Complete the assigned task through its normal entry point. Keep the scope bounded by its acceptance checks. Read call sites before changing a shared contract.
- Store money in integer cents, keep economic type distinct from category, and preserve raw source provenance. Use an atomic migration for schema changes and an atomic commit for import batches.
- Use synthetic fixtures and keep personal statements, paths and ledger data out of logs, chat, and Git. Core workflows run locally with no network or model dependency.
- Keep sample documents in the ignored `local-samples/` directory. Treat redacted statements as private, local layout references. Keep them out of staging, test dependencies and distribution bundles. Generate synthetic inputs in temporary directories. Use the [source backlog](docs/IMPLEMENTATION_PLAN.md#remaining-ingestors) to distinguish layout evidence, synthetic tests and locally verified imports.
- Run the relevant checks and the full existing suite when feasible. For a user-visible change, verify the normal application workflow as well. Report exact commands, outcomes, and any blocked or unverified checks.
- Update the plan status to reflect verified work and add a short work log entry with the task ID, key files, tests and known limitations. Keep commits, pushes and pull requests under the user's requested workflow.
