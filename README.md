# account-research-agent
Local account research agent for Cognition AEs — research, buying centres, evidence, drafts, dry-run send, feedback loop

## Account Cracker — local web interface

See the [startup guide](STARTUP.md) for first-time setup, restart commands, state charts, and troubleshooting.

```sh
python -m pip install -e '.[serve]'
agent serve --offline
```

Open **http://127.0.0.1:8000** and select **Open UOB demo**. The same light-only, responsive interface works on desktop and phone widths. No login, database, cloud service, frontend build or API keys are needed for offline replay. The server binds only to `127.0.0.1` or `localhost`. Use `--port 8173` to choose another local port.

On the home screen, **Demo** offers the offline UOB replay and a bundled DBS Group example. Choose **Open DBS demo** for a fresh copy of saved DBS run `r_040128_e232`, including its research and empty outreach sequence, plus fictional CRM notes under Internal Data. Save **Tavily** and **OpenAI** under **API keys**, return to the home screen, and choose **Live**. Type a company name and select a suggested domain. An **Exa** key enables backup search and indexed text when Tavily has no usable results. For companies that web search providers miss, you can enter the official domain directly.

Use **Sources → Add source** to supply a public URL to a live run. You can also attach a public, text-based PDF up to 20 MB and use its public URL as the citation. The app starts a fresh run and keeps the original in History.

Use **UI editor** in the bottom right to select an element, describe a change, and save a pin. Choose **Copy for Codex** and paste the report into your Codex chat. Pins stay in this browser and include the selected element and the screen where you saved it.

The UI and CLI call `agent.core` and share the saved trace. The research header shows sourced industry, HQ, employee count and funding details; missing values stay **Unknown**. Research includes linked sources, buying centres and contact verification. Highlight a passage, then choose **Add note** for a pinned comment or **Send feedback** to flag outdated, wrong or missing information, or suggest a change. Corrections and source URLs are optional. **View comments** opens the timestamped list and jumps back to each passage. On phones, the round notebook button opens **My notes** in a bottom sheet; desktop keeps the sidebar. **Send feedback** routes research corrections, app bugs, and draft feedback to the in-app **GTM Engineer** inbox. The same view lets you filter requests and saved runs by account. Live research success is completed live runs divided by finished live runs, including partial and failed runs.

Use **View history** on the landing page (or **History** after opening an account) to reopen saved research, newest first, without starting another run. The research summary shows private CRM notes when supplied and customer-profile similarity from Core. Similar Devin customers are labelled as a **similarity heuristic**, not evidence of an account relationship; private CRM notes are display-only and stay out of outreach and exports.

Choose **Draft outreach** on a contact to prepare an editable sequence. New and regenerated drafts use the [Devin outreach guide](config/devin-outreach.md). Start with a Day 1 email and LinkedIn note, then follow up by email on Days 4 and 7. **Add email** extends the sequence for that contact. **Introduction** has separate requests for a Cognition Partner and a Personal Connection. Review and approve email drafts before opening them in Gmail. Sending happens in Gmail. LinkedIn and introductions are copy-only. Earlier drafts and delivery records are accessible in saved runs.

Use a disposable clone (including `.git`) for exploratory rule/settings tests: approving a rule makes a local Git commit, and settings update tracked files. If reusing an editable install, confirm `python -c 'import agent.core; print(agent.core.__file__)'` points to that clone before changing anything.

To run the test suite, install both extras: `serve` runs the web app, while `dev` adds pytest and its test dependencies.

```sh
python -m pip install -e '.[dev,serve]'
python -m pytest -q
```

Optional presentation regression checks (Node 18+, no packages or build): `node --test tests/web-ui.test.cjs`.

### Tavily report and AI Overview

Run these commands from the Account Cracker repository root to install the pinned [Company Research Agent](https://github.com/guy-hartstein/company-research-agent) backend and start the app.

```sh
bash scripts/install-tavily-research.sh
agent serve
```

Add **Tavily** and **OpenAI** keys under **API keys**, then start a fresh Live run. Detailed Report uses the upstream Company Research Agent for query planning, Tavily search, relevance filtering and text extraction. Account Cracker turns that evidence into cited bullets under **Company**, **Industry**, **Financial**, and **News**. The adapter runs up to three Tavily searches per category, followed by extraction of curated pages. Tavily credits are billed separately from OpenAI usage.

When an OpenAI key is set, GPT-6.1 Terra handles query planning, company facts, contacts, evidence, report writing, drafts, and feedback analysis. The app uses low reasoning effort, bounded output, and the run’s spend cap. With an OpenRouter key alone, the app uses `openrouter/free` or the `:free` model set in `ACCOUNT_REPORT_OPENROUTER_MODEL`. To reuse a compatible Company Research Agent checkout with its own `.venv`, set `ACCOUNT_TAVILY_RESEARCH_ROOT`.

AI Overview uses the matching Imagine.ai profile for its eight-metric Snapshot, deployment details, leadership, reporting lines, AI Org Map, use cases, signals, and questions. Profile links point to the external references or named people's profiles supplied by the report. Snapshot displays values and context without links. Inferred reporting lines retain their qualification. When no profile is available and an OpenAI key is set, Terra uses cited web search for this section. Available Account Cracker findings fill any gaps. Recent Job Postings verifies individual listings on the company’s careers site or its recruiting platform. Key contacts show public LinkedIn profile links and role start months when sourced. **Send outreach** opens that contact’s drafts for review.

The Summary starts with the recommended next step. With an OpenAI key, it uses the Detailed Report and AI Overview to infer engineering pressures and a bounded Devin pilot. Each Live run fetches official Devin product pages, model documentation, and release notes. Matching customer examples come from the local industry and use-case catalog in `data/devin_case_studies.yml`.

## Company research

Run `agent doctor` to check Python, local replay fixtures, optional web dependencies and where provider settings come from. It works without network access and exits successfully when the offline CLI is ready. For shell-based live setup, use `.env.example` as a reference for the gitignored `.env`; export its variables before starting the agent.

After saving both keys under **API keys**, choose **Live** on the home screen to switch the running web app to live account search.

**Signals must be within 12 months of the research date** to affect scoring, ranking, or outreach drafts. Older, undated, or future-dated evidence is context only. Offline replays use the recorded research date, not today's date.

```sh
python -m pip install -e .
agent run "UOB" --offline
agent loop "UOB" --offline
agent show <run_id> --step company
```

`agent run "UOB" --offline` and `agent loop "UOB" --offline` replay recorded Singapore UOB public sources and model responses without network access or API keys (PII stripped, with a clearly labelled Mock fixture connector in `data/connections/Connections.csv`, `config/connectors.yml`, and `data/crm.yml` for the warm-path demo). In a terminal, `agent loop "UOB" --offline` continues from research and drafts to pre-send checks, human approval, dry-run send, outcome logging, and feedback. With non-terminal input it stops after saving drafts, as `agent run` does. Pass `--domain uobgroup.com` to replay the separate group-domain recording. The company brief links each extracted fact to its source and event date and reports unavailable sources separately.

Live and offline research save [partner evidence under the contacts API](docs/core-api.md#accounts-runs-and-contacts). A configured partner is confirmed only when a dated public source shows that it worked with this account. Account-specific leads remain possible and unconfirmed; generic alliances and unnamed clients do not count.

The **Existing partners** panel shows sourced technology, cloud, delivery and systems-integration partners regardless of age, and other sourced partners only if their event date is within 12 months of the recorded research date. Future-dated entries are excluded when the research date is known. This display filter does not change partner routing.

To set up live research, use **API keys** in the local web UI. The app stores keys in the gitignored `config/local-keys.yml`; keep that file private. For CLI-only setup, you can set the same names as environment variables instead or edit the local YAML file directly. Environment credentials take precedence over saved credentials. **Feedback** contains draft preferences and feedback on saved runs.

- `TAVILY_API_KEY` is required for live search and extraction.
- `OPENAI_API_KEY` selects GPT-6.1 Terra as the primary model for Live runs, including AI Overview web search when the profile is missing. Model and web search usage are billed to your OpenAI API project.
- `SERPAPI_API_KEY` optionally supplies Google result snippets for LinkedIn profile matching. Account Cracker can use public indexed web results and first-party links when no Google key is configured.
- `OPENROUTER_API_KEY` is an alternative for Live runs without an OpenAI key. The default OpenRouter model is `openrouter/free`.
- `GEMINI_API_KEY` is optional on the OpenRouter path. Gemini 3.1 Flash-Lite can continue analysis when OpenRouter fails.
- `EXA_API_KEY` is optional. The configured research spend cap applies to Exa usage. Tavily credits are billed separately.

Offline runs use saved snapshots without provider keys.

### Local CRM notes and lookalikes

To add private account notes, create the gitignored `data/crm.local.yml`:

```yaml
accounts:
  your-account.example:
    proprietary_info: "Ask which team owns the pilot."
```

Notes are matched by exact account domain and shown only in the local company summary. They are not passed to the model, saved in run traces, or used as outreach evidence. The separate checked-in `data/crm.yml` contains confirmed public Devin customers and their official sources. The lookalike label is a similarity heuristic, not a claim about the researched account.

A domain can be supplied with `--domain` if the name does not resolve uniquely. Install Poppler's `pdftotext` for direct PDF extraction; it is not needed for replay. Outbound email defaults to dry run.

## Buying centres

Use `agent show <run_id> --step contacts` for the ranked contacts. Role confirmation is separate from reporting lines, which are predicted from `config/contact_hierarchy.yml`. People-search hits use only the result title and URL; the agent never opens LinkedIn.

The core library supports rep edits without changing the CLI:

```python
from agent.contacts import add_contact, set_included, verify_contact
from agent.run import load_trace, save_trace

trace = load_trace("your_run_id")
contact = add_contact(trace, "Rep Supplied Name", "Head of Platform")
verify_contact(trace, contact["id"])
set_included(trace, contact["id"], True)
save_trace(trace)
```

## Approval and feedback

**Open in Gmail** needs no API setup. In a contact's sequence, click **Review Step N** to open that draft's review dialog. Enter the recipient above the draft, edit the subject or message if needed, and tick **I've reviewed the draft**. The app saves edits and checks that email before preparing its Gmail link inside the dialog. For bulk preparation, use **Review & approve** from the Outreach plan. Failed rules, length, warm-path, and sequence checks show the reason beside the button and block preparation. You still click **Send** in Gmail. See [Gmail setup](docs/gmail-setup.md) for both workflows and the advanced CLI-only Gmail API modes.

In the interactive loop, choose a contact ID and touch number to review the draft and pre-send checks. Failed checks block send. Acknowledge each warning and answer yes to approve the dry run; blank input or EOF never approves. The loop writes local artifacts only. After a simulated send, you can log a reply or bounce and submit optional feedback. For UOB, choose a contact from the saved sequence, then optionally log an `Interested` reply and submit the `too long` tag with no feedback text. Other offline feedback needs a matching snapshot; a missing snapshot is reported without making a live request. Proposed rules remain pending for separate approval.

`agent approve <run_id>` shows pre-send checks. Add `--contact <contact_id> --touch 1 --send` to simulate the first touch and repeat `--ack <check_id>` for each warning you accept. Dry runs write Markdown and CSV plus a local sent log; they deliver nothing. LinkedIn is copy/open only. To simulate a reply, use the same contact and touch with `--outcome replied --reply-tag Interested` instead of `--send`.

The never-invent check treats generated and rep-edited text the same. Exempt non-claim copy must match the exact code-rendered wording for its template, such as `Hi <first name>,`, `Best,`, `Could we scope a pilot?`, or `Would you feel comfortable introducing me to <intro person>?`. The connector gets one email; the sourced, under-100-word passage to forward is enclosed by the exact standalone markers `--- Forwardable blurb ---` and `--- End forwardable blurb ---`. Indonesian and Vietnamese use fixed translations of the offer, CTA, and intro lines; the greeting and sign-off stay the same. The names must come from a sourced contact or warm-path record; a missing source blocks Send. If no permitted ask names the intro target, the intro step is marked blocked instead of saving incomplete copy.

Eligible direct English migration emails introduce Devin and include a relevant public customer example when available. The first email uses a role-aware opener (omitting unconfirmed roles) and a conditional 15-minute intro ask. The final follow-up stays on the same migration, suggests a small Devin pilot, and prefers a different case study. The meeting duration is allowed only in the exact intro question.

Everything else—including an arbitrary question, “Thanks for reading,” or a P.S. attached to or following the sign-off—must match a fact with a source URL and event date. Unsupported text blocks Send; it is not a warning you can acknowledge. Pilot details and unverified case-study suggestions remain in draft metadata for review, not in sendable copy.

`agent feedback <run_id>` uses saved draft edits; add `--tag "too long"` or `--text "…"` to submit more context. Review the candidates with `agent rules list --run <run_id>`, approve explicitly with `agent rules approve <candidate_id>`, and then run `agent regenerate <run_id>`. Offline requests need exact snapshots; the UOB replay tests cover preset feedback, approval and regeneration.

The write-up should distinguish hand-set scoring weights from the outcome report (contacts per positive reply, by signal). Fitting weights to those outcomes is a later step; v1 never retunes them.

### Preloaded APAC company searches

Live search includes a bundled directory of listed companies. Exact company names, domains,
names without common legal suffixes, and selected brand aliases resolve locally. Existing
first-party name records take precedence. Other names continue through live discovery.

The directory uses the Large Cap and Mega Cap bands in FinanceDatabase, plus Mid Cap for
New Zealand. It draws from ASX, NZE, JPX, TAI, SES, KLS, JKT, SET, SHH, SHZ, HKG, KSC,
NSI, BSE, NMS and NYQ, filtered by headquarters market and listed status. Entries require
a website. Distinct companies sharing a domain are omitted from the regional seed.
These are listed names and website mappings. Research verifies legal names separately.

[FinanceDatabase source snapshot](https://github.com/JerBouma/FinanceDatabase/tree/ddb8432236b4ca145cefd505e44fb748eefd58b5/database/equities) · [MIT license](agent/FinanceDatabase-LICENSE.txt)
