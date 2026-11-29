# Work queue

Source of truth for outstanding requests. Rules:

- Items stay on this list until the work is **completed and merged to main in a PR**. Partially done or open-but-unmerged work stays on the list.
- New requests are inserted where they make sense by priority; reorder when needed.
- Work proceeds from the top item down.
- When asked "where are you at", answer from this list.

## Queue

### 1. Verify Gmail delivery end-to-end (blocked on user action)

Implementation merged in PR #62. Remaining: the user follows `docs/gmail-setup.md` (~10 min in Google Cloud console), runs `python -m agent.cli gmail-auth` once, then we send a real test email to an inbox the user owns and confirm it lands.

### 1b. In-app API key setup (web UI instead of terminal)

Let users paste their Gemini or Exa API key in the webapp settings instead of editing config/local-keys.yml or setting env vars. Backend support partially exists: `_write_local_keys` in agent/_keys.py already writes the gitignored local keys file. Needs: a settings screen or panel in the UI, a write endpoint in web.py/web_core.py, validation with a test call before saving, and care never to echo key values back to the frontend (store-only, display as "configured"). Security note: keys must never be logged or committed.

### 2. Replace cold outreach templates with the user's own (user-approved copy spec)

Replace the first and second cold outreach emails for UOB and all other accounts with the user's templates:

- First email: "Hi `first name` - I saw that you are the `title` and are likely focused on `objective` so I wanted to send you a quick note about Devin. Devin helps companies `USP` which leads to `benefit`. Would you be open to a quick intro call on Friday?"
- Second email: "Hey `first name` - I'm not sure if you've ever looked into `cool thing` but I thought you might find our `feature` interesting. We worked with `relevant client` to `do the cool thing` and they saw `impressive result`. Just wanted to send you a message and see if `company` might be interested in checking this out. If so, let me know and we can set up a quick call!"

Constraints CONFIRMED by user:
- First email line (user-approved, conversational): "Devin's an AI engineer that takes legacy migration work off your team's plate."
- Second email opener: "I'm not sure if you've ever looked into autonomous AI engineering workflows but I thought you might find Devin, our AI software engineer, interesting." (user's text had a stray duplicated "engineering" — use the corrected reading above)
- DROP the day: close with "Would you be open to a quick intro call?" (no "on Friday") Sourcing discipline still applies: the objective comes from dated account evidence; client names and results only from the verified customer fixture (no invented metrics). This supersedes the social-proof-line closer — implement templates FIRST, then re-record offline snapshots once (re-recording before this lands would be wasted work).

### 2. CRM-driven outreach routing — Option B (user approved)

The sequence itself should act on CRM warmth, not just display the label. When the account has a current user or champion in CRM (e.g. Devon Lim at UOB), the plan leads with a re-engagement email to that warm contact — even if they are CRM-only and not in the discovered contacts — asking them to champion or connect. Cold outreach to the other contacts becomes the fallback. Also personalizes per-contact emails when the target has their own history.

Includes (same user request): outreach emails should carry a customer social-proof line in the Devin context, similar in spirit to "Google and Verizon are customers — any interest in joining them?". Must follow the plain-language copy standard.

**Template + recording status:** user-approved. Templates, social-proof line, and UI copy fixes are committed on `feature/social-proof-line` (through the recording-harness commit). Semantic test updates are done — test_approval, test_feedback (non-snapshot parts), test_uob_polish, test_crm_and_templates pass. `tests/conftest.py` has the opt-in recording harness (`RECORD_MODEL_SNAPSHOTS=1`): it bypasses offline guards only for model endpoints and transcribes the payload model to the configured Gemini model. **Current blocker:** Gemini flash-lite live output fails slot-format validation ("must use each sourced slot once"), so recording cannot complete yet. Next steps: (1) try transcribing to a stronger Gemini model in the harness or add schema/retry handling; (2) run the record pass over tests/test_feedback.py, test_meridian_feedback_replay.py, test_meridian_no_path_replay.py, test_small_account_replay.py, test_real_account_replay.py; (3) iterate on remaining fallout; (4) suite green -> open PR -> merge.

### 2c. Research-report UI copy fixes (from preview feedback)

- The word "including" is wrongly capitalized mid-sentence in the brief-description claim ("...products and services, Including deposits...").
- Rename the evidence headline "A source names a system involved in a migration or upgrade." to "Upcoming or ongoing migration effort".
- The "See Key insight ↗" cross-reference link should name what the pilot is instead.
- The hook claim "The partnership aims to modernise how banking services are designed..." is meaningless without naming the partner — fix extraction or drop the claim.

### 3. QA leftovers from the earlier audit — verify, then fix what still reproduces

- Free-text feedback offline crashes the loop at the final step
- No `agent/__main__.py`
- `positioning.md` cosmetics

### 4. Design pass against the original mockups

Compare the current UI against the mockups and reconcile differences.

### 5. More demo accounts (optional)

Beyond UOB and Meridian.
