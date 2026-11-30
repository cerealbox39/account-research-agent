# Shared core API

Import from `agent.core`. The CLI and UI use the same local functions. `record` means a JSON-compatible dictionary (`Record` in type annotations), and `trace` is the existing `runs/<id>/trace.json` record.

## Accounts, runs, and contacts

The CLI's `agent loop "UOB" --offline` calls `start_run` to replay the pipeline through drafts using local snapshots. With terminal input it then calls `run_checks` for the selected contact and touch and requires explicit warning acknowledgements and approval before calling `send` in `dry_run` mode. It offers optional `record_outcome` for a simulated send and `submit_feedback` for pending rule proposals. Offline feedback requires a matching snapshot and never falls back to live. With non-terminal input, the loop stops after drafts.

| Signature | Arguments and return | Status |
|---|---|---|
| `search_accounts(query, *, offline=False, max_spend=None)` | Company name or domain; returns ranked candidates `[{name, domain, url}]`, optionally with `legal_name`, `abbreviation`, `display_name`, and `legal_name_url`. Keep using `name` to start research and fall back to it for display when those fields are absent. An exact domain can be picked directly. Offline name searches require a cached result. | **Implemented** · 02 |
| `start_run(company, *, domain=None, offline=False, max_spend=None, view="ae")` | Optional picked domain, research USD cap, and `ae`, `sdr`, or `abm` view. Returns `(run_id, trace)` after saving. `RunStepError` exposes `run_id` and `step` for a failed, saved run. Runs through drafts for routed contacts regardless of signal strength (`brief_only` remains as a route classification but no longer suppresses drafting); `abm` view remains brief-only. | **Implemented** · 02–06; extended 07–08 |
| `list_runs(*, limit: int \| None = None) -> list[dict]` | Local saved runs, most recently updated first. `GET /api/runs?limit=N` returns the same array. Omit the limit for all readable runs, or use zero for an empty list. | **Implemented** |
| `evidence_summary(trace)` | Read the run's ranked `cards` (each with dated `sources`), `dropped`, `signal_score`, `drafts_enabled_by_default`, `verdict`, `lookalike`, public `tech_stack` lifecycle, supporting `regulatory_context`, `ai_footprint` (angle and dated sources), and `source_health` without fetching or changing the trace. A card is `top` when two or more independent sources agree; independent means distinct documents of different types, not distinct publishers, per SPEC.md (a job post plus an annual-report line counts as two). | **Implemented** · 04 |
| `load_trace(run_id)`, `save_trace(trace)` | Read the named run's trace; save by `trace["run_id"]` and return `None`. | **Implemented** · 01 |
| `export_run(run_id, *, format="md") -> str` | Render saved trace content as Markdown (`md`) or CSV (`csv`); returns the text without fetching, sending, or writing. Dated facts retain their source URL and event date. The CLI writes this text to `outbox/<id>/export.<format>`; `--format clipboard` additionally copies Markdown, or prints it if the clipboard is unavailable. | **Implemented** · 07 export only |
| `company_summary(trace)` | Returns `{account_details, annual_revenue, why_now, deal_band, sections, what_we_dont_know, source_health, tech_stack, recent_news, partners, proprietary_info, crm}`. Use `account_details` for the brief header: `industry`, `hq_location`, `employee_count`, and `funding_stage`. Each is the latest dated `{value, claim, url, event_date}` or `null` (display Unknown or blank, including for older traces without these facts). Employee counts are integers; other values are strings. A funding stage is never inferred from industry or the absence of funding news. `partners` is a display-only list of `{name, role, claim, url, event_date, on_devin_partner_list: bool, devin_partner_id: str | null}` extracted from sourced facts on both live and offline paths (cross-checked against `config/partners.yml`); partner-path routing rules are unchanged. Other sections still map headings to lists of `{claim, url, event_date}`. | **Implemented** · 02 |
| `contact_summary(trace: Record) -> Record` | Returns `{buying_centres, missing_roles, direct_reports, partner_evidence}`: grouped contact records, missing role labels, predicted child IDs keyed by manager ID, and saved account-specific partner evidence. | **Implemented** · 03; extended with partner evidence |
| `add_contact(trace, name, title, url=None, *, connector=False)` | Adds a rep-supplied role, initially predicted; returns the contact. No email or phone. | **Implemented** · 03 |
| `set_included(trace, contact_id, included)`, `verify_contact(trace, contact_id)` | Change plan selection (boolean) or mark a known role rep-confirmed; return the updated contact. Connectors may also be selected into the outreach plan (`include_in_plan: true`) and count as selected outreach targets while remaining intro/routing paths. These and `add_contact` mutate the passed trace; call `save_trace` to persist. | **Implemented** · 03 |
| `reroute(run_id, *, band=None, reason=None)` | Reuse saved research and current connector settings without fetching or regenerating. An explicit `small`, `medium`, `large`, or `unknown` override requires a reason and is logged as REP in `deal_size.override`. Returns saved `{name, reason, actions, cold_fallback}`. | **Implemented** · 05 |

The trace adds `research_date` (ISO YYYY-MM-DD) and `inactive_evidence` (array). Live runs record their start date; offline runs use the recorded snapshot date. The 12-calendar-month cutoff is inclusive. Old traces use the existing `evidence_clock` to label citation dates when present, but their scores are context only: even when citations are current, the score may depend on older, uncited documents. Rerun research to rank those signals or regenerate drafts.

`evidence_summary(trace)` and `GET /api/runs/{run_id}` (at `evidence.inactive_evidence`) expose inactive rows with `id`, `signal`, `claim`, `url`, `event_date` (null when undated), and citation `recency` (`stale`, `undated`, or `future`; citations from rejected cards can also be `current` or `unknown`). Render them separately from ranked cards and draft focus choices. Rows in `tech_stack`, `regulatory_context`, and `ai_footprint.sources` also carry `recency` (including `current`). Inactive company section rows may carry `recency`; inactive hooks move to `sections["Historical context"]` and never headline the brief. Cited industry and HQ context may have a null `event_date` when replayed without a supported date; exports mark it undated.

**Competitive intel:** In live and offline runs, `ai_footprint.tools` lists all detected AI coding tool mentions, including inventory, planned use, and generic AI coding assistant mentions. `devin_position` is `complements` only when current evidence explicitly links use or adoption to a named coding assistant in the same clause. It is `unknown` for mentions without that link (including future plans or use of a different tool), or `replaces` when no AI coding tool is mentioned in the sources. `devin_position_basis` explains the verdict. No detection is not proof of absence. The separate `angle` retains its existing meaning.

The existing `GET /api/runs/{run_id}` response exposes the partner list at `contacts.partner_evidence`; no new endpoint is required. The saved trace stores the same list in the additive top-level key `partner_evidence`. Older traces and traces that have not completed partner research return `[]`.

**Run history:** Each row is `{run_id, company, domain, mode, view, updated_at, deal_band, route, signal_count, contact_count, draft_count}`. `updated_at` is the trace's last file-write time in UTC ISO 8601; ties sort by run ID. Counts describe the saved trace; valid partial runs are included and unreadable traces are skipped.

### Detailed report fields (GET /api/runs/{run_id})

This is an additive view of the existing run, with no additional request or provider calls. `company`, `evidence`, and `contacts` come from the corresponding Core summary functions.

`company_summary(trace)` exposes the optional `company.legal_name`, `company.abbreviation`, `company.display_name` and `company.legal_name_url` from `trace.company_identity`. The legal name keeps the sourced corporate suffix. An abbreviation must be stated in the source or match the legal name's initials and a known name or domain label. `display_name` is the legal name with the abbreviation in parentheses when available; e.g. `United Overseas Bank Limited (UOB)`. The identity comes from matching first-party research text or a sourced search candidate; new financial-statement services facts can also include the full `legal_name`. If evidence is unavailable or the run is older, the UI falls back to the saved account name. This does not change the account name used for research or drafting.

`company.partners[]` (Existing partners) includes sourced rows with role `technology partner`, `cloud`, `delivery partner`, or `SI`, plus sourced partners with an event date in the inclusive 12-calendar-month window ending on `research_date` (or the saved `evidence_clock` date for older traces). A year alone is not treated as a dated event. Future-dated rows are excluded when that reference is available. Without a reference date, only the technology roles qualify. The filter does not change `contacts.partner_evidence` or routing.

| JSON path | Type and meaning | UOB example |
|---|---|---|
| `company.annual_revenue` | `{value: number, display: string, currency: string, period: string, claim: string, url: string, event_date: YYYY-MM-DD \| null, recency: "current" \| "stale" \| "undated" \| "future" \| "unknown", estimated: boolean} \| null`. Source-required annual revenue or bank total annual income extracted deterministically from fetched sources (never invented or inferred; quarterly-only figures and non-revenue metrics like profit/AUM/funding are rejected). `value` is the full numeric amount (`13808000000`), `currency` is ISO 4217 (`"SGD"`, `"USD"`, etc.), `period` is the stated annual period (`"FY2026"`, `"FY25"`, `"2025"`, `"TTM"`, `"ARR"`, or `"Annual"`). `estimated: true` marks approximate/estimated/projected figures; `event_date: null` with `recency: "undated"` marks undated figures. Stored at `trace.annual_revenue` for new runs; older traces fall back to scanning saved sourced facts. | `S$13,808 million` (`13808000000`, `SGD`, `FY2025`, `null`, `undated`, `estimated: false`) |
| `company.why_now[]` | `{trigger: "outage_incident" \| "ai_investment" \| "funding_round" \| "leadership_change" \| "legacy_migration_hiring", label: string, text: string, claim: string, url: string, event_date: YYYY-MM-DD, recency: "current" \| "unknown"}`. Up to 5 dated, source-required plain-sentence trigger bullets (undated, future, and stale items older than 12 months before the research date are excluded; distinct trigger types prioritized first, newest first, max one bullet per `(url, trigger)`). Stored at `trace.why_now` for new runs; `company_summary` merges saved `trace.why_now` with dated trigger facts from `trace.facts`. Existing `company.sections["Current pressure"]` and `company.sections["Non-obvious hook"]` stay intact. | JBoss and WebSphere platform modernisation hiring (`legacy_migration_hiring`, `2026-11-16`) |
| `company.tech_stack[]` | `{name: string, claim: string, url: string, event_date: YYYY-MM-DD \| null, lifecycle: {claim: string, url: string, event_date: YYYY-MM-DD} \| null}`. One explicit mention per detected technology or named technology initiative, sorted by name; prefers dated mentions. It does not prove current usage. The same rows are stored at `trace.tech_stack` for new runs; older runs fall back to saved sourced facts. Existing `evidence.tech_stack` remains the separate public lifecycle list. | `IBM WebSphere`, `Red Hat JBoss EAP` |
| `company.recent_news[]` | `{fact_id: string, claim: string, url: string, event_date: YYYY-MM-DD}`. Unique dated pressure, hook, funding, evidence and news facts, newest first then by fact ID. Only items from the last 12 months before the research date; excludes undated, future and older facts and unrelated CRM and public lifecycle facts. `news` facts (`f_news_*`, with `topic`: `quarterly_results` \| `ai_rollout` \| `product_launch`) come from one Exa `category: "news"` search for "<account> latest news" with `startPublishedDate` set 12 months before the research date; a missing offline snapshot skips it (`exa_news_search` source `skipped`). | JBoss and WebSphere hiring in the careers source dated `2026-11-16` |
| `company.what_we_dont_know[]` | Existing `string[]` of missing research sections and open questions, now also reporting absent technology or dated activity. | `"What capacity or budget is available for a pilot?"` |
| `company.crm.relationships[]` | Existing `{name, role, status, owner}` strings plus `flags`, `event_attendance`, `trials`, `rep_notes` (all `string[]`), `product_usage: string \| null`, `label: "Mock fixture" \| "Local CRM"`. Status stays `past_champion \| current_user \| replied`. | Devon Lim / Demo solutions engineer / `current_user` / Mock fixture |
| `company.crm.prior_touches[]` | `{date: YYYY-MM-DD, type: string, owner: string, what: string, outcome: string, contact: string \| null, label: "Mock fixture" \| "Local CRM"}`, newest first. | `2026-09-10`, Workshop, Demo solutions engineer, Sandbox enabled., Devon Lim, Mock fixture |
| `evidence.lookalike_rows[]` | Zero or one row, identical to `evidence.lookalike` when matched; the singular field is still nullable. Existing `{name, url, why, label, strength}` strings stay intact. Add `mock_why`, `work_summary`, `impact`, `deal_size` (`string \| null`), `work_date: YYYY-MM-DD \| null`, `status: "ongoing" \| "paused" \| null`, `mock_label: "Mock fixture" \| null`. `why` describes the deterministic public comparison; `mock_why` and work, date, impact, deal size and status are fictional table details where populated. Use both the mock label and existing `example — verify before use` label. | Nubank / scoped a pilot for migrating a small group of data jobs / `2024-10-15` / `US$25k–50k` / `ongoing` |
| `contacts.buying_centres[centre][]` | Adds `reach_out_rank: integer` (one-based existing rank), `relationship: "past_champion" \| "current_user" \| "replied" \| null`, `relationship_label: "Mock fixture" \| "Local CRM" \| null`, `last_touch: prior-touch row \| null`, `channel: "email" \| "linkedin" \| "whatsapp" \| "warm_intro" \| "partner_intro" \| null`, `buyer_role: "economic_buyer" \| "champion" \| "connector" \| null`, and `likely_cares: string[]`. Connector rows (`centre == "connector"`) also include `linked_intro: {draft_id: string, target_contact_id: string, target_name: string \| null, channel: string, status: string, day: integer, touch: integer} \| null` pointing at the warm-intro step routed through them, and `next_steps[connector_id]` resolves to that open `intro_note` draft ID when open. Existing `rank`, `reports_to`, and `contacts.direct_reports` are unchanged. | UOB buying-centre rows use sourced reporting lines and label mock CRM relationships separately. |

Contact relationship and last touch come from an exact normalized-name match in that account's CRM. The channel comes from the first planned saved draft (preferring the primary plan over collapsed backup), or the matching intro draft for a connector; it is a recommendation, not evidence that a message was sent. Role badges and likely-care bullets are deterministic buying-centre mappings, not sourced claims about the person's budget authority or opinions. Contacts without a supported value return null or an empty list.

`company.proprietary_info` remains a note string or null. CRM retains the `label: "proprietary"` container and the gitignored `data/crm.local.yml` overrides `data/crm.yml` by domain and field, including empty lists. Mock and local CRM rows are view-only and never written to saved traces, exports, or drafts. Existing `evidence.icp_strength` is still `strong`, `mid`, or `weak`: strong means shared industry plus region or engineering work, one useful match is mid, and no match is weak. Neither a matching customer nor the mock deal fields establish any relationship with the researched account.

```python
class PartnerEvidence(TypedDict):
    id: str       # config/partners.yml partner ID
    partner: str  # config/partners.yml display name
    status: Literal["confirmed-with-source", "possible-unconfirmed", "none"]
    source_url: str | None
    event_date: str | None  # YYYY-MM-DD
    summary: str | None     # one line, grounded in the cited source
```

Completed research returns one entry per configured partner, sorted by ID. `confirmed-with-source` requires a dated public source that explicitly shows the partner serves or has served this account; all three evidence fields are populated. `possible-unconfirmed` means there is an account-specific lead but not enough evidence to confirm it; display it as “Possible, unconfirmed.” `none` means no account-specific lead was found, not that the partner has never worked with the account. The evidence fields are `null` for both non-confirmed statuses. General alliance announcements, unnamed customers, and names merely appearing on the same page do not establish a relationship.

## Drafts, checks, and sequence

The draft picker uses the route, channel, touch, saved outcomes, and the contact's focus-specific CRM match. New drafts add `template_id` and `new_thread`; LinkedIn drafts may include a separate `linkedin_message` for manual copying. A strong match may lead with a metric only when it also matches the engineering work and the exact public quote and date can be verified. Missing proof falls back to the signal and pilot or the existing light-touch opener. Private CRM notes are never copied into model inputs or drafts. Older snapshots continue to replay their recorded copy and cadence when no matching template snapshot exists; replay never calls a provider.

| Signature | Arguments and return | Status |
|---|---|---|
| `whatsapp_eligibility(run_id, contact_id)` | Read-only `{eligible: bool, reason: str \| null}`. The current plan must have an open (`draft` or `scheduled`) intro note for an eligible connector targeting this outreach contact. | **Implemented** · 06–07 |
| `prepare_whatsapp_draft(run_id, contact_id)` | After the rep confirms WhatsApp is appropriate for the connector, switch the open intro note to WhatsApp, clearing the email subject. This replaces the email channel on the same step without sending anything. Raises `ValueError(reason)` using the same reason as eligibility. | **Implemented** · 06–07 |
| `edit_draft(run_id, contact_id, channel, touch, *, text, subject=None, facts_used=None)` | Identify a draft by contact, channel, and one-based touch. Save edits and their diff against the original; return the updated draft record. Omitted optional fields are unchanged. A content change to a `copy_ready` WhatsApp draft reopens it for approval. An unchanged edit leaves approval intact. | **Implemented** · 06 |
| `regenerate(run_id, *, contact_id=None, focus_signal=None, use_notes=False)` | Regenerate all drafts or one contact. `focus_signal` is a ranked evidence ID for one contact; other drafts are kept. Uses current settings, positioning, and approved rules. `use_notes=True` adds My notes as context, not as evidence; new offline inputs require matching snapshots. | **Implemented** · 06, 08 |
| `refresh_positioning(*, offline=False)`, `approve_positioning(proposal_id)` | Propose a positioning update, returning `{id, diff, status}` (`pending` or `no_changes`); explicitly approve a pending proposal and return `{version, status}`. Proposing does not change active positioning. A proposal cannot overwrite a changed base. | **Implemented** · 06 |
| `run_checks(run_id, *, contact_ids=None, touch=None, recipient_emails=None)` | Check an explicit touch or the next open day for each selected contact (included contacts by default). Optional rep-pasted email map is keyed by contact ID, checked against the domain or its `config/run.yml` `domain_aliases` list, and never stored. Returns check rows `{id, result, detail}` with `result` of `pass`, `warn`, or `fail`. | **Implemented** · 07 |
| `send(run_id, *, contact_ids=None, touch=None, send_mode="dry_run", acknowledged_warnings=(), approved=False, recipient_emails=None)` | Recheck the selected scope. For web `gmail_compose`, explicit approval and typed email recipients are required; warning acknowledgements are optional, and only failures in `hard_rules`, `length`, `whatsapp_warm`, `warm_path_checked`, `route_current`, or `sequence` block compose. For CLI modes, failures and unacknowledged warnings block and return empty outcomes and exports. Dry run delivers nothing and returns `{send_mode, checks, outcomes, exports}`, with Markdown/CSV paths in `exports`. WhatsApp and LinkedIn are never sent; they are marked and logged as `copy_ready`. | **Implemented** · 07 |
| `load_sequence(run_id, *, contact_id=None)` | Read saved `sequence.yml`; return step records with contact, day, channel, status, and optional send and reply fields. Initial status is `draft` on Day 0 and `scheduled` on later days. An intro with no permitted sourced ask appears as `blocked` with a `reason`, without a saved draft. | **Implemented** · 06; outcome updates · 07 |
| `next_steps(run_id)` | Return `{contact_id: draft_id}` recommendations for all outreach contacts using the same next-day selection as checks/send, regardless of plan inclusion. Prefer the primary sequence; after a bounced intro leaves only blocked warm follow-ups, recommend the open direct backup. Completed or paused contacts have no recommendation. This does not approve or send anything. | **Implemented** · UI integration |
| `record_outcome(run_id, contact_id, touch, *, status, reply_tag=None)` | Record a sent, replied, or bounced outcome on the selected touch. Reply tags are Interested, Not now, Wrong person, and Unsubscribe. Replies pause remaining steps (Unsubscribe stops them). Returns the outcome including any `suggested_referral` contact ID. | **Implemented** · 07 |

The day-zero connector email is one `intro_note` touch. Its `text` contains the ask and the full forwardable passage between exact standalone lines `--- Forwardable blurb ---` and `--- End forwardable blurb ---`. The passage uses the same draft `facts_used` and must have at least one sourced claim and fewer than 100 words, excluding the delimiters. Missing or unsupported passage content fails `sourced_claims`; an overlong passage fails `length`. There is no separate forwardable draft, channel, sequence step, send outcome, or `forwardable_blurb` route action. The trace and draft field shapes are unchanged.

In a fresh warm sequence, the LinkedIn step and follow-up are touches 2 and 3 (when present); the direct backup follows them. Days and recipients are unchanged. Later warm-path touches cannot be sent or marked sent until the intro to the same connector is recorded as sent, opened, or replied. If the connector changes, regeneration keeps the sent intro and gives the replacement its own touch. Per-touch instructions are matched to the assigned touch number before drafting.

For saved runs from before this change, any standalone forwardable step is excluded from next-step recommendations and approval. If the rep manually sent a legacy `copy_ready` blurb, use `record_outcome` to record that delivery before regenerating. Regeneration removes unsent standalone blurbs and preserves delivered drafts, touch IDs, and outcomes as history. If the old connector email is still unsent, regenerate it before approval to include the inline blurb.

### WhatsApp contract

WhatsApp is opt-in for the note to the warm connector, not a message to the buyer or an automatic sequence touch. Call `send` on that contact and touch before offering the text for manual copy. Mark the touch as `sent` with `record_outcome` only after the rep sends it manually. Regeneration retains the WhatsApp choice for the same intro, not for a different connector; changed copy needs approval again.

```text
whatsapp_eligibility(run_id: str, contact_id: str) -> {eligible: bool, reason: str | null}
  eligible=true  -> reason=null
  eligible=false -> reason is one of:
    "Select a known outreach contact."
    "WhatsApp requires an eligible warm connector for this contact."
    "The current outreach plan does not use a warm intro."
    "No open warm intro draft for the current connector; regenerate if the path changed."

prepare_whatsapp_draft(run_id: str, contact_id: str) -> {
  id: str, contact: str, channel: "whatsapp", touch: int, day: int,
  route: "warm_intro", kind: "intro_note", recipient: str, label: str, collapsed: bool,
  focus_signal: str | null, icp_badge: "strong" | "mid" | "weak",
  icp_branch: "strong_case_study" | "signal_and_pilot" | "light_touch_opener",
  signal_strength: "strong" | "weak" | "none",
  signal_strength_label: "Strong signal" | "Light-touch opener",
  outreach_angle: "pilot" | "new_role" | "funding" | "company_news" | "generic_opener",
  text: str, subject: "", facts_used: list[str], offer: str, proof: null,
  model_response_key: str, word_count: int, edit_diff: str,
  original: {text: str, subject: "", facts_used: list[str]}
}
  Ineligible: raises ValueError(reason).
  Missing run: both functions raise FileNotFoundError.

send(run_id, contact_ids=[contact_id], touch=draft.touch, approved=True, acknowledged_warnings=...) -> {
  send_mode: "dry_run",
  checks: list[{id: str, result: "pass" | "warn" | "fail", detail: str}],
  outcomes: list[{id: str, contact: str, touch: int, channel: "whatsapp",
                  focus_signal: str, status: "copy_ready", send_mode: "dry_run"}],
  exports: {md: str, csv: str} on success, or {} if blocked
}
  Failed check or unacknowledged warning: outcomes=[], exports={}.
  Web gmail_compose: returns a compose link per email, also saved to the sent log.
  Review & approve passes prefer_email=true to checks and send: if the selected steps
  include emails, only those emails are checked and prepared. Copy-only selections
  still work, and CLI selection is unchanged.
  CLI gmail_draft and gmail_send: require a configured Gmail API connection.
```

### Draft signal strength and outreach angles

Drafts always generate for routed contacts (except `view="abm"` or unvalidated legacy traces predating the 12-month recency rule). `trace["route"]["name"]` can still classify a run as `brief_only` and `evidence_summary(trace)["drafts_enabled_by_default"]` stays `signal_score >= outreach_cutoff`, but neither suppresses drafting.

Every draft in `trace["drafts"]` and every step in `sequence.yml` (`load_sequence` / `GET /api/runs/{run_id}`) includes these additive fields (older traces without them default to `"strong"` / `"Strong signal"` / `"pilot"`):

- `signal_strength`: `"strong" | "weak" | "none"`
- `signal_strength_label`: `"Strong signal" | "Light-touch opener"`
- `outreach_angle`: `"pilot" | "new_role" | "funding" | "company_news" | "generic_opener"`
- `focus_signal`: `str | null` (`null` when no ranked evidence card exists)
- `icp_branch`: `"strong_case_study" | "signal_and_pilot" | "light_touch_opener"`

Angle selection is deterministic RULES based on current sourced evidence: strong migration/modernization/hiring cards above cutoff use `pilot`; sourced `new_tech_eng_leader` cards use `new_role`; sourced `funding` cards use `funding`; weak cards or current non-regulation company facts use `company_news`; accounts with no current non-regulation facts use `generic_opener` (`facts_used: []`). Congratulatory lines are only permitted when backed by a sourced occasion fact. Pre-send checks are unchanged (warnings require acknowledgement; failures block Send); a `generic_opener` passes `sourced_claims` only when every line matches the exact non-claim boilerplate and triggers a `swap_the_name` warning. The upcoming outreach-templates upgrade will refine/subsume these angles.

### Exact non-claim lines at approval

Draft generation and `run_checks` share the fixed templates in `agent/outreach_copy.py`. Ordinary copy may use `Hi <first name>,` as its greeting, `Best,` as its sign-off, `Could we scope a pilot?` as the offer or subject, and `Would a short scope be useful?` or `Open to a short scope?` as the call to action. An intro note must include either `Would you feel comfortable introducing me to <intro person>?` or `Could you introduce me to <intro person>?`. It may also use `Feel free to forward the blurb below.` and `No pressure if the timing isn't right.`. Only the exact delimiter pair in its expected position is structural rather than a claim.

These exact lines make no claims about the prospect. Fixed Indonesian and Vietnamese versions cover the offer, CTA, and intro lines; sourced facts remain verbatim. Hooks and generated subjects use one or two complete, plain sentences. The research hook must appear verbatim in its dated source. In AI subject mode, the model can select a sourced sentence or an approved offer/CTA sentence; templated mode uses a fixed complete question. Tone and per-touch instructions can guide model choices within that vocabulary, not add arbitrary copy. Standard-length LinkedIn notes can include the offer when it fits.

Only sourced names can fill the greeting and intro placeholders; unresolved names block Send. Eligible direct English migration emails are rendered after replay, without changing the model request. The first email introduces Devin, uses a sourced role when available, and proposes a conditional 15-minute intro. The final follow-up uses the same cited migration, offers a small Devin pilot, and keeps the referral ask when one is due. Both add a relevant example only from curated public case studies that fit the active copy rules, preferring a different example in the follow-up. The example is cited in `facts_used` and `proof`; mock CRM details are not eligible.

The exact intro ask's 15 minutes is a proposed duration, not an account metric, and does not permit that number elsewhere. Brie's signature is accepted only directly after the sign-off at the end. Other factual lines and subjects must match dated, URL-backed facts; a quoted LinkedIn excerpt may match the start of a fact. The saved original is used for edit diffs, not as evidence. `send` runs the same checks and cannot override a failure.

## Feedback, rules, and research notes

| Signature | Arguments and return | Status |
|---|---|---|
| `submit_feedback(run_id, *, contact_id=None, tags=(), text="")` | Submit tags/free text and any saved edit diffs. Returns temperature-zero candidate rule records `{id, text, origin, kind, status, feedback_id}`. Candidates do not apply on submission. | **Implemented** · 08 |
| `list_rules(*, run_id=None)` | Return `{version, rules, candidates, outcomes}`; the optional run scopes candidates and outcome metrics. Each rule has `id`, `text`, `kind`, `origin`, and `enabled`. Metrics count distinct contacts per positive reply by focus signal. | **Implemented** · 08 |
| `approve_rule(candidate_id, *, run_id=None)` | Approve one candidate and return the resulting rule and new version. Revisions write `rules/rep-rules.md` and commit only that file locally in a Git checkout; uncommitted edits to that file must be resolved first. Hard candidates must have code enforcement. | **Implemented** · 08 |
| `edit_rule(rule_id, *, text=None, enabled=None, delete=False)` | Edit, toggle, or delete an approved rule; return its status and version. For a pending candidate ID, `text` revises it or `delete=True` rejects it without changing the active version. | **Implemented** · 08 |
| `list_research_notes(run_id)` | List My notes as records with `id`, `quote`, `section`, `timestamp`, `author`, `text`, and optional `fact_id`. | **Implemented** · 08 |
| `add_research_comment(run_id, *, quote, section, author, text, fact_id=None)` | Save a note on a section or selected fact; return the note record above. | **Implemented** · 08 |
| `list_research_feedback(run_id)` | Return research-review records for the run. | **Implemented** · 08 |
| `submit_research_feedback(run_id, *, kind, section, quote=None, fact_id=None, text="", source_url=None)` | Queue an `outdated`, `wrong`, `missing`, or `suggestion` item; return a record with `id`, `kind`, `section`, `status`, and submitted details. | **Implemented** · 08 |
| `approve_research_feedback(run_id, item_id, *, refresh_source=False)` | Approve a queued item into `knowledge/research-feedback.yml`; does not rewrite saved facts. Optional refresh requires a live run and public first-party source. Returns the updated review record. | **Implemented** · 08 |

## Settings

| Signature | Arguments and return | Status |
|---|---|---|
| `get_settings(section=None)` | Return all settings keyed by section, or one section's dictionary. Available sections: `run`, `routing`, `signals`, `partners`, `connectors`, `drafts`, `rep_prefs`, and `versions`. `run.send_mode` defaults to `dry_run`. | **Implemented** · 01–06 |
| `update_settings(section, changes)` | Writable: `connectors` (replace rep rows while preserving weights, then call `reroute`); `drafts` (`days`, `tone`, `length`, `language`, `subject_mode`, `instructions`; apply on regenerate); `rep_prefs` (`panel_order`). Other sections are read-only through this API. Returns updated settings. | **Implemented** · 05, 06, 08 |
| `load_panel_order()` | Return the ordered section IDs from `config/rep_prefs.yml`: `section_nav`, `my_notes`, `source_health`. | **Implemented** · 01 (loads config) |
| `save_panel_order(panel_order)`, `reset_panel_order()` | Save an explicit ordering of all section IDs or restore their default order, returning the persisted order in either case. | **Implemented** · 08 |
| `set_local_keys(**keys: str) -> None` | Save supplied keyword values to `config/local-keys.yml`, leaving omitted entries unchanged. Accepts only `GEMINI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL`, and `EXA_API_KEY`. Invalid OpenAI options raise `ValueError` before anything is written. Returns `None`; never returns saved values. | **Implemented** |
| `key_status() -> dict[str, KeyStatus]` | Returns all five names keyed to `{"present": bool, "source": "env" \| "local" \| "missing", "local": bool}`. Environment values take precedence over local values. `present` is `false` exactly when `source` is `"missing"`. `local` is `true` when the local store holds a nonempty value, even if the environment shadows it. Never returns key values. | **Implemented** |
| `local_key_settings() -> dict[str, str \| None]` | Returns exactly `{"OPENAI_BASE_URL": str \| None, "OPENAI_MODEL": str \| None}` from the local store only. Missing or empty values are `None`. Never includes API keys. | **Implemented** |

Status describes each field independently. For live OpenAI calls, the API key selects the source for the base URL and for the model override on new runs. An environment key uses only environment settings; a local key uses only local settings. If that source omits either option, the normal default applies rather than borrowing from the other source.

`set_local_keys` applies the same validation as live OpenAI calls. Passing `""` clears either optional override; omitting it keeps the saved value. The exact `ValueError` messages for invalid overrides are:

- `OPENAI_BASE_URL must be an absolute HTTPS URL without credentials or a fragment`
- `OPENAI_MODEL must be one of: gpt-4o-mini, openai/gpt-4o-mini, gemini-3.1-flash-lite`
