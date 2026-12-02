# Design references

These pages suggested patterns. They are not dependencies, and they do not override `rules/rep-rules.md`, `config/devin-outreach.md`, `config/drafts.yml`, or `config/signals.yml`. Nothing from Clay was installed.

## Job Posting Language Signal

Eric Nowoslawski, Clay marketplace, fetched 2026-12-02.
https://marketplace.clay.com/skills/job-posting-language-signal

Encoded in Find Devin Signals and `lint/qualify.py`:

- Match the posting to this company before writing a clause.
- Look for concrete phrases, including plural and gerund forms (migration, migrating, regression tests, regression testing).
- A copy-ready line names the role and stays blank once the posting is older than 30 days.
- A missing role, a missing phrase, or another company's posting produces no clause.
- The repo's engineering-hiring evidence window is still 90 days (`config/signals.yml`). The 30-day gate blanks the sentence. It does not delete a newer evidence record early, and it does not keep a posting past day 90.

## Specificity Rewrite

Eric Nowoslawski, Clay marketplace, fetched 2026-12-02.
https://marketplace.clay.com/skills/specificity-rewrite

Encoded in Draft Outreach and `lint/drafting.py`:

- A personalised line must share a real anchor with a verified fact.
- If it does not, leave the line blank and ask a question.
- A blank line is a pass, not a failed draft.

## Stale evidence

The expiry model is the repo, not a third-party score.

- New CTO, CIO, or CISO: timing trigger for 60 days from the effective start, then not a trigger, and rejected after 180 days (`config/signals.yml` `new_leader`).
- Other initiatives: current for 365 days (`agent/evidence_sources.py` `signal_recency`).
- Recheck date: 30 days from the check, or sooner if the item expires first.
- Security and regulation stay supporting context and never lead.

## Trigger to hypothesis

Jason Bay, 2024-10-15.
https://www.linkedin.com/posts/jasondbay_signals-and-triggers-are-the-holy-grail-activity-7251926039361196032-S3xp

The post's useful point: a trigger is a weak opener on its own. Go one layer down, to the team doing the work, and bring a hypothesis. Do not treat hiring or a job change as the message.

Encoded in Research Account, Map Buying Centre, and Crack an Account. A hypothesis needs team-level evidence (job posting, engineering talk, or technical blog) or an explicit verify-next step. A job change never becomes budget or buying intent.

## Warmth before cold

Clay, "Cold outbound to enterprise accounts", Sabrina Abdalla's sequence.
https://www.clay.com/blog/cold-outbound-enterprise-accounts

The useful point: know whether the account is already warm before writing a cold note, and let a later step write from a small packet.

Encoded as: Crack an Account checks `warm_path.status` before it recommends cold outreach. Fictional CRM cannot set that status to approved. The bot does not connect a CRM or an inbox.

## Separating research from writing

Copy.ai guide, cited by the owner as a design reference only.
https://www.copy.ai/guides/how-to-automate-account-and-contact-research-for-personalized-outreach-with-ai

The bot follows the owner's split: detect, qualify, then write from a small verified packet. That guide is not a source of claims, customers, or rules.
