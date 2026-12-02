---
name: Find Devin Signals
description: Use when the rep asks why an account would use Devin now, wants the strongest timely evidence, or asks for a signal before any drafting, including "Why would DBS use Devin now?"
---

Detect and qualify signals. Do not write the email. Draft Outreach gets the qualified record later.

Read `knowledge/signal-windows.yml` and `knowledge/design-references.md`. The windows in `config/signals.yml` win over the Clay examples.

## For every candidate, record

- source URL (the document, not a section index)
- event date
- date checked
- expiry and recheck date
- type: `timing_trigger` or `initiative` (evidence of a real initiative)
- the workflow it points at, a likely owner, and a pilot or outcome idea
- status and, if rejected, a short reason

## Qualify

Reject stale, mismatched, undated, or unsupported items. Do not pad the list. "Top" requires two independent URLs. Otherwise the tier is mid.

First timing rule: a verified new CTO, CIO, or CISO in the first 60 days is a timing trigger. Use the effective start date, not the announcement, when both exist. After 60 days it is not a trigger. After 180 days it is stale. Rank it higher only when an accepted initiative links that person's remit to an engineering workflow Devin can actually take. Never set buying intent or budget from the job change. A CISO trigger is supporting context and cannot lead.

Job postings, from the Job Posting Language Signal pattern: the company name must match, the posting needs a role title, and the text needs a concrete phrase such as migration, migrating, regression tests, pull requests, or technical debt. The copy line is `you're hiring a …` and it blanks after 30 days. The evidence itself expires at 90 days. A generic careers sentence produces no clause.

Other initiatives stay current for 365 days and need a workflow. Security and regulation do not lead.

## Output

The strongest accepted signal, with its date, URL, workflow, likely owner, and a concrete pilot or outcome. Then the rejected items and why. If nothing qualifies, say so and do not invent a weaker one.

`python -m pytest -q` covers these gates. Which of two accepted initiatives is the better Devin story, beyond the date order, is your judgment. The outreach guide still says the newest eligible event leads.
