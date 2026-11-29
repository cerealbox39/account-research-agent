# Work queue

Source of truth for outstanding requests. Rules:

- Items stay on this list until the work is **completed and merged to main in a PR**. Partially done or open-but-unmerged work stays on the list.
- New requests are inserted where they make sense by priority; reorder when needed.
- Work proceeds from the top item down.
- When asked "where are you at", answer from this list.

## Queue

### 1. Gmail delivery (original Task 6 spec — oldest outstanding request)

- Default behavior: create a Gmail draft via the Gmail API (human-in-the-loop; the rep reviews and hits send)
- `--send` switch sends directly through the same OAuth flow
- One OAuth flow with the `gmail.compose` scope; no app passwords
- Libraries: `google-api-python-client==2.202.0`, `google-auth-oauthlib==1.5.0`, keyring for macOS Keychain token storage
- Tokens live outside the repo; `credentials.json` and `token.json` in `.gitignore`
- Hardening before live use: enforce `approved` server-side in `core.send()`, require a recipient email per draft, per-draft recipient resolution, accurate partial-failure recording
- LinkedIn stays copy-and-open-profile — no legitimate API exists for sending personal messages
- Requires one-time user action: Google Cloud project + Gmail API enabled + `credentials.json` download (Devin provides exact steps)
- Demo target: send once to a test inbox the user owns and show it land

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
