# account-research-agent
Local account research agent for Cognition AEs — research, buying centres, evidence, drafts, dry-run send, feedback loop

## Account Cracker — local web interface

```sh
python -m pip install -e '.[serve]'
agent serve --offline
```

Open **http://127.0.0.1:8000** and search for **UOB** (the cached real Singapore bank offline demo, `uob.com.sg`). The same light-only, responsive interface works on desktop and phone widths. No login, database, cloud service, frontend build or API keys are needed for offline replay. The server binds only to `127.0.0.1` or `localhost`. Use `--port 8173` to choose another local port.

For live research, open **Settings → Research tools** and add your **Gemini API key** and **Exa API key**. API keys are never prefilled or returned by the UI. Blank fields keep their saved settings. **Optional provider settings** contains the endpoint and model. An offline server stays offline after saving keys; start `agent serve` without `--offline` to use live research.

The UI and CLI call `agent.core` and share the saved trace. The research header shows sourced industry, HQ, employee count and funding details; missing values stay **Unknown**. Research includes linked sources, buying centres and contact verification. Highlight a passage, then choose **Add note** for a pinned comment or **Send feedback** to flag outdated, wrong or missing information, or suggest a change. Corrections and source URLs are optional. **View comments** opens the timestamped list and jumps back to each passage. On phones, the round notebook button opens **My notes** in a bottom sheet; desktop keeps the sidebar. Account-level notes, research feedback and top-bar **Bug feedback** persist through Core; bug reports stay in a local review queue and do not message anyone.

Use **View history** on the landing page (or **History** after opening an account) to reopen saved research, newest first, without starting another run. The research summary shows private CRM notes when supplied and customer-profile similarity from Core. Similar Devin customers are labelled as a **similarity heuristic**, not evidence of an account relationship; private CRM notes are display-only and stay out of outreach and exports.

Outreach includes per-contact sequences, editable drafts, deterministic checks, human approval, Markdown/CSV downloads, manual outcomes and versioned rule approval. Drafts show Core's **Strong signal** or **Light-touch opener** label; a low signal score does not hide an available draft. **Dry run** is the default and writes local files and a log without delivering anything. In **Review & approve**, choose **Open in Gmail** to open each approved email in its own Gmail compose tab. You click **Send** in Gmail; the app logs the compose step but can't confirm delivery. LinkedIn remains **Copy** and **Open profile**. Offline regeneration and rule proposals require an exact recorded snapshot; unavailable inputs produce an error rather than invented results.

Use a disposable clone (including `.git`) for exploratory rule/settings tests: approving a rule makes a local Git commit, and settings update tracked files. If reusing an editable install, confirm `python -c 'import agent.core; print(agent.core.__file__)'` points to that clone before changing anything.

To run the test suite, install both extras: `serve` runs the web app, while `dev` adds pytest and its test dependencies.

```sh
python -m pip install -e '.[dev,serve]'
python -m pytest -q
```

Optional presentation regression checks (Node 18+, no packages or build): `node --test tests/web-ui.test.cjs`.

## Company research

Run `agent doctor` to check Python, local replay fixtures, optional web dependencies and where provider settings come from. It works without network access and exits successfully when the offline CLI is ready. For shell-based live setup, use `.env.example` as a reference for the gitignored `.env`; export its variables before starting the agent.

**Signals must be within 12 months of the research date** to affect scoring, ranking, or outreach drafts. Older, undated, or future-dated evidence is context only. Offline replays use the recorded research date, not today's date.

```sh
python -m pip install -e .
agent run "UOB" --offline
agent loop "UOB" --offline
agent show <run_id> --step company
```

`agent run "UOB" --offline` and `agent loop "UOB" --offline` replay recorded Singapore UOB public sources and model responses without network access or API keys (PII stripped, with a clearly labelled Mock fixture connector in `data/connections/Connections.csv`, `config/connectors.yml`, and `data/crm.yml` for the warm-path demo). In a terminal, `agent loop "UOB" --offline` continues from research and drafts to pre-send checks, human approval, dry-run send, outcome logging, and feedback. With non-terminal input it stops after saving drafts, as `agent run` does. Pass `--domain uobgroup.com` to replay the separate group-domain recording. The company brief links each extracted fact to its source and event date and reports unavailable sources separately. Meridian Bank remains checked in as the fictional deterministic test fixture required by `AGENTS.md`.

Live and offline research save [partner evidence under the contacts API](docs/core-api.md#accounts-runs-and-contacts). A configured partner is confirmed only when a dated public source shows that it worked with this account. Account-specific leads remain possible and unconfirmed; generic alliances and unnamed clients do not count.

The **Existing partners** panel shows sourced technology, cloud, delivery and systems-integration partners regardless of age, and other sourced partners only if their event date is within 12 months of the recorded research date. Future-dated entries are excluded when the research date is known. This display filter does not change partner routing.

To set up live research, use **Settings** in the local web UI to save your API keys. Settings stores them in the gitignored `config/local-keys.yml`; keep that file private. For CLI-only setup, you can set the same names as environment variables instead or edit the local YAML file directly. Environment credentials take precedence over saved credentials.

- `EXA_API_KEY` (required): key for search and indexed content.
- `GEMINI_API_KEY` (required): bearer token for the provider you configure.
- `OPENAI_BASE_URL` (optional): trusted HTTPS OpenAI-compatible API base, default `https://api.openai.com/v1`. The agent appends `/chat/completions` to the path.
- `OPENAI_MODEL` (optional): model ID for new live runs, overriding `model` in `config/run.yml` (default `gpt-4o-mini`). The spend cap uses estimated rates for `gpt-4o-mini`, `openai/gpt-4o-mini`, and `gemini-3.1-flash-lite`; other model IDs need a configured rate. Provider charges may differ from the estimate.

Keep your OpenAI settings together: an environment `GEMINI_API_KEY` uses only environment URL and model overrides; a saved key uses only saved overrides. Missing overrides fall back to the defaults above, not to the other source.

Offline runs do not require keys and ignore both environment and local provider settings. Snapshots still match on model ID, prompt, and inputs, not the provider URL.

### Local CRM notes and lookalikes

To add private account notes, create the gitignored `data/crm.local.yml`:

```yaml
accounts:
  your-account.example:
    proprietary_info: "Ask which team owns the pilot."
```

Notes are matched by exact account domain and shown only in the local company summary. They are not passed to the model, saved in run traces, or used as outreach evidence. The separate checked-in `data/crm.yml` contains confirmed public Devin customers and their official sources. The lookalike label is a similarity heuristic, not a claim about the researched account.

A domain can be supplied with `--domain` if the name does not resolve uniquely. Install Poppler's `pdftotext` for direct PDF extraction; it is not needed for replay. Outbound email defaults to dry run.

### Free option: Gemini 3.1 Flash-Lite

Create a [Gemini API key in Google AI Studio](https://aistudio.google.com/apikey) and save it in **Settings → Research tools → Gemini API key** (stored as `GEMINI_API_KEY`). The UI prefills the Gemini endpoint and model under **Optional provider settings**. Saving the key also saves `OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/` and `OPENAI_MODEL=gemini-3.1-flash-lite` locally in the same call, but only for values missing locally—even if environment values exist. Existing local values are preserved unless explicitly edited. Environment-owned API keys are disabled in the UI and replacement keys are not saved. Google documents the [OpenAI-compatible base URL](https://ai.google.dev/gemini-api/docs/openai) and the [model ID with free API quota](https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite). If you use environment variables instead, set `GEMINI_API_KEY` in your shell environment and use:

```sh
export OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
export OPENAI_MODEL=gemini-3.1-flash-lite
```

The agent sends `temperature: 0` and uses `response_format: {"type": "json_schema", ...}` for structured pipeline calls (company facts, contacts, evidence wording, drafts, and feedback), falling back to `{"type": "json_object"}` only for unschematized callers. Live testing against the [Gemini Developer endpoint](https://ai.google.dev/gemini-api/docs/openai#structured-output) confirmed `gemini-3.1-flash-lite` accepts `temperature: 0` without error, while `json_object` alone failed on Gemini (returning a top-level JSON array on contact extraction instead of `{"contacts": [...]}` and failing company fact extraction on large real-account runs); passing an explicit `json_schema` enforces the top-level object. Hosted inference is not guaranteed bit-identical across live calls even at `temperature: 0` (and free-tier capacity can return transient HTTP 503s), so reproducible replays rely on cached snapshots. Google's [newest free-tier Flash](https://ai.google.dev/gemini-api/docs/pricing), `gemini-3.8-flash`, is not supported here because it [drops temperature control](https://ai.google.dev/gemini-api/docs/changelog).

Use only non-sensitive, non-confidential, non-personal data with the free tier; see [Google's data terms](https://ai.google.dev/gemini-api/terms). The agent estimates model spend using the published paid text rates even when inference is free.

### Offline demo accounts

- **Primary offline demo — UOB (`uob.com.sg`)**: run `agent run "UOB" --offline`, `agent loop "UOB" --offline`, or `agent serve --offline` and search for **UOB** to replay the cached Singapore run without API keys or network access. Pass `--domain uobgroup.com` for the separate group-domain recording.
- **Test fixture — Meridian Bank (`meridianbank.example`)**: retained as the fictional deterministic test fixture required by `AGENTS.md` (`agent run "Meridian Bank" --offline`).

### GitHub Models (retired)

GitHub [retired the free inference API on July 30, 2026](https://docs.github.com/en/rest/models/inference). The [former settings](https://github.com/github/codespaces-models/blob/main/samples/curl/basic.sh) (`https://models.github.ai/inference` and `openai/gpt-4o-mini`) are not a working setup; creating a GitHub personal access token will not restore access.

### Smaller-account offline demo

Run `agent run "Ternwheel Logistics" --offline` or search for **Ternwheel Logistics** in the offline web UI. This is the fictional Loom account, not a replay of a real company. Its `.example` sources provide two known sizing inputs: 86 employees and 18 engineers. Those score 0 points under the placeholder thresholds (0–2 is **small**), so the normal router picks **direct** email and LinkedIn for Mara Ellis without a band override.

To replay the feedback loop, start from the shipped settings, rules and positioning in a disposable clone. Edit Mara's first email by moving the entire **Could we scope a pilot?** paragraph immediately after the greeting; leave all other text and the subject unchanged. Submit the following exact feedback for Mara without tags:

> Put the pilot question before the supporting detail in direct first emails.

Approve the pending soft rule and regenerate. The pilot question moves up without changing the sourced hook. Run the same offline command twice with the rule still approved and use `agent diff-runs <first_run_id> <second_run_id>` to compare the matching drafts, route and RULES hash. From the approval screen, review the checks and use **Dry run** on the first email to write local output without delivering anything.

## Buying centres

Use `agent show <run_id> --step contacts` for the ranked contacts. Role confirmation is separate from reporting lines, which are predicted from `config/contact_hierarchy.yml`. Exa people-search hits use only the result title and URL; the agent never opens LinkedIn.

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

**Open in Gmail** needs no API setup. In **Review & approve**, enter the recipient email for each email draft, recheck, acknowledge any warnings, and tick **I reviewed the selected drafts**. Choose **Open in Gmail** to prepare the links, then use one link per email and send from Gmail. See [Gmail setup](docs/gmail-setup.md) for this workflow and the advanced CLI-only Gmail API modes.

In the interactive loop, choose a contact ID and touch number to review the draft and pre-send checks. Failed checks block send. Acknowledge each warning and answer yes to approve the dry run; blank input or EOF never approves. The loop writes local artifacts only. After a simulated send, you can log a reply or bounce and submit optional feedback. For the offline Meridian demo, choose `c_james`, touch `1`, then optionally log an `Interested` reply and submit the `too long` tag with no feedback text. Other offline feedback needs a matching snapshot; a missing snapshot is reported without making a live request. Proposed rules remain pending for separate approval.

`agent approve <run_id>` shows pre-send checks. Add `--contact c_james --touch 1 --send` to simulate that Meridian touch and repeat `--ack <check_id>` for each warning you accept. Dry runs write Markdown and CSV plus a local sent log; they deliver nothing. LinkedIn is copy/open only. To simulate a reply, use the same contact and touch with `--outcome replied --reply-tag Interested` instead of `--send`.

The never-invent check treats generated and rep-edited text the same. Only these exact, code-rendered lines are exempt because they make no factual assertions: `Hi <first name>,`, `Best,`, `Could we scope a pilot?`, `Would a short scope be useful?`, `Open to a short scope?`, and, on intro notes, `Would you feel comfortable introducing me to <intro person>?`, `Could you introduce me to <intro person>?`, `Feel free to forward the blurb below.`, and `No pressure if the timing isn't right.` The connector gets one email; the sourced, under-100-word passage to forward is enclosed by the exact standalone markers `--- Forwardable blurb ---` and `--- End forwardable blurb ---`. Indonesian and Vietnamese use fixed translations of the offer, CTA, and intro lines; the greeting and sign-off stay the same. The names must come from a sourced contact or warm-path record; a missing source blocks Send. If no permitted ask names the intro target, the intro step is marked blocked instead of saving incomplete copy.

Everything else—including an arbitrary question, “Thanks for reading,” or a P.S. attached to or following the sign-off—must match a fact with a source URL and event date. Unsupported text blocks Send; it is not a warning you can acknowledge. Pilot details and unverified case-study suggestions remain in draft metadata for review, not in sendable copy.

`agent feedback <run_id>` uses saved draft edits; add `--tag "too long"` or `--text "…"` to submit more context. Review the candidates with `agent rules list --run <run_id>`, approve explicitly with `agent rules approve <candidate_id>`, and then run `agent regenerate <run_id>`. Offline requests need exact snapshots; the Meridian edit-and-regenerate demo is covered in `tests/test_feedback.py`.

The write-up should distinguish hand-set scoring weights from the outcome report (contacts per positive reply, by signal). Fitting weights to those outcomes is a later step; v1 never retunes them.
