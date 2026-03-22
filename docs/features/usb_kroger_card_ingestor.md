# Feature: U.S. Bank Kroger Card Ingestor

## Status
- [ ] Not Started
- [ ] In Progress
- [x] Complete

## Overview

Parses monthly PDF statements from the Kroger Rewards World Elite Mastercard issued by U.S. Bank. Extracts both payment credits and purchase debits, converting all amounts to integer cents with proper credit/debit direction.

## Requirements

- [x] Auto-detect Kroger/US Bank card statements via `signature()`
- [x] Parse "Payments and Other Credits" section (CR-suffixed amounts)
- [x] Parse "Purchases and Other Debits" section across multiple pages
- [x] Resolve MM/DD dates to full YYYY-MM-DD using statement period
- [x] Return all amounts as integer cents

## Technical Approach

**Text-based regex parsing** — pdfplumber extracts text line-by-line, and a regex matches transaction lines with the pattern: `post_date trans_date ref# description $amount[CR]`.

Key details:
- **Signature**: Matches on "KROGER" + "MASTERCARD" + "CARDMEMBER SERVICE" in page 1 text
- **Statement period**: Extracted from `Open Date:MM/DD/YYYY Closing Date:MM/DD/YYYY` header
- **Credit detection**: Amounts ending in "CR" suffix are credits (payments); all others are debits
- **Year resolution**: Same approach as Discover ingestor — tries close_date year first, falls back to previous year for cross-boundary periods
- **Post date**: Both post date and transaction date are captured (US Bank provides both)
- **Ref # discarded**: The reference number column is matched but not stored

## Data Model Changes

None.

## UI Changes

None — auto-registers via ingestor registry.

## File Manifest

| File | Action | Purpose |
|---|---|---|
| `app/ingestors/usb_kroger_card.py` | Create | Ingestor implementation |
| `tests/ingestors/test_usb_kroger_card.py` | Create | 15 unit tests |
| `tests/fixtures/USB_Kroger_Card_Sample.pdf` | Existing | Sample statement (redacted) |
| `tests/fixtures/usb_kroger_card_page1.txt` | Create | Page 1 text for signature tests |
| `docs/features/usb_kroger_card_ingestor.md` | Create | This feature doc |

## Testing

- **Fixture**: Redacted sample PDF with 1 payment + 10 purchases across 2 transaction pages
- **Key assertions**: Transaction count (11), amounts are int cents, dates are ISO, credit/debit direction, purchase total matches $590.00, spot-checks on specific transactions
- **Edge cases**: CR suffix detection, multi-page transactions, Example Grocer (non-Kroger merchant)

## Open Questions

- Do older statement formats differ? Only one sample analyzed so far.
- Are there statements with balance transfers or advances that would add a third section?

## Change Log

| Date | Author | Change |
|---|---|---|
| 2026-03-21 | Claude Opus 4.6 | Initial implementation |
