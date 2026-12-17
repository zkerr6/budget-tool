# CashCompass style guide

The [specification](../SPEC.md) defines financial and import behavior. These conventions describe how to implement it.

## Python

- Use Black with an 88-character line length and isort's Black profile for touched code. Type public interfaces.
- Use clear names and keep format-specific parsing in adapters, ledger and reporting behavior in core services, and presentation in Qt widgets.
- Catch expected exceptions specifically. Send structured diagnostics to callers so the import preview can explain a failure. Log operational facts such as counts and error codes without raw financial data or personal paths.

## Money and dates

- Persist signed integer cents. Use `Decimal` or direct numeric text parsing at the import boundary and `Decimal` for ratios. Round only for display. Format money through `app/utils/money.py` at the presentation boundary.
- Follow the [ledger sign and classification rules](../SPEC.md#ledger-and-transaction-types). Debit and credit direction alone cannot classify spending or earnings.
- Store ISO calendar dates and keep transaction date separate from posting date. Use the reporting period from the shared filter state across dashboard and detail queries.

## SQLite

- Apply schema changes through numbered SQL migrations in `app/core/migrations/`. Apply the schema changes and migration history entry in one transaction.
- Parameterize values, enable foreign keys, and validate invariants at the import and storage boundaries. Commit each approved import with its provenance and ledger updates together.
- Test upgrade and rollback with disposable databases. Keep existing classifications, relationships, and rows readable across upgrades.

## Qt

- Keep widgets focused on rendering, input and application-service calls. Reuse theme constants from `app/ui/theme.py`. Keep parsing off the UI thread.
- Share a date and account scope across reports and contributing transactions. Display the difference between an empty, partial, and unavailable result.
- Right-align numeric values. Use clear date and currency formats and preserve sort by underlying numeric or date value. Keep transaction review and import errors actionable.
