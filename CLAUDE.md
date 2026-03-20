# CashCompass

Personal finance dashboard. PySide6 + SQLite + Ollama. Fully offline.

## Quick Reference

- **Spec**: See SPEC.md for full architecture, schema, and module map
- **Style**: See docs/STYLE_GUIDE.md for all code and UI conventions
- **New ingestor**: See docs/INGESTOR_GUIDE.md for step-by-step
- **Feature docs**: See docs/features/ for per-feature specs
- **Work log**: See docs/agents.md — READ last 5 entries before starting, LOG your work when done

## Build & Run
```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -e ".[dev]"
python main.py
pytest tests/
```

## Critical Rules

- Money is ALWAYS integer cents. Never float. See docs/STYLE_GUIDE.md §2.
- All ingestors subclass AbstractIngestor from app/ingestors/base.py
- Ingestors auto-register — drop a file in app/ingestors/ and it's discovered
- UI panels are QDockWidgets. Theme constants from app/ui/theme.py, never hardcoded hex
- Use logging, not print. Use parameterized queries, not f-strings in SQL.
- Before starting work: read docs/agents.md. After finishing: log to docs/agents.md.

## LLM Provider

- Categorization uses app/core/llm_provider.py — an abstraction over Ollama/Claude/OpenAI
- Default: Ollama at localhost:11434. See app/core/llm_provider.py for provider interface.
- NEVER import ollama or anthropic directly — always go through LLMProvider

## Test
```bash
pytest tests/                          # all tests
pytest tests/ingestors/                # just ingestors
pytest tests/core/test_categorizer.py  # just categorizer
```