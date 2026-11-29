# Work queue

Source of truth for outstanding requests. Rules:

- Items stay on this list until the work is **completed and merged to main in a PR**. Partially done or open-but-unmerged work stays on the list.
- New requests are inserted where they make sense by priority; reorder when needed.
- Work proceeds from the top item down.
- When asked "where are you at", answer from this list.

## Queue

### 1. Verify Gmail delivery end-to-end (blocked on user action)

Implementation merged in PR #62. Remaining: the user follows `docs/gmail-setup.md` (~10 min in Google Cloud console), runs `python -m agent.cli gmail-auth` once, then we send a real test email to an inbox the user owns and confirm it lands.

### 2. CRM-driven outreach routing — Option B (user approved)

The sequence itself should act on CRM warmth, not just display the label. When the account has a current user or champion in CRM (e.g. Devon Lim at UOB), the plan leads with a re-engagement email to that warm contact — even if they are CRM-only and not in the discovered contacts — asking them to champion or connect. Cold outreach to the other contacts becomes the fallback. Also personalizes per-contact emails when the target has their own history.

Includes (same user request): outreach emails should carry a customer social-proof line in the Devin context, similar in spirit to "Google and Verizon are customers — any interest in joining them?". Must follow the plain-language copy standard.

**Social-proof line status:** implemented on branch `feature/social-proof-line` (not merged). The line replaces the generic CTA in first emails and names the two most relevant verified customers. Blocker: 11 offline-replay tests fail because any copy change alters edit diffs, which changes feedback-model input hashes — the recorded model snapshots no longer match and re-recording requires the user's live OpenAI/Gemini key. Also needs: semantic updates to the banned-phrase and small-account copy-assertion tests once snapshots are re-recorded.

### 3. QA leftovers from the earlier audit — verify, then fix what still reproduces

- Free-text feedback offline crashes the loop at the final step
- No `agent/__main__.py`
- `positioning.md` cosmetics

### 4. Design pass against the original mockups

Compare the current UI against the mockups and reconcile differences.

### 5. More demo accounts (optional)

Beyond UOB and Meridian.
