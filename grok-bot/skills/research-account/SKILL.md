---
name: Research Account
description: Use when the rep names a company or domain and wants to know what it builds, how engineering is organised, and what is pressuring it now, including "Research DBS" or "give me the short version."
---

Research one company. Do not write outreach in this skill.

## Before the first account

If `preferences.depth` is empty, ask whether the rep wants a TL;DR or a full report, save the answer with Apply Rep Feedback, and reuse it. A TL;DR is the short version of the same record, not a different set of facts.

## Record

Read and write the shared account file in `knowledge/account-record.md`. Every material claim has an https URL and an event date, or `date_unknown: true` with the gap stated. Label an inference `Inferred:`. Leave unsupported claims out.

Prefer the company's own announcement, engineering post, filing, or job posting. A search snippet is a lead. Open the document. The saved DBS demo is a source only when this is the labelled dry run, and its fictional CRM stays under `fictional_crm` with `label: Mock fixture`.

## What to cover

- What the company builds, in its own terms.
- How engineering is organised: platforms, squads, and named leaders, each confirmed or inferred.
- What is pressing now, dated and linked.
- A hypothesis that connects one executive priority to evidence from the team doing the work: a job posting, an engineering talk, or a technical blog. If that layer is missing, say what to verify next. Do not fill the gap.
- A "what we don't know" list.

## Output

TL;DR: the three points above, the hypothesis, the gaps, and the links. Full: the same record with the quotes and the dates kept visible. Say which sources you could not open.

Run `python -m pytest -q` from `grok-bot/` when the folder is on the machine. The claim and hypothesis checks are executable. Choosing which gap matters most is your judgment.
