# DRY RUN — sequence, send gate, tracking and run log

Labelled fixture. Nothing was sent and no Gmail was read. Gmail ids below are invented (m_fixture, t_fixture).

Recipient address is a fixture Brie would paste (derrick.goh@dbs.com is NOT a verified address).

## 1. Send mode not chosen yet (first account)

- BLOCKED: Send mode is not set. Show Brie the whole sequence and ask: approve each email, or send automatically.

## 2. Lint fails, so nothing sends (auto mode)

- BLOCKED: Lint failed (3 issue(s)). A failing draft never sends: d_v3: Banned phrase: seamless; d_v3: No exclamation marks.; d_v3: Use the recipient’s greeting and close with Best.

## 3. Manual mode without Brie's approval

- BLOCKED: Manual mode: Brie has not approved this email.

## 4. Manual mode, Brie approved the exact text

- ALLOWED: True (hash 7c82eb87d4c6ab05)

## 5. LinkedIn

- BLOCKED: LinkedIn is copy-only. The bot never sends it.

## 6. After the Gmail tool confirms (fixture ids): DBS becomes a Tracked Account

- Thread t_fixture, status active, due: {'day0_email': '2026-12-03', 'day0_linkedin': '2026-12-03', 'day3': '2026-12-06', 'day7': '2026-12-10'}

## 7. No reply: what is due

- 2026-12-05: nothing due
- 2026-12-06, manual mode: queue_for_approval
- 2026-12-06, auto mode: send_after_gate

## 8. Reply says wrong person

- Thread status: wrong_person. Action: draft_for_brie (referral_ask). Wrong person. The sequence is over. Draft a referral ask that names only people already on this account's contact list, or 'whoever owns <pilot task>'.

## 9. Run log (rendered, fixture)

See `08-run-log-sample.md`.
