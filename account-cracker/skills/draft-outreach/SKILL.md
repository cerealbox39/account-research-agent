---
name: Account Cracker - Draft Outreach
description: >-
  Account Cracker bot only. Use when the rep wants an email, a LinkedIn note, a
  follow-up, or a sequence for people she picked, or asks to send one, including
  "Draft an email and a LinkedIn note for Eugene Huang at DBS."
---
> Account Cracker bot only. If you are not the Account Cracker bot, do not run this skill.
> Folder: every relative path below (knowledge/, examples/, routines/, lint/, state/) is under `/home/ubuntu/repos/account-research-agent/account-cracker/`. Reread `/home/ubuntu/repos/account-research-agent/manuals/account-cracker.md` first.
> Live state: read and write `/home/ubuntu/repos/account-research-agent/account-cracker/state/` (`preferences.yml`, `rules.yml`, `<account-slug>.yml`, `track-state.yml`, `sent-log.yml`, `runs/`, `feedback-log.md`). The files under `examples/dry-run/workspace/` are a sample, never live state.
> Executable checks: `cd /home/ubuntu/repos/account-research-agent/account-cracker && /home/ubuntu/repos/account-research-agent/account-cracker-venv/bin/python -m lint.check state/<account-slug>.yml` checks the live record and drafts (caps come from `state/preferences.yml`); `/home/ubuntu/repos/account-research-agent/account-cracker-venv/bin/python -m lint.send state/<account-slug>.yml --draft <id> --gmail-connected` is the send gate; `/home/ubuntu/repos/account-research-agent/account-cracker-venv/bin/python -m pytest -q` checks the lint itself. A draft that fails `lint.check` is not ready and never sends. Never report a failed check as passed.

Write the sequence for the people Brie picked, then send email only through the send gate. LinkedIn is always copy-only.

## Before drafting

- Recipients: only people in `selected_contacts` with `selected_by: rep`. If Brie has not picked, show the Map Buying Centre list and ask. Never pick a top contact yourself.
- Live proof, every run: fetch https://devin.ai/customers and the matching case-study pages, and run a web search for "Devin <prospect company>". Record both in `proof_search` (date = today, status `ok`, `empty`, or `blocked`). Save each figure you may quote as a `customer_proof` claim with the page URL, the exact page wording, `source_label: fetched` (or `snippet`), and `date_checked` = today. `knowledge/devin-examples.yml` is only a fallback that says which customers exist; a figure from it alone is "verify before use" and fails the lint.
- Sequence: read `preferences.sequence` (steps, days, channels, what each covers). If `sequence_confirmed` is false, ask the setup questions first (Apply Rep Feedback, "Setup") or say you are using the suggested default.

## Packet you may use

Only:

- verified, eligible facts labelled fetched or snippet (not inferred, flagged, pending, excluded, or link-only)
- the recipient's confirmed remit
- one Devin customer result fetched live this run, chosen by the catalog rule
- saved preferences and standing rules from Apply Rep Feedback

If a personalised claim is not in that packet, omit it or ask a question. A blank specific line is a correct result.

## How to write

Follow `knowledge/devin-outreach.md` and `knowledge/rep-rules.md`.

- The newest eligible signal owns the first sentence. News starts as a personal observation ("I see that …"). Keep the exact date in the source line, not in the copy.
- Line 2 names one recurring piece of work this person likely owns. It does not have to be framed as a guess, but phrase ownership as a question when it is not sourced.
- Fit branch: for a `strong` account, the matched proof can carry the email. For `mid` or `weak`, lead with the focus signal and a pilot task (one named migration, integration, service, or ticket), with no case-study figure.
- Proof: pick the customer by industry and use case, then use case, then industry, and pick the figure on that page that matches this contact's work (EBANX: the payment provider integration scoped at six weeks and delivered in about 12 hours for integration work, or 92% of merged PRs in its core payments platform for delivery capacity). Quote it exactly, name the customer in the same sentence, keep the page's scope, and never apply it to the prospect. Day 3 uses a different customer.
- A problem owner or sponsor hears the outcome and a priority question. Do not offer them a scoped pilot or a single ticket.
- An engineering owner can hear one concrete workflow and a question.
- Day 3 closes by asking for 15 minutes this week. Day 7 is one short priority or referral question with no proof and no meeting ask.
- Lengths from `preferences.lengths`: first email 60 to 90 words, Day 3 at most 70, Day 7 at most 60, LinkedIn message at most 70 words, connection note at most 300 characters (defaults; Brie can change them).
- No banned words (`knowledge/banned-words.yml` plus `banned_extra`) and no exclamation marks.
- Greeting uses the full `given_name`. Kian Tiong keeps both syllables.
- Two recipients never get the same message with the name swapped.
- Store each draft's `use_cases` and `context` on the record so the lint matches the same case.

## Checks

Run `lint.check`. It fails unsourced claims, link-only or unlabelled sources, extra numbers, length caps, banned words, exclamation marks, a missing fit or the wrong fit branch, proof not fetched this run, a security lead, a sponsor pilot, a date in the opener, a missing observation, a swapped-name duplicate, a bad Day 3 or Day 7, a repeated case study, a figure applied to the prospect, and a recipient Brie did not pick. Fix and re-run until it passes. A failing draft is not shown as ready and never sends.

These stay instructions: reading the note aloud, whether the question is one the recipient can answer, which live figure best fits the contact's work, and the AE versus SDR versus ABM framing.

## First account: show the whole flow, then ask the send mode

If `preferences.send.mode` is null, show Brie the entire sequence for each picked contact (every step, its day, channel, subject and text, and the citations), then ask once: "Approve each email before it sends, or send automatically once the checks pass?" Save `send.mode` (`manual` or `auto`) and `send.mode_asked_on` with Apply Rep Feedback. She can change it on any later prompt.

## Sending (email only, Brie's connected Gmail)

1. Brie pastes each recipient's address. Put it in `send_queue` with `to_supplied_by: rep`. Never look up, guess, or construct an address, and never put it on a person card.
2. Run `python -m lint.send state/<account>.yml --draft <id> --gmail-connected`. It re-runs the full lint and prints the draft hash.
3. Manual mode: show Brie the exact text and hash. Send only after she approves that text; record `approved_by: rep` and `approved_hash`. Any edit needs a new approval.
4. Auto mode: send when the gate prints ALLOWED.
5. Send with the Gmail send tool (user-Gmail). Follow-ups go in the same thread. If Gmail is not connected or the tool fails, keep the draft and say so.
6. Only after the tool returns success, run `python -m lint.send state/<account>.yml --draft <id> --record-sent --message-id <id> --thread-id <id> --sent-at <ISO time>`. That logs the send and makes the account a Tracked Account. Never say "sent" without the tool's success.
7. LinkedIn steps: give Brie the copy to paste. The bot never sends LinkedIn.

## Output

The drafts, then a citation for every claim (fact id, source label, URL, date), the lint result, and what was sent (time in SGT, Gmail ids) or that nothing was sent and why. Then write the run log: `python -m lint.runlog state/<account>.yml`.
