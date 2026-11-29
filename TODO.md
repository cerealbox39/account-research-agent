# Work queue

Source of truth for outstanding requests. Rules:

- Items stay on this list until the work is **completed and merged to main in a PR**. Partially done or open-but-unmerged work stays on the list.
- New requests are inserted where they make sense by priority; reorder when needed.
- Work proceeds from the top item down.
- When asked "where are you at", answer from this list.

## Queue

### 1. Verify Open in Gmail end-to-end (blocked on user action)

The rep uses [Open in Gmail](docs/gmail-setup.md) on an approved test email addressed to a real inbox they own, clicks **Send** in Gmail, and confirms it lands. No OAuth setup is needed.

### 1b. In-app API key setup (web UI instead of terminal)

Let users paste their Gemini or Exa API key in the webapp settings instead of editing config/local-keys.yml or setting env vars. Backend support partially exists: `_write_local_keys` in agent/_keys.py already writes the gitignored local keys file. Needs: a settings screen or panel in the UI, a write endpoint in web.py/web_core.py, validation with a test call before saving, and care never to echo key values back to the frontend (store-only, display as "configured"). Security note: keys must never be logged or committed.

### 5. More demo accounts (optional)

Beyond UOB.

### 6. Filter Existing partners to tech or last year (PR #70 open)

Keep sourced technology partners and other sourced partners with an event date within the past 12 months.

### 7. Search rules
