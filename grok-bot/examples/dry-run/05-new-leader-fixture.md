# DRY RUN — new leader rule, fixture only

FIXTURE — not DBS. Invented so the 60-day rule can be tested. DBS has no CTO, CIO, or CISO start inside the window.

DBS: Eugene Huang's CIO start is May 2024. On 2026-12-02 that is outside 60 days and outside 180 days, so `sig_eugene_start` is rejected. It is not a timing trigger and it is not buying intent.

## Announcement date is newer than the start

- Status: rejected.
- Reason: Not a timing trigger. 92 days from the effective start. The first 60 days are the window, and the effective start wins over the announcement. Do not infer budget or buying intent.
- Age basis: effective_start. Age: 92 days.

The announcement was 2026-11-20. The effective start was 2026-09-01. The start date is the one that counts.

## Start inside 60 days, with an engineering initiative

- Status: accepted. Can lead: True. Rank boost: True.
- Buying intent: None. Budget: not_verified.
- remit linked to an accepted engineering initiative

## Start inside 60 days, no engineering initiative

- Status: accepted. Can lead: False. Rank boost: False.
- Buying intent: None.
- The trigger is recorded. It does not outrank a real initiative, and it does not imply a budget.

## CISO inside the window

- Status: accepted. Can lead: False. Supporting only: True.
- A security leader does not headline the draft.
