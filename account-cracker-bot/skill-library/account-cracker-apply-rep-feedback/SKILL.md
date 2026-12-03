---
name: Account Cracker - Apply Rep Feedback
description: >-
  Account Cracker bot only. Use when the rep corrects a draft or a fact, sets a
  standing preference (lengths, sequence, send mode, banned words), or says to
  stop using a claim, including "Keep my emails under 80 words" and "stop using
  that outdated claim."
---
> Account Cracker bot only. If you are not the Account Cracker bot, do not run this skill.
> Folder: every relative path below (knowledge/, examples/, routines/, lint/, state/) is under `/home/ubuntu/repos/account-research-agent/account-cracker/`. Reread `/home/ubuntu/repos/account-research-agent/manuals/account-cracker.md` first.
> Live state: read and write `/home/ubuntu/repos/account-research-agent/account-cracker/state/` (`preferences.yml`, `rules.yml`, `<account-slug>.yml`, `track-state.yml`, `sent-log.yml`, `runs/`, `feedback-log.md`). The files under `examples/dry-run/workspace/` are a sample, never live state.
> Executable checks: `cd /home/ubuntu/repos/account-research-agent/account-cracker && /home/ubuntu/repos/account-research-agent/account-cracker-venv/bin/python -m lint.check state/<account-slug>.yml` checks the live record and drafts (caps come from `state/preferences.yml`); `/home/ubuntu/repos/account-research-agent/account-cracker-venv/bin/python -m lint.send state/<account-slug>.yml --draft <id> --gmail-connected` is the send gate; `/home/ubuntu/repos/account-research-agent/account-cracker-venv/bin/python -m pytest -q` checks the lint itself. A draft that fails `lint.check` is not ready and never sends. Never report a failed check as passed.

Decide what the rep meant, then write only that. Do not send anything from this skill.

## Three kinds

- **One-off.** "Make this one shorter." Change the draft in front of them. Do not change `preferences.yml` or `rules.yml`.
- **Preference.** Length caps, sequence, send mode, tone, format, language, signal count, case studies, depth, banned words, or a reusable writing rule. Save it. Bump `revision`. Leave every earlier preference in place.
- **Research correction.** "That claim is wrong or outdated." Set the fact to `pending_review` so drafts cannot cite it. Store the comment. Do not turn the comment into a fact. A replacement becomes eligible only when the rep points at a public https source and the quote is on that page. Until then the old fact stays out of outreach.

## Setup (first run, and any time Brie asks to change it)

Ask, then save:

- Sequence: how many emails and how many LinkedIn messages, how many days apart, and what each one should cover. Save as `preferences.sequence` (each step: `step`, `day`, `channel`, `kind`, `covers`) and set `sequence_confirmed: true`. Suggested default: Day 0 email, Day 0 LinkedIn connection note, Day 3 email (different problem or customer, 15 minutes this week), Day 7 email (one short priority or referral question).
- Lengths: offer the defaults (first email 60 to 90 words, Day 3 at most 70, Day 7 at most 60, LinkedIn message at most 70 words, connection note at most 300 characters). Save any change under `preferences.lengths` and set `lengths_confirmed: true`. The lint reads the caps from there.
- Send mode is asked later, on the first account with drafts, after Brie has read the whole sequence: `manual` (approve each email) or `auto`. Save `send.mode` and `send.mode_asked_on`.

Brie can change any of these on a later prompt. Save it the same way and say what changes from the next draft.

## Standing rules

A hard rule has to be enforceable: a first-email word cap, a length cap in `preferences.lengths`, or a banned word or phrase. Store "keep my emails under 80 words" as `first emails under 80 words`. The parser makes that 79, the same way the app does, and also sets `lengths.first_email_max_words: 79`. "Under" is exclusive. A later lengths change supersedes older cap rules.

Add a banned word to `preferences.banned_extra` (or as a banned-phrase rule). The starter list is `knowledge/banned-words.yml`.

"Be more punchy" is soft. Save it as an instruction and say there is no executable check.

Do not add a rule that conflicts with a protected check: sourced claims, no unverified numbers, no security lead, no exclamation marks, the source labels, the send gate. Say which one it conflicts with.

When you add a hard rule, the lint already applies it. Add a test in `tests/` if the new rule needs a behavior the parser does not already cover. Show the next draft with the new rule and with the older preferences still set.

## Output

The kind you chose, what changed on disk, and what the next draft will do differently. Then run the lint. Log it in `state/feedback-log.md`.
