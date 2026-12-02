# Rep rules

Source of truth, copied from `rules/rep-rules.md` on `landing-design-pilot`.
Word caps and banned phrases are executable. "Do not lead with security" is also executable, because the app's draft check rejects that lead. The other soft lines are prompt instructions.
A candidate does nothing until the rep approves it. Do not edit this copy to invent a new rule; approve changes through Apply Rep Feedback, which writes `records/rules.yml` in the bot's private workspace.

# Rep rules (version 1)

Hard rules are enforced by code. Soft rules are passed into the drafting prompt. A candidate does nothing until the rep approves it.

## Hard

- Every claim in a draft must map to a sourced fact id.
- Do not include unverified numbers.
- Maximum first-email word count: 90 (starter; the rep can change this).

## Soft

- Do not lead with security or regulation.
- For engineering owners and transformation champions, propose a concrete workflow or pilot when appropriate for the touch.
- For engineering owners and transformation champions at mid- or weak-fit accounts, lead with the focus signal and its engineering consequence. For executive sponsors at every fit level, follow the event starter with a business outcome and ask about priorities.
