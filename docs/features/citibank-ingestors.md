# Feature: Citibank Credit Card Ingestors

## Status
- [ ] Not Started
- [ ] In Progress
- [x] Complete

## Branch
`feature/citibank-ingestors`

## Related GitHub Issues
- #5 — Citibank credit card ingestor

## Overview

Implement two separate Citibank credit card statement ingestors: one for the Citi AAdvantage Platinum Select card and one for the Citi Custom Cash card. Analysis of sample PDFs confirms the two cards use distinct statement formats (different headers, section labels, and multi-line edge cases), requiring separate parsers.

## Requirements

- [x] Citi AA ingestor parses Standard Purchases from "CARDHOLDER SUMMARY" / "ACCOUNT SUMMARY" section
- [x] Citi AA ingestor handles multi-line airline itinerary descriptions (NAME, DEPART, route legs)
- [x] Citi AA ingestor handles multi-line hotel descriptions (PHONE, FOLIO, ARRIVE/DEPART)
- [x] Citi Custom Cash ingestor parses purchases from "Account Summary" section
- [x] Citi Custom Cash ingestor parses "Payments, Credits and Adjustments" as credits
- [x] Citi Custom Cash ingestor handles foreign transaction multi-line format (foreign currency + "Subject to Foreign Fee" + USD amount)
- [x] Citi Custom Cash ingestor parses fees (e.g., FOREIGN TRANSACTION FEE)
- [x] Both: signature detection distinguishes between the two Citi card types
- [x] Both: year resolution derived from billing period on page 1
- [x] Both: amounts in integer cents, dates in ISO YYYY-MM-DD format
- [x] Both: at least 10 unit tests each
- [x] Both: test fixtures (redacted PDF + page 1 text)

## Technical Approach

### Citi AA Card (`citi_aa_card.py`)
- **Signature**: Match `AADVANTAGE` + `PLATINUM SELECT` in page 1 text
- **Parser**: Text-based line-by-line regex
- **Transaction regex**: `MM/DD  MM/DD  DESCRIPTION  CITY  STATE  $AMOUNT`
- **Multi-line handling**: First line matches the regex with date/amount; continuation lines (NAME:, DEPART:, route legs, PHONE, FOLIO, ARRIVE) are appended to description or skipped
- **Year resolution**: Extract billing period `MM/DD/YY-MM/DD/YY` from page 1; assign year based on transaction month relative to statement period
- **Direction**: All transactions under "Standard Purchases" are debits; payments/credits would appear under separate headers

### Citi Custom Cash Card (`citi_custom_cash_card.py`)
- **Signature**: Match `Citi Custom Cash` in page 1 text (but NOT `AADVANTAGE`)
- **Parser**: Text-based line-by-line regex
- **Transaction regex**: `MM/DD  MM/DD  DESCRIPTION  CITY  STATE  $AMOUNT`
- **Sections**: Track current section header to determine direction:
  - "Payments, Credits and Adjustments" → credit (negative amounts)
  - "Standard Purchases" → debit
  - "Fees charged" → debit (separate date/description/amount format)
- **Foreign transactions**: Amount line shows USD amount after "Subject to Foreign Fee"; foreign currency line is informational only
- **Year resolution**: Same approach as Citi AA

### Shared Patterns
Both Citibank formats share enough structure that helper logic could be shared, but per project conventions (one file per ingestor, subclass AbstractIngestor), each ingestor is self-contained. Common patterns:
- `MM/DD` date format with year from billing period
- `$X,XXX.XX` amount format
- `www.citicards.com` in footer (but not specific enough alone for signature)

## Data Model Changes

None.

## UI Changes

None — ingestors auto-register via the registry.

## File Manifest

| File | Action | Purpose |
|---|---|---|
| `app/ingestors/citi_aa_card.py` | Create | Citi AAdvantage Platinum Select ingestor |
| `app/ingestors/citi_custom_cash_card.py` | Create | Citi Custom Cash card ingestor |
| `tests/ingestors/test_citi_aa_card.py` | Create | Unit tests for Citi AA |
| `tests/ingestors/test_citi_custom_cash_card.py` | Create | Unit tests for Citi Custom Cash |
| `tests/fixtures/citi_aa_card_sample.pdf` | Create | Redacted sample PDF |
| `tests/fixtures/citi_custom_cash_card_sample.pdf` | Create | Redacted sample PDF |
| `tests/fixtures/citi_aa_card_page1.txt` | Create | Extracted page 1 text for signature tests |
| `tests/fixtures/citi_custom_cash_card_page1.txt` | Create | Extracted page 1 text for signature tests |
| `docs/features/citibank-ingestors.md` | Create | This feature doc |
| `docs/agents.md` | Update | Work log entry |

## Testing

### Fixtures needed
- Redacted sample PDFs for both cards (provided by user)
- Extracted page 1 text files for signature tests

### Key assertions
- Signature matches correct card, rejects the other Citi card and non-Citi statements
- Transaction count matches expected (Citi AA: 4 purchases; Custom Cash: 16 purchases + 1 payment + 1 fee)
- Amounts are integer cents, sum to expected totals
- Dates are valid ISO format YYYY-MM-DD
- No empty descriptions
- Multi-line descriptions (airline, hotel, foreign tx) are handled correctly
- Credits/payments have correct direction

### Edge cases
- Multi-line airline itinerary (Citi AA) — should capture as single transaction
- Multi-line hotel entry (Citi AA) — should capture as single transaction
- Foreign currency transactions (Custom Cash) — should use USD amount, not foreign
- Fee entries (Custom Cash) — should be parsed as debits
- AutoPay payment (Custom Cash) — should be parsed as credit
- Year boundary handling if statement period spans Dec–Jan

## Open Questions

- Does the Best Buy Citi card (issue #11) share format with either of these? Will need a sample PDF to verify.

## Pull Request
<!-- Filled in by /work after PR is created -->
None yet.

## Change Log

| Date | Author | Change |
|---|---|---|
| 2026-03-21 | Claude Opus 4.6 | Initial draft — analyzed both sample PDFs, determined separate ingestors needed |
