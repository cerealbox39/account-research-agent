# Work queue

Source of truth for outstanding requests. Rules:

- Items stay on this list until the work is **completed and merged to main in a PR**. Partially done or open-but-unmerged work stays on the list.
- New requests are inserted where they make sense by priority; reorder when needed.
- Work proceeds from the top item down.
- When asked "where are you at", answer from this list.

## Queue

### 1. Verify Gmail delivery end-to-end (blocked on user action)

Implementation merged in PR #62. Remaining: the user follows `docs/gmail-setup.md` (~10 min in Google Cloud console), runs `python -m agent.cli gmail-auth` once, then we send a real test email to an inbox the user owns and confirm it lands.

### 2. CRM-driven outreach routing

The sequence itself should act on CRM warmth, not just display the label. Example: when a current user or prior touches exist in CRM, lead with a re-engagement step referencing that history instead of a cold-style direct email. Follow-up to the route-labeling fix.

### 3. QA leftovers from the earlier audit — verify, then fix what still reproduces

- Free-text feedback offline crashes the loop at the final step
- No `agent/__main__.py`
- `positioning.md` cosmetics

### 4. Design pass against the original mockups

Compare the current UI against the mockups and reconcile differences.

### 5. More demo accounts (optional)

Beyond UOB and Meridian.
