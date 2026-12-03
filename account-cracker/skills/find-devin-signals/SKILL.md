---
name: Account Cracker - Find Devin Signals
description: >-
  Account Cracker bot only. Use when the rep asks why an account would use Devin
  now, wants the strongest timely evidence, or asks for a signal before any
  drafting, including "Why would DBS use Devin now?"
---
> Account Cracker bot only. If you are not the Account Cracker bot, do not run this skill.
> Folder: every relative path below (knowledge/, examples/, routines/, lint/, state/) is under `/home/ubuntu/repos/account-research-agent/account-cracker/`. Reread `/home/ubuntu/repos/account-research-agent/manuals/account-cracker.md` first.
> Live state: read and write `/home/ubuntu/repos/account-research-agent/account-cracker/state/` (`preferences.yml`, `rules.yml`, `<account-slug>.yml`, `track-state.yml`, `sent-log.yml`, `runs/`, `feedback-log.md`). The files under `examples/dry-run/workspace/` are a sample, never live state.
> Executable checks: `cd /home/ubuntu/repos/account-research-agent/account-cracker && /home/ubuntu/repos/account-research-agent/account-cracker-venv/bin/python -m lint.check state/<account-slug>.yml` checks the live record and drafts (caps come from `state/preferences.yml`); `/home/ubuntu/repos/account-research-agent/account-cracker-venv/bin/python -m lint.send state/<account-slug>.yml --draft <id> --gmail-connected` is the send gate; `/home/ubuntu/repos/account-research-agent/account-cracker-venv/bin/python -m pytest -q` checks the lint itself. A draft that fails `lint.check` is not ready and never sends. Never report a failed check as passed.

Detect and qualify signals. Do not write the email. Draft Outreach gets the qualified record later.

Read `knowledge/signal-windows.yml` and `knowledge/design-references.md`. The windows in `knowledge/signal-windows.yml` win over the Clay examples.

## For every candidate, record

- source URL (the document, not a section index) and its source label (`fetched`, `snippet`, or `link-only`)
- event date
- date checked
- expiry and recheck date
- type: `timing_trigger` or `initiative` (evidence of a real initiative)
- for a timing trigger, its `weight`
- the workflow it points at, a likely owner, and a pilot or outcome idea
- status and, if rejected, a short reason

## Qualify

Reject stale, mismatched, undated, or unsupported items. Do not pad the list. "Top" requires two independent URLs. Otherwise the tier is mid.

New leaders: a verified new CTO, CIO, or CISO is a timing trigger. Use the effective start date, not the announcement, when both exist. Weight is full for the first 60 days, then halves every 30 days (0.5 to day 90, 0.25 to day 120, 0.125 to day 150, 0.0625 to day 180), and is zero after 180, when the item is rejected as stale. It can lead and rank higher only when an accepted initiative links that person's remit to an engineering workflow Devin can actually take. Never set buying intent or budget from the job change. A CISO is treated the same way as a CTO or CIO; security itself still never opens a draft.

Job postings, from the Job Posting Language Signal pattern: the company name must match, the posting needs a role title, and the text needs a concrete phrase such as migration, migrating, regression tests, pull requests, or technical debt. The copy line is `you're hiring a …` and it blanks after 30 days. The evidence itself expires at 90 days. A generic careers sentence produces no clause.

Other initiatives stay current for 365 days and need a workflow. Security and regulation do not lead.

Confirm or revise the account fit (`strong`, `mid`, `weak`, with `fit_reason`) once the signals are in.

## Output

The strongest accepted signal, with its date, URL, source label, workflow, likely owner, and a concrete pilot or outcome. Then the rejected items and why. If nothing qualifies, say so and do not invent a weaker one.

`lint.check` and `pytest` cover these gates, including the leader decay. Which of two accepted initiatives is the better Devin story, beyond the date order, is your judgment. The outreach guide still says the newest eligible event leads.
