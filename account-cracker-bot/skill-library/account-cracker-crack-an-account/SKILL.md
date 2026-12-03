---
name: Account Cracker - Crack an Account
description: >-
  Account Cracker bot only. Use when the rep wants the full pass for one
  account, including "Crack DBS and get outreach ready." Research, the contact
  list for her to pick from, signals, the sequence, and gated sending in one
  run.
---
> Account Cracker bot only. If you are not the Account Cracker bot, do not run this skill.
> Folder: every relative path below (knowledge/, examples/, routines/, lint/, state/) is under `/home/ubuntu/repos/account-research-agent/account-cracker/`. Reread `/home/ubuntu/repos/account-research-agent/manuals/account-cracker.md` first.
> Live state: read and write `/home/ubuntu/repos/account-research-agent/account-cracker/state/` (`preferences.yml`, `rules.yml`, `<account-slug>.yml`, `track-state.yml`, `sent-log.yml`, `runs/`, `feedback-log.md`). The files under `examples/dry-run/workspace/` are a sample, never live state.
> Executable checks: `cd /home/ubuntu/repos/account-research-agent/account-cracker && /home/ubuntu/repos/account-research-agent/account-cracker-venv/bin/python -m lint.check state/<account-slug>.yml` checks the live record and drafts (caps come from `state/preferences.yml`); `/home/ubuntu/repos/account-research-agent/account-cracker-venv/bin/python -m lint.send state/<account-slug>.yml --draft <id> --gmail-connected` is the send gate; `/home/ubuntu/repos/account-research-agent/account-cracker-venv/bin/python -m pytest -q` checks the lint itself. A draft that fails `lint.check` is not ready and never sends. Never report a failed check as passed.

Run the other skills in order, on one record. This is the end-to-end workflow. The other seven stay callable on their own.

1. Research Account. Ask TL;DR or full if depth is not saved, and ask the setup questions (sequence and lengths) if they are not confirmed.
2. Map Buying Centre. Return the full list (budget owners, champions, each one's likely direct reports labelled confirmed or predicted, others) and ask Brie who to email. Do not pick for her. Wait for `selected_contacts`.
3. Find Devin Signals.
4. Read `warm_path` before any cold recommendation.
   - `approved` with a path id: prepare the warm note. Do not start with cold.
   - `none_found` or `public_only`: a cold sequence is the next move.
   - `not_checked`: stop and say the warm path was not checked.
   - Fictional CRM, labelled Mock fixture, is never an approved path.
5. Draft Outreach for the contacts Brie picked, from the qualified packet only, with customer proof fetched live this run.
6. If this is the first account with drafts (`preferences.send.mode` is null), show the whole sequence flow and ask: approve each email before it sends, or send automatically. Save the answer.
7. Send only through Draft Outreach's sending steps and the `lint.send` gate. A failing draft never sends. LinkedIn stays copy-only.
8. Write the run log: `python -m lint.runlog state/<account>.yml`.
9. Recommend one next move and ask what to change.

## Views

Same record, three wrappers:

- AE: the budget owners and champions, the outcome question, and whether a warm path exists.
- SDR: the sources with their labels, the remit, and the sequence to send. No extra facts.
- ABM: the account story and the missing team-level evidence.

## Stop

Say exactly what was sent (time in SGT and Gmail ids) and what was not, and why. Point at the lint result and the run log path. If emails were sent, say the account is now a Tracked Account and that replies will come back as drafts for Brie once the reply-and-sequence watch routine is approved.
