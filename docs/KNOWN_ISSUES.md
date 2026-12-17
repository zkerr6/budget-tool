# CashCompass known issues and follow-ups

## Merchant names across locations

Store numbers and location names can split one vendor's spending across several merchant entries. Purchases from the same vendor should count toward one merchant total. For example, purchases at different Chipotle locations should appear together.

## Related purchases under one parent

Separate spending categories can make it hard to see how much was spent with one vendor overall. Should reports group related purchases under a parent while keeping the breakdown by subcategory? For example, a Disney total could include separate Dining and Tickets subtotals.

## Redacted sample documents

**Resolved for the current tree on 2026-12-16.** Store sample documents under `local-samples/` at the repository root. Git ignores the entire directory, including nested folders and files of any type. The test suite generates synthetic statements in temporary directories. Run `python -m tests.verify_fixtures` before pushing to check the Git index for documents, ledgers and retired fixture paths.
