# Shared account record (schema version 2, 3 Dec 2026)

Skills read and write one record per account, plus files that survive across accounts. Keep them in the bot's private workspace (`state/`). The copies under `examples/dry-run/workspace/` are the dry run, not live state.

Do not commit credentials, inbox mail bodies, or a live CRM export.

## preferences.yml

Global. Defaults in `lint/prefs.py`.

- `revision` increments when a preference is saved.
- `depth` is `tldr` or `full`, asked before the first research and then reused.
- `tone`, `length`, `language`, `subject_mode`, `days`, `email_signals`, `include_case_studies`, `lead_signal`.
- `lengths`: `first_email_min_words` (60), `first_email_max_words` (90), `day3_max_words` (70), `day7_max_words` (60), `linkedin_message_max_words` (70), `connection_note_max_chars` (300). The lint reads every cap from here. `lengths_confirmed` is true once Brie answered at setup.
- `sequence[]`: `step`, `day`, `channel` (`email` or `linkedin`), `kind`, `covers`. Suggested default: Day 0 email, Day 0 LinkedIn note, Day 3 email, Day 7 email. `sequence_confirmed` is true once Brie answered at setup.
- `send`: `mode` (`null` until asked, then `manual` or `auto`), `mode_asked_on`, `channel: gmail`, `linkedin: copy_only`.
- `banned_extra[]`: rep-added banned words on top of `knowledge/banned-words.yml`.
- `track` holds the Track Accounts answers: industry, product category, what counts as a signal, roles, competitors, list source, and the routine confirmation fields.

## rules.yml

Standing rules. A hard rule is a first-email word cap or a banned phrase, matching `agent/rep_rules.py`. Anything else is soft: the bot follows it, and the lint does not pretend to enforce it. A word-cap rule also sets `lengths.first_email_max_words`; a later lengths change disables older cap rules (`superseded_by`).

"Under 80 words" is stored as `first emails under 80 words`, which the parser treats as 79.

## <account>.yml

- `account`: name, domain, `email_domains[]` (aliases Brie confirmed), legal name, industry, subsector, `research_date` (the run date), `fit` (`strong`, `mid`, `weak`) with `fit_reason`, `warm_path.status` (`approved` with a `path_id`, `none_found`, `public_only`, or `not_checked`).
- `claims[]`: id, section (`customer_proof` for Devin customer results), claim, quote, url, event_date or `date_unknown: true`, date_checked, `source_label` (`fetched` = full page opened, `snippet` = search excerpt, `link-only` = not opened; only fetched and snippet can back a draft), status (`eligible`, `pending_review`, `excluded`, `gap`), inference. An inference starts with `Inferred:`.
- `proof_search[]`: this run's live proof lookups. `{source: devin_customers, url, date, status}` and `{source: web_search, query: "Devin <Company>", date, status}`. Status `ok`, `empty`, or `blocked`.
- `people[]`: id, name, given_name, title, `bucket` (`budget_owner` = CIO, CTO or Chief Engineering Officer; `champion` = e.g. Chief Transformation Officer, Head of AI; `direct_report`; `other`), `bucket_reason` when the bucket differs from the title, centre (writing angle: `problem_owner`, `technical_evaluator`, `transformation`, `risk_evaluator`), role_status (`confirmed`, `rep-confirmed`, `inferred`, `predicted`), remit fact or inference_reason, budget (`verified` with a fact, or `not_verified`). Budget owners and champions need direct reports or a `direct_reports_gap`. A direct report has `reports_to`, `report_status` (`confirmed` with `reports_to_fact_id`, or `predicted`), `report_reason`, and either a name card or `name: null` with `name_status: not_found`. No email or phone.
- `selected_contacts[]`: `{id, selected_by: rep}`. Brie picks from the full list. No `top_contact`.
- `signals[]`: qualified output. Source URL, event date, date checked, expiry, recheck date, type (`timing_trigger` or `initiative`), `weight` for leaders, status, reject reason, workflow, copy clause or null, can_lead, buying_intent always null.
- `hypotheses[]`: confirmed or inferred ownership, team_evidence_ids or verify_next.
- `drafts[]`: id, recipient_id, channel, kind (`first_email`, `follow_up`, `linkedin_note`, `linkedin_message`), step, subject, text, fact_ids, signal_id, personalised_line, `use_cases`, `context`, include_case_study.
- `send_queue[]`: `{draft_id, to, to_supplied_by: rep, approved_by, approved_hash}`. `to` is only ever an address Brie pasted. `approved_hash` is the hash `lint.send` printed for the exact text she approved.
- `fictional_crm`: only with `label: Mock fixture`, and `used_as_warm_path: false`.

## track-state.yml

- `accounts.<slug>.delivered_ids`: an id is added only after that media item was included in a roundup. The next scan skips it. An unchecked source stays a gap.
- `tracked_accounts.<slug>`: every account with a sent email. `threads[]` per contact: `thread_id`, `status` (`active`, `replied`, `stopped`, `wrong_person`, `completed`), `steps_sent`, `due` per step, `last_checked`, `reply_tag`.

## sent-log.yml and runs/

- `sent-log.yml` `sends[]`: one row per send the Gmail tool confirmed (message and thread ids).
- `runs/<date>-<account>.md`: the run log with a replay snapshot.
