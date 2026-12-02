---
name: Track Accounts
description: Use when the rep asks for a media rundown or new public mentions of tracked accounts, including "Run this week's media rundown for my tracked accounts."
---

A private skill. It is not a scheduled routine. The routine lives in `routines/weekly-media-rundown.md` and stays off until the owner confirms it.

Test this skill manually on DBS before anyone enables that routine. Confirm the tracked-list source, the day, the time zone, and the private destination first. Do not enable the routine yourself.

## Before the first run

Ask, then save on `preferences.track`:

- which industry and product category we sell into
- what counts as a signal
- which roles or teams matter
- which competitors to watch

Reuse those answers. Read the live tracked list if the bot is actually connected to it. If it is not, use `examples/sample-tracked-accounts.yml`, say it is a sample, and record that gap. Do not describe the sample as the rep's live list.

## What to look for

New webinars, podcasts, recorded talks, executive interviews, and public X posts by or about the company and its people. Prefer the saved roles, signals, category, and competitors. Ignore items already in `track-state.yml` for that account.

Open the transcript, captions, video, or public audio when you can. If you cannot, use show notes and say that. Never invent a quote or a timestamp. If X or another source was not checked, report that gap. Do not say there was no news.

Run each finding through Find Devin Signals: URL, event date, date checked, expiry, recheck, type, and a reject reason when it fails. A buying signal and an inference stay in different sentences.

## Output

One private roundup, one section per account. For a recording: 3–6 takeaways only where the source supports them, category and competitor mentions with sentiment, short verified quotes with timestamps only when a transcript or audio supplied them, the dated link, and why it matters. For an X post: author, date, short excerpt, link, relevance.

If the scan was complete and nothing new was found, one line is enough. If a source was skipped, name it.

After the roundup is delivered, add those item ids to `track-state.yml`. A rejected or unchecked item is not delivered.

`python -m pytest -q` checks dedupe and the "not checked" gap.
