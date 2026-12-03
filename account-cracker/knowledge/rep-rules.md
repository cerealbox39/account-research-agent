# Rep rules

Source of truth, copied from `rules/rep-rules.md` on `landing-design-pilot`, updated with Brie's decisions on 3 Dec 2026.
Length caps, banned words, no exclamation marks, source labels and the fit branch are executable. "Do not lead with security" is also executable, because the app's draft check rejects that lead. The other soft lines are prompt instructions.
A candidate does nothing until the rep approves it. Do not edit this copy to invent a new rule; approve changes through Apply Rep Feedback, which writes `state/rules.yml` and `state/preferences.yml`.

# Rep rules (version 2)

Hard rules are enforced by code. Soft rules are passed into the drafting prompt. A candidate does nothing until the rep approves it.

## Hard

- Every claim in a draft must map to a sourced fact id.
- Only `fetched` or `snippet` sources may back a draft claim. `link-only` never does.
- Do not include unverified numbers. Customer figures are quoted exactly from the live customer page fetched this run, with its URL.
- Lengths come from `state/preferences.yml` `lengths` (defaults: first email 60 to 90 words, Day 3 at most 70, Day 7 at most 60, LinkedIn message at most 70 words, connection note at most 300 characters). The rep can change them at setup or later.
- Banned words and phrases in `knowledge/banned-words.yml`, plus any the rep adds. No exclamation marks.
- Strong-fit accounts may lead with the matched proof figure. Mid- or weak-fit accounts lead with the focus signal and a pilot task, with no case-study figure.
- Day 3 closes by asking for 15 minutes this week.

## Soft

- Do not lead with security or regulation.
- For engineering owners and transformation champions, propose a concrete workflow or pilot when appropriate for the touch.
- For engineering owners and transformation champions at mid- or weak-fit accounts, lead with the focus signal and its engineering consequence. For executive sponsors at every fit level, follow the event starter with a business outcome and ask about priorities.
- Line 2 names one recurring piece of work this person likely owns. It does not have to be framed as a guess (Brie, 3 Dec). It must still be supported or phrased as a question when ownership is not sourced.
