# Lint rule mapping

Source of truth: `rules/rep-rules.md`, `config/devin-outreach.md`, `config/drafts.yml`, and `config/signals.yml` on `landing-design-pilot`. The reviewer branch is `review/current-app-on-main`. It was not modified. Its only difference from this base is the clone and pull instructions in the README and startup guide.

`python -m pytest` in `grok-bot/` runs the executable checks. `python -m lint` replays the labelled DBS dry run. Everything else in the skills is a prompt instruction.

## Carried, and executable

| App check | Where it lived | What the lint does |
| --- | --- | --- |
| Sourced claims | `rules/rep-rules.md`, `approval.py` `sourced_claims` | A draft fact id must exist and be eligible. |
| Unverified numbers | `approval.py` `verified_numbers`, `drafts.unverified_numbers` | Digits in the draft must appear in the cited quotes or the published case result. Day 3 may use "15" only in the "15 minutes this week" ask. |
| First-email word cap | `rep_rules.word_limit`, hard rule, default 90 | Same parser. "Under" and "fewer than" are exclusive. |
| Banned phrases | `rep_rules.banned_phrases` | A new hard rule with a quoted phrase fails drafts that contain it. |
| Security lead | Listed as soft, enforced in `drafts.validate_copy` | A draft cannot open with security, regulation, compliance, or audit. |
| Sponsor outcome | `cold_email.sponsor_impact_issue` | A problem owner is not offered a pilot, a small test, or a single ticket. |
| Personal-observation opener | `outreach_guide.cadence_issue` | News openers start with "I see that" or the same family. |
| Exact date stays out of the opener | `outreach_guide` revision 14 | The date stays on the signal. The copy fails if it contains one. |
| LinkedIn 300 characters | `drafts.validate_copy` | Same cap. |
| Swap the name | `approval.py` `swap_the_name` | Two recipients cannot share a message once the greeting is replaced. |
| Day 3 and Day 7 shape | `outreach_guide.cadence_issue` | Day 3 is two or three body lines and one 15-minute ask. Day 7 is one short question, no proof and no meeting. |
| Different proof on the follow-up | outreach guide | Day 3 cannot repeat the opening email's customer. |
| Case match order | outreach guide | Industry and use case, then use case, then industry. Banking subsector breaks a tie. |
| Case scope | outreach guide grounded substitutions | The published figure stays in a sentence that names that customer, and is not applied to the prospect. |
| Disputed or outdated evidence | `feedback.py`, `approval.py` `disputed_fact` | `pending_review` and `excluded` cannot be cited. The rep's comment is not a new fact. |
| New leader window | `config/signals.yml` `new_leader` | CTO, CIO, or CISO, 60 days from the effective start, dropped after 180. Rank boost only with a linked initiative. Buying intent is rejected. |
| Current initiative window | `evidence_sources.signal_recency` | 365 days. |
| Engineering hiring decay | `signals.yml` `eng_hiring` 90 | Postings older than 90 days are stale. |
| Top tier | `signals.yml` `top_tier_requires_independent_sources: 2` | Two distinct URLs, or the tier stays mid. |
| Name and title card | `imagine_leadership.lint_reporting_person` | A card that is a sentence, a URL, or a workforce label is rejected. |
| No email or phone | acceptance checklist B1 | A person or draft with an address or phone fails. |
| Confirmed versus inferred | contact model | Confirmed remit needs a sourced fact. Inferred ownership needs a reason. |
| Hypothesis second layer | owner instruction, Jason Bay pattern | Team evidence ids, or a verify-next step. |
| Warm path before cold | `approval.py` `warm_path_checked`, narrowed | `not_checked` does not recommend cold. `none_found` may. Fiction cannot approve a path. |
| Hiring clause blank | Clay pattern, cited | No role or no Devin phrase: no clause. Older than 30 days: clause blank. Other company: rejected. |
| Specificity blank | Clay pattern, cited | No anchor: blank line and a question, which passes. |
| One-off versus standing rule | feedback flow | `one_off` does not change preferences. A non-enforceable sentence stays soft. |
| Track dedupe | owner instruction | Delivered ids are skipped. An unchecked source stays a gap. |
| Positioning bans | `knowledge/positioning.md` | Accenture partnership and Infosys-embedded FDE claims fail. |

## Carried as instructions

The bot follows these. The lint does not fail a draft for them, except where the table above already names an executable slice.

- Ask TL;DR or full before the first research, then reuse `preferences.depth`.
- Templates, cadence, and role questions in `knowledge/devin-outreach.md`.
- Newest eligible event leads. A Why Now finding can outrank an older role change. The lint's `select_lead` implements the date order. Judgment about which workflow matters is still the bot's.
- Two signals in the opener only when `email_signals` is 2, and say so if a second current signal does not exist.
- Omit case studies when `include_case_studies` is false. The lint checks that the customer name stays out.
- Read the email aloud. The opener, the work, and the proof should arrive at one question.
- Full given name, including both syllables of Kian Tiong. The lint checks the greeting against `given_name`.
- AE, SDR, and ABM views are framings of the same record.
- Soft rule: engineering owners get a concrete workflow question. The lint only checks that their email contains a question.
- Indonesian personal-observation repair from the app is not ported. If `language` is `id`, follow the outreach guide's observation rule in that language. The lint does not repair it.
- Departure checks. A person with `left_company: true` is blocked. The app's live departure search is not ported.
- News topic filters in `agent/news.py` (results, AI rollout, product launch, the account leads the sentence). The bot applies that judgment. The lint requires a company match, a date, a URL, and a workflow, which is a narrower gate.
- Revenue and partner extractors. Not ported. The DBS geographic-segment sentence is excluded in the sample so it is not reused as group revenue.

## Changed

| App behavior | Bot behavior |
| --- | --- |
| LinkedIn copy waits for an OpenAI review | No OpenAI gate. The lint checks length, sources, and the observation. The bot rereads the note. |
| Rules are committed in `rules/rep-rules.md` | Standing rules live in the private `rules.yml`, so this repo and the reviewer branch stay untouched. |
| Recipient domain check | No address is looked up. If the rep pastes one, it must match the account domain and then stay out of the saved record. |
| Send sequence, Gmail, dry-run outbox | Drafts only. The rep sends. Day 3 and Day 7 are copy, not scheduled sends. |
| Deal-size routing table | Not ported. The next-step rule is the warm-path check, then a cold draft. |

## Dropped

| App behavior | Why |
| --- | --- |
| WhatsApp | The app retired it. The bot does not draft it. |
| Gmail reply sync and live send | Out of scope. Nothing is sent. |
| Panel order, UI editor, spend cap, temperature-0 cache, byte-stable trace hash | Those belong to the web app. |
| BuiltWith, enrichment, CRM push | Not used. Fictional CRM is labelled and cannot become a path or a fact. |
| Imagine HTML importer | The card-shape check was kept. The parser was not. |
