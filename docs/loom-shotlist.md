# Loom shot list — prep only

Use this with the [timed narration](loom-script.md). Capture only after the UI is ready and COS confirms. No Loom recording or submission in this handoff.

## Before capture

- Rehearse on the final demo build with `send_mode: dry_run`. Show the dry-run badge and local output, never a connected inbox. Hide credentials, real contacts, browser notifications, and personal paths. Keep the fictional-data label visible; `.example` citations are fixture references, not live pages.
- Prepare three states: the Meridian Bank warm fixture; a Meridian Bank no-path variation with the connector removed and no confirmed Cognition partner, keeping the evidence and deal-size band unchanged; and a smaller fictional account with a direct route and both draft formats. Use the shipped fixture names and commands once verified. Don’t film a missing flow as if it works.
- Prepare the smaller account’s pre-edit draft, a clean rule-approval state, and an offline replay cache for the **approved** rule version. Test that the regenerated email and matching offline result are comparable. Use two matching-state runs for the trace comparison, not the before- and after-approval runs.

## Capture sequence

| Section | Shot and action | Hold on / verify |
| --- | --- | --- |
| 01 · Approach | Start screen → open a prepared account result. | One account input; verdict and specific hook. |
| 02 · Large, warm | Meridian Bank research → open evidence details → buying centre → route. | Dated fictional sources for the migration; interest-posting pilot; Linh’s role; deal-size placeholder banner; Maya’s qualification. |
| 02 · Warm send | Open the connector note and forwardable blurb → checks → approve dry run → cut to local outbox and send log. | Two separate messages; dry-run mode; `outbox/<run_id>/` and `runs/<run_id>/sent-log.yml`; no delivery. |
| 03 · Large, no path | Cut to the prepared no-path variation; open Find a path and then the cold draft. | Same evidence and deal-size band; actions to add a connector and rerun, paths checked, Northstar as partner to recruit only; “FALLBACK: cold, no warm path found”; no implied intro and no draft to Northstar. |
| 04 · Smaller, direct | Open the direct email and LinkedIn drafts. Edit the email to put the pilot question before optional proof. | Same focus signal, channel-specific copy, clear before/after edit. |
| 04 · Feedback | Submit feedback → show pending candidate → approve → regenerate the direct email. | No active rule change before approval; approved version in force; pilot question earlier, source and hook intact. |
| 04 · Offline | Cut to terminal: `agent run "<smaller fixture name>" --offline`, then `agent diff-runs <matching_run_id> <replay_run_id>`. Open the final draft and relevant trace sections. | No live requests; route and cached draft match the approved state; RULES hash agrees. Run IDs need not match. |
| 05 · Build | Open `runs/<run_id>/trace.json`, then the relevant core functions and files. | Trace is the decision record. Highlight `config/signals.yml`, `config/routing.yml`, `config/run.yml`, `rules/rep-rules.md`, `knowledge/positioning.md`, and the snapshot cache; point out rules versus model work. |

## Readiness at drafting

At base commit `57f4f77`, the repository has the CLI and trace scaffold, configuration, and fictional Meridian warm-path source YAML under `snapshots/meridian-bank-fixture-src/` plus the fake `data/connections/Connections.csv`. `agent run "Meridian Bank" --offline` sets the trace mode; it does not yet load and replay those sources. `agent show` and `agent diff-runs` can inspect scaffold traces, but they don’t demonstrate a completed pipeline. Research and source clients, contacts and evidence, route and alternate case, drafting, checks and dry-run send, feedback and rule approval, cached replay, and `agent serve` UI are not end-to-end at this revision. The smaller fixture and the no-path variation aren’t shipped in this checkout. Confirm that these gaps are closed, and that the commands and screen labels in the shot list match the final build, before capturing.
