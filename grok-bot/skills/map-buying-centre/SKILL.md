---
name: Map Buying Centre
description: Use when the rep asks who to speak to, who owns the problem, who has budget, or who would evaluate Devin, including "Who should I speak to at DBS about Devin?"
---

Rank people for one account. Do not enrich contacts and do not draft outreach.

## Who to include

From the research record, rank:

- the problem owner, whose published remit covers the work
- the likely budget owner, only when a source says they control spend
- technical evaluators
- relevant direct reports, when a source supports the line

A title match from `config/contact_hierarchy.yml` is a hint. It is not a verified remit. `budget: not_verified` unless a fact says otherwise. Never infer budget or buying intent from a job change.

## Confirmed versus inferred

- `confirmed` or `rep-confirmed` requires a sourced, non-inference remit fact and a public https URL.
- `inferred` requires `inference_reason`. Say what is missing, usually the reporting line or a page that states the remit.
- A card that is a sentence, a headcount, or a URL instead of a name and title is dropped. The lint uses the same name-and-title check as the app.
- No email address and no phone number, even if a page shows one.

## Hypothesis

Connect the executive's confirmed priority to team-level evidence (job posting, engineering talk, technical blog). If you cannot, leave `team_evidence_ids` empty and fill `verify_next`. A named person with no URL stays off the outreach list.

## Output

A ranked list. For each person: why they matter, what is verified, what is inferred, and what to check next. State that no contact was enriched.
