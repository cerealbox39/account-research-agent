# Work queue

Source of truth for outstanding requests. Rules:

- Items stay on this list until the work is **completed and merged to main in a PR**. Partially done or open-but-unmerged work stays on the list.
- New requests are inserted where they make sense by priority; reorder when needed.
- Work proceeds from the top item down.
- When asked "where are you at", answer from this list.

## Queue

### 5. More demo accounts (user-approved as next work item)

Beyond UOB. Scope notes for picking this up: each new offline account needs a complete fixture set — exa-search and exa-contents snapshots, model snapshots for evidence extraction and draft generation — so start by checking whether the recording harness in tests/conftest.py now works end-to-end on main (parallel sessions may have solved the flash-lite slot-compliance blocker). Candidate accounts should exercise different shapes than the existing three: UOB (large bank, named migration), Meridian Bank (fictional, warm-intro route), Ternwheel (small account). Good additions: an account with a funding or new-role angle, an account with no useful evidence (negative path), a non-English-language account.

### 6. Filter Existing partners to tech or last year (PR #70 open)

Keep sourced technology partners and other sourced partners with an event date within the past 12 months.

### 7. Search rules

### 8. Open Gmail immediately on "Send via email"

After confirming the email and clicking "Send via email", immediately open the draft in Gmail.

### 9. Add "Confirm sent" vs "Send later" checkbox to the send pop-up

In the remaining pop-up after opening Gmail, include a checkbox for "Confirm sent" vs "Send later".

### 10. Enable live run after submitting API keys

After submitting API keys, allow starting a live run.

## Verified

- [x] [Open in Gmail](docs/gmail-setup.md) end-to-end in a real Gmail inbox (confirmed by Brie).
