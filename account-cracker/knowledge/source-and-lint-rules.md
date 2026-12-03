# Lint rule mapping

Source of truth: `rules/rep-rules.md`, `config/devin-outreach.md`, `config/drafts.yml`, and `config/signals.yml` on `landing-design-pilot`. The reviewer branch is `review/current-app-on-main`. It was not modified. Its only difference from this base is the clone and pull instructions in the README and startup guide.

`python -m pytest` runs the executable checks. `python -m lint` replays the labelled DBS dry run. `python -m lint.check` checks a live record, `python -m lint.send` is the send gate, `python -m lint.runlog` writes the run log. Everything else in the skills is a prompt instruction.

Updated 3 Dec 2026 with Brie's decisions. New executable rows are marked (3 Dec).

## Carried, and executable

| App check | Where it lived | What the lint does |
| --- | --- | --- |
| Sourced claims | `rules/rep-rules.md`, `approval.py` `sourced_claims` | A draft fact id must exist and be eligible. |
| Unverified numbers | `approval.py` `verified_numbers`, `drafts.unverified_numbers` | Digits in the draft must appear in the cited quotes or the live customer fact. Day 3 may use "15" only in the "15 minutes this week" ask. |
| Length caps (3 Dec) | `state/preferences.yml` `lengths` | First email 60 to 90 words, Day 3 body at most 70, Day 7 body at most 60, LinkedIn message at most 70 words, connection note at most 300 characters. Read from preferences, not constants. A lower rep word-cap rule still wins; a later lengths change supersedes it. |
| Banned words (3 Dec) | spec 2.4 item 8, `knowledge/banned-words.yml` | Case-insensitive. A single word also catches inflections. Rep additions in `banned_extra` or a banned-phrase rule. |
| No exclamation marks (3 Dec) | spec D2 | Any `!` in subject or text fails. |
| Source labels (3 Dec) | spec S2 | Every non-inference claim needs `fetched`, `snippet`, or `link-only`. A draft citing link-only or an unlabelled fact fails. |
| Fit branch (3 Dec) | spec D5 | Openers need `account.fit`. Mid or weak: no case-study figure, and engineering owners or champions get a named pilot task. Strong: the matched proof as before. |
| Live proof every run (3 Dec) | Brie | A quoted customer needs a `customer_proof` fact from that customer's devin.ai page checked on the run date. The record needs this run's devin.ai/customers fetch and a "Devin <company>" web search. The catalog alone fails ("verify before use"). |
| Contact list (3 Dec) | Brie | Buckets: budget owner (CIO, CTO, Chief Engineering Officer), champion, direct report, other. Leaders need direct reports or a gap note. Direct reports need confirmed (with a fact) or predicted, and a reason. No `top_contact`. Drafts only go to people Brie picked. |
| Send gate (3 Dec) | Brie, spec X1-X5, A6, P3 | `lint.send` blocks unless: the whole record passes lint, the draft is an email, Gmail is connected, a send mode is set, Brie picked the recipient, Brie pasted an address on the account domain, manual mode has her approval of the exact text, it was not already sent, the step is due, and the sequence is not stopped or replied. |
| Reply and sequence (3 Dec) | Brie, spec 2.5 | A reply pauses the thread and is drafted for Brie. Stop or wrong person ends it and queues a referral-ask draft. Due steps route to the gate (auto), the approval queue (manual), or copy-for-Brie (LinkedIn). |
| Banned phrases | `rep_rules.banned_phrases` | A new hard rule with a quoted phrase fails drafts that contain it. |
| Security lead | Listed as soft, enforced in `drafts.validate_copy` | A draft cannot open with security, regulation, compliance, or audit. |
| Sponsor outcome | `cold_email.sponsor_impact_issue` | A problem owner is not offered a pilot, a small test, or a single ticket. |
| Personal-observation opener | `outreach_guide.cadence_issue` | News openers start with "I see that" or the same family. |
| Exact date stays out of the opener | `outreach_guide` revision 14 | The date stays on the signal. The copy fails if it contains one. |
| Swap the name | `approval.py` `swap_the_name` | Two recipients cannot share a message once the greeting is replaced. |
| Day 3 and Day 7 shape | `outreach_guide.cadence_issue` | Day 3 is two or three body lines and one 15-minute ask. Day 7 is one short question, no proof and no meeting. |
| Different proof on the follow-up | outreach guide | Day 3 cannot repeat the opening email's customer. |
| Case match order | outreach guide | Industry and use case, then use case, then industry. Banking subsector breaks a tie. |
| Case scope | outreach guide grounded substitutions | Every figure from the live customer fact that appears stays in a sentence that names that customer, and is not applied to the prospect. |
| Disputed or outdated evidence | `feedback.py`, `approval.py` `disputed_fact` | `pending_review` and `excluded` cannot be cited. The rep's comment is not a new fact. |
| New leader decay (3 Dec) | `config/signals.yml` `new_leader`, spec 2.3 | CTO, CIO, or CISO from the effective start: weight 1 to day 60, then half every 30 days, zero (rejected) after 180. Can lead and rank boost only with a linked initiative. Buying intent is rejected. |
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
| Recipient domain check | No address is looked up. Brie pastes it into `send_queue`; it must match the account domain or a listed alias. It never goes on a person card. |
| Send sequence, Gmail, dry-run outbox | (3 Dec) The bot sends email through Brie's connected Gmail once `lint.send` allows it. Manual or auto mode is asked on the first drafted account. Day 3 and Day 7 follow `preferences.sequence`, driven by the reply-and-sequence watch routine once Brie approves its schedule. LinkedIn stays copy-only. |
| Deal-size routing table | Not ported. The next-step rule is the warm-path check, then a cold draft. |

## Dropped

| App behavior | Why |
| --- | --- |
| WhatsApp | The app retired it. The bot does not draft it. |
| Panel order, UI editor, spend cap, temperature-0 cache, byte-stable trace hash | Those belong to the web app. |
| BuiltWith, enrichment, CRM push | Not used. Fictional CRM is labelled and cannot become a path or a fact. |
| Imagine HTML importer | The card-shape check was kept. The parser was not. |

## Prompt-only on purpose (3 Dec)

- Line 2 does not have to be framed as a guess (Brie). There is no hedge check.
- Which of two live figures matches the contact's work (for EBANX, 92% of core-payments PRs or the six-weeks-to-12-hours integration) is judgment. The lint checks the figure is from the live page and keeps its scope.
- Setting `account.fit` is judgment with a `fit_reason`. The lint enforces the branch, not the fit call.
- Classifying a reply is a regex first pass in `lint/sequence.py`; the bot reads the reply and may override with a reason.
- Not adopted (Brie declined): a LinkedIn-fetch block and a gatekeeper block.
