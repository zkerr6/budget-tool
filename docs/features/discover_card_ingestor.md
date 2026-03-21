# Feature: Discover Card Statement Ingestor

## Status
- [ ] Not Started
- [ ] In Progress
- [x] Complete

## Overview

Parser for Discover Card credit card PDF statements. This is the **reference implementation** — all future ingestors should follow the patterns established here.

Discover statements list transactions in two sections: "Payments and Credits" (negative amounts) and "Purchases" (positive amounts with Discover's merchant category). Dates are MM/DD only; the year is inferred from the statement period header.

## Requirements

- [x] Parse all transactions from a Discover Card monthly statement PDF
- [x] Handle multi-page statements (transactions spanning pages)
- [x] Correctly distinguish debits (purchases) from credits (payments, returns)
- [x] Extract transaction date, description, and amount
- [x] Auto-detect Discover statements via signature matching
- [x] Handle edge cases: multi-line descriptions, right-column text bleed, year-boundary dates

## Technical Approach

**Parsing strategy**: Text-based line-by-line regex via `pdfplumber.extract_text()`. Table extraction was not used because pdfplumber merges right-column text (cashback rewards info) into transaction lines, making table parsing unreliable.

**Regex pattern**: `^(\d{2}/\d{2})\s+(.+?)\s+(-?\$[\d,]+\.\d{2})` — matches date at start, captures description (lazy), captures first dollar amount. Not anchored to end-of-line to tolerate trailing right-column text.

**Signature**: Matches `"DISCOVER"` and `"CARD ENDING IN"` in page text (case-insensitive).

**Amount parsing**: Uses `Decimal` (not float) for string-to-cents conversion. Credits have `-$` prefix → negative cents. Purchases have `$` prefix → positive cents.

**Year resolution**: Extracts `OPEN TO CLOSE DATE: MM/DD/YYYY - MM/DD/YYYY` from page headers. For each MM/DD transaction date, determines year by checking which year places the date within the statement period. Handles year-boundary statements (e.g., Dec–Jan).

**Post date**: Not available in Discover format; always `None`.

## Data Model Changes

None — uses existing schema from SPEC.md.

## UI Changes

None — uses existing Import Panel. Discover will appear in the ingestor auto-detect list and manual dropdown.

## File Manifest

| File | Action | Purpose |
|---|---|---|
| `app/ingestors/discover_card.py` | Created | Ingestor implementation |
| `tests/ingestors/test_discover_card.py` | Created | 15 unit tests |
| `tests/fixtures/discover_card_sample.pdf` | Exists | Redacted sample statement |
| `tests/fixtures/discover_card_page1.txt` | Created | Page 1 text for signature test |

## Testing

- Signature matches Discover PDFs, rejects non-Discover text
- Correct transaction count: 30 total (4 credits + 26 purchases)
- Debit sum matches Account Summary ($731.87), credit sum matches (-$1,624.61)
- All amounts are integer cents
- All dates are ISO YYYY-MM-DD format
- Credits have negative amounts, purchases have positive
- February dates resolve to correct year (2026)
- Spot-checks: Sample Pizza $35.25, DirectPay -$1,234.56, Sample rental $329.75, Example Cafe credit -$27.50
- All raw_line fields populated, all post_date fields are None

## Open Questions

- ~~Exact table structure — waiting on sample PDF from user~~ Resolved: text-based, two sections
- ~~How are foreign transaction fees itemized?~~ Not present in sample; would appear as separate transaction lines
- ~~Does Discover include time-of-day data?~~ No, only MM/DD dates

## Change Log

| Date | Author | Change |
|---|---|---|
| 2026-03-20 | Claude | Initial draft, awaiting sample PDF |
| 2026-03-20 | Claude Opus 4.6 | Implemented ingestor, tests, and fixtures. 15 tests passing. |
