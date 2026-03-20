# Feature: Discover Card Statement Ingestor

## Status
- [ ] Not Started
- [x] In Progress
- [ ] Complete

## Overview

Parser for Discover Card credit card PDF statements. This is the **reference implementation** — all future ingestors should follow the patterns established here.

Discover statements list transactions in a table format with columns for transaction date, post date, description, and amount. Credits (payments, returns) are shown separately or with a `CR` suffix.

## Requirements

- [ ] Parse all transactions from a Discover Card monthly statement PDF
- [ ] Handle multi-page statements (transactions spanning pages)
- [ ] Correctly distinguish debits (purchases) from credits (payments, returns)
- [ ] Extract transaction date, post date, description, and amount
- [ ] Auto-detect Discover statements via signature matching
- [ ] Handle edge cases: foreign transactions, fees, interest charges, rewards

## Technical Approach

**Parsing strategy**: TBD pending sample PDF analysis. Likely table-based extraction via `pdfplumber.extract_tables()`, with text-based regex fallback for sections that don't render as clean tables.

**Signature**: Match on "Discover" + "Account Summary" or similar unique header text from page 1.

**Amount parsing**: Discover typically shows amounts as `$X,XXX.XX` with credits possibly marked by `CR` or shown in a separate section. Exact format TBD from sample.

## Data Model Changes

None — uses existing schema from SPEC.md.

## UI Changes

None — uses existing Import Panel. Discover will appear in the ingestor auto-detect list and manual dropdown.

## File Manifest

| File | Action | Purpose |
|---|---|---|
| `app/ingestors/discover_card.py` | Create | Ingestor implementation |
| `tests/ingestors/test_discover_card.py` | Create | Unit tests |
| `tests/fixtures/discover_card_sample.pdf` | Create | Redacted sample statement |
| `tests/fixtures/discover_card_page1.txt` | Create | Page 1 text for signature test |

## Testing

- Signature matches Discover PDFs, rejects non-Discover
- Correct transaction count from sample statement
- Amounts as integer cents
- Dates as ISO format
- Credits have correct sign (negative = money in)
- Multi-page continuity (no dropped transactions)

## Open Questions

- Exact table structure — waiting on sample PDF from user
- How are foreign transaction fees itemized?
- Does Discover include time-of-day data? (Likely no, but check.)

## Change Log

| Date | Author | Change |
|---|---|---|
| 2026-03-20 | Claude | Initial draft, awaiting sample PDF |
