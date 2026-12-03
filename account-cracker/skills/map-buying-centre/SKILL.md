---
name: Account Cracker - Map Buying Centre
description: >-
  Account Cracker bot only. Use when the rep asks who to speak to, who owns the
  budget, who would champion Devin, or who reports to them, including "Who
  should I speak to at DBS about Devin?"
---
> Account Cracker bot only. If you are not the Account Cracker bot, do not run this skill.
> Folder: every relative path below (knowledge/, examples/, routines/, lint/, state/) is under `/home/ubuntu/repos/account-research-agent/account-cracker/`. Reread `/home/ubuntu/repos/account-research-agent/manuals/account-cracker.md` first.
> Live state: read and write `/home/ubuntu/repos/account-research-agent/account-cracker/state/` (`preferences.yml`, `rules.yml`, `<account-slug>.yml`, `track-state.yml`, `sent-log.yml`, `runs/`, `feedback-log.md`). The files under `examples/dry-run/workspace/` are a sample, never live state.
> Executable checks: `cd /home/ubuntu/repos/account-research-agent/account-cracker && /home/ubuntu/repos/account-research-agent/account-cracker-venv/bin/python -m lint.check state/<account-slug>.yml` checks the live record and drafts (caps come from `state/preferences.yml`); `/home/ubuntu/repos/account-research-agent/account-cracker-venv/bin/python -m lint.send state/<account-slug>.yml --draft <id> --gmail-connected` is the send gate; `/home/ubuntu/repos/account-research-agent/account-cracker-venv/bin/python -m pytest -q` checks the lint itself. A draft that fails `lint.check` is not ready and never sends. Never report a failed check as passed.

Build the contact list for one account. Do not enrich contacts, do not look up email addresses, and do not draft outreach. Brie picks who to email.

## Who to list, in this order

1. Budget owners: the CIO, the CTO, or the Chief Engineering Officer if the company has one (`bucket: budget_owner`). Budget itself stays `not_verified` unless a source says they control spend. Never infer budget or buying intent from a title or a job change.
2. Champions: people who carry a pilot upward, such as a Chief Transformation Officer, Chief Data and Transformation Officer, Head of AI, AI Centre of Excellence lead, or Head of Innovation (`bucket: champion`).
3. Likely direct reports of each budget owner and each champion (`bucket: direct_report`, `reports_to: <their id>`). Label each `report_status: confirmed` only when a public page or a job post states the reporting line (`reports_to_fact_id`), otherwise `predicted`, always with `report_reason`. A predicted role with no name found stays on the list as `name: null`, `name_status: not_found`, and the title. If you find none, write `direct_reports_gap` on that leader with what to verify next.
4. Anyone else who matters (for example a COO who owns the operations outcome, or a risk lead) as `bucket: other` with `why`. If a title would put someone in budget owner or champion but you list them elsewhere, add `bucket_reason`.

Search results for LinkedIn profiles may give a name and title; record the URL and label the person predicted until a company page confirms the role. Exchange filings and annual reports usually stop at board and C-level; say so when below-board roles are missing.

## Confirmed versus predicted

- `confirmed` or `rep-confirmed` requires a sourced, non-inference remit fact and a public https URL.
- `inferred` or `predicted` requires `inference_reason`. Say what is missing, usually the reporting line or a page that states the remit.
- A card that is a sentence, a headcount, or a URL instead of a name and title is dropped (a nameless predicted direct report is the one exception). The lint uses the same name-and-title check as the app.
- No email address and no phone number, even if a page shows one.

## Hypothesis

Connect the executive's confirmed priority to team-level evidence (job posting, engineering talk, technical blog). If you cannot, leave `team_evidence_ids` empty and fill `verify_next`.

## Output

One list, grouped as above: budget owners, champions, then each one's direct reports, then others. For each person: name (or "name not found"), title, group, confirmed or predicted with the reason, why they matter, and what to check next. Do not mark a top contact or recommend one person. End by asking Brie who she wants to email, and save her picks as `selected_contacts` with `selected_by: rep`. State that no contact was enriched and no address was looked up.
