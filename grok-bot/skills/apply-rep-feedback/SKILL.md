---
name: Apply Rep Feedback
description: Use when the rep corrects a draft or a fact, sets a standing preference, or says to stop using a claim, including "Keep my emails under 80 words" and "stop using that outdated claim."
---

Decide what the rep meant, then write only that. Do not send anything.

## Three kinds

- **One-off.** "Make this one shorter." Change the draft in front of them. Do not change `preferences.yml` or `rules.yml`.
- **Preference.** Length, tone, format, language, signal count, case studies, depth, or a reusable writing rule. Save it. Bump `revision`. Leave every earlier preference in place.
- **Research correction.** "That claim is wrong or outdated." Set the fact to `pending_review` so drafts cannot cite it. Store the comment. Do not turn the comment into a fact. A replacement becomes eligible only when the rep points at a public https source and the quote is on that page. Until then the old fact stays out of outreach.

## Standing rules

A hard rule has to be enforceable: a first-email word cap, or a banned phrase. Store "keep my emails under 80 words" as `first emails under 80 words`. The parser makes that 79, the same way the app does. "Under" is exclusive.

"Be more punchy" is soft. Save it as an instruction and say there is no executable check.

When you add a hard rule, the lint already applies every enabled word cap and banned phrase. Add a test in `grok-bot/tests/` if the new rule needs a behavior the parser does not already cover. Show the next draft with the new rule and with the older preferences still set.

## Output

The kind you chose, what changed on disk, and what the next draft will do differently. Then run the lint.
