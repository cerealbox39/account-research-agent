# DRY RUN — new leader rule, fixture only

FIXTURE — not DBS. Invented so the leader decay can be tested. DBS has no CTO, CIO, or CISO start inside 180 days.

DBS: Eugene Huang's CIO start is May 2024. On 2026-12-03 that is past the 180-day decay, so `sig_eugene_start` is rejected. It is not a timing trigger and it is not buying intent.

Decay: full weight for 60 days from the effective start, then half weight every 30 days (0.5, 0.25, 0.125, 0.0625), zero after 180.

## Announcement date is newer than the start

- Status: accepted. Weight: 0.25.
- Note: Decayed timing trigger: 92 days from the effective start. Weight 0.25 (full for 60 days, half every 30 days, zero after 180).
- Age basis: effective_start. Age: 92 days.

The announcement was 2026-11-20. The effective start was 2026-09-01. The start date is the one that counts, so the weight is 0.25, not 1.

## Start inside 60 days, with an engineering initiative

- Status: accepted. Can lead: True. Rank boost: True.
- Buying intent: None. Budget: not_verified.
- remit linked to an accepted engineering initiative

## Start inside 60 days, no engineering initiative

- Status: accepted. Can lead: False. Rank boost: False.
- Buying intent: None.
- The trigger is recorded. It does not outrank a real initiative, and it does not imply a budget.

## CISO inside the window

- Status: accepted. Weight: 1.0. Can lead: True.
- A new CISO is a timing trigger like a new CTO or CIO (Brie, 3 Dec). Security itself still never opens a draft, and budget is never inferred.
