# Shared account record

Skills read and write one record per account, plus two files that survive across accounts. Keep them in the bot's private workspace. The copies under `examples/dry-run/workspace/` are the dry run, not live state.

Do not commit credentials, inbox mail, or a live CRM export.

## preferences.yml

Global. Starts from `knowledge/draft-defaults.yml` and the merged defaults (`email_signals: 1`, `include_case_studies: true`).

- `revision` increments when a preference is saved.
- `depth` is `tldr` or `full`, asked before the first research and then reused.
- `tone`, `length`, `language`, `subject_mode`, `days`, `email_signals`, `include_case_studies`, `lead_signal`.
- `track` holds the Track Accounts answers: industry, product category, what counts as a signal, roles, competitors, list source, and the routine confirmation fields.

## rules.yml

Standing rules. A hard rule is only a first-email word cap or a banned phrase, matching `agent/rep_rules.py`. Anything else is soft: the bot follows it, and the lint does not pretend to enforce it.

Starter hard rules, from `rules/rep-rules.md`:

- Every claim in a draft maps to a sourced fact id.
- No unverified numbers.
- Maximum first-email word count: 90, until the rep changes it.

"Under 80 words" is stored as `first emails under 80 words`, which the parser treats as 79.

## account.yml

- `account`: name, domain, legal name, industry, subsector, research date, `warm_path.status` (`approved` with a `path_id`, `none_found`, `public_only`, or `not_checked`).
- `claims[]`: id, section, claim, quote, url, event_date or `date_unknown: true`, date_checked, status (`eligible`, `pending_review`, `excluded`, `gap`), inference. An inference starts with `Inferred:`.
- `people[]`: id, name, given_name, title, centre, role_status (`confirmed`, `rep-confirmed`, `inferred`), remit fact or inference_reason, budget (`verified` with a fact, or `not_verified`). No email or phone.
- `signals[]`: qualified output. Source URL, event date, date checked, expiry, recheck date, type (`timing_trigger` or `initiative`), status, reject reason, workflow, copy clause or null, can_lead, buying_intent always null.
- `hypotheses[]`: confirmed or inferred ownership, team_evidence_ids or verify_next.
- `drafts[]`: channel, kind, text, fact_ids, signal_id, personalised_line.
- `fictional_crm`: only with `label: Mock fixture`, and `used_as_warm_path: false`.

## track-state.yml

Per account, `delivered_ids` gains an id only after that item was included in a roundup. The next scan skips those ids. An unchecked source stays a gap.
