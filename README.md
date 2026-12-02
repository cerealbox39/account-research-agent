# Account Cracker

Research a company, choose a contact, and draft outreach in a local web app. Start with the recorded DBS demo or connect research providers for a fresh Live search.

The current local app is on the [landing-design-pilot branch](https://github.com/cerealbox39/account-research-agent/tree/landing-design-pilot). The clone command below selects it.

## Run the DBS demo

On macOS or Linux, install Git and Python 3.10 or later with `venv` and `pip`. On Windows, use a Linux shell in WSL for these commands. The first install needs internet access. The demo then runs offline without provider keys, a database, or a frontend build.

```bash
git clone --branch landing-design-pilot https://github.com/cerealbox39/account-research-agent.git
cd account-research-agent
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[serve]'
agent serve --offline --port 8173
```

Open [Account Cracker](http://127.0.0.1:8173). Select **Open DBS demo**, then **Draft outreach** and choose a contact. Select **Email** or **LinkedIn** to see their drafts. Each demo launch creates a fresh editable copy of the bundled DBS report, including its fictional CRM notes.

To resume later, stop the server with Ctrl+C. From the same checkout, run `source .venv/bin/activate` and `agent serve --offline --port 8173` again. Open **Search history**, expand DBS, and select the saved run. Keep the checkout and its `runs/` directory. For updates and troubleshooting see the [startup guide](https://github.com/cerealbox39/account-research-agent/blob/landing-design-pilot/STARTUP.md).

## Run a Live search

Stop the demo server with Ctrl+C. From the same checkout and activated environment, install the pinned Tavily research backend and launch the app.

```bash
bash scripts/install-tavily-research.sh
agent serve --port 8173
```

Open **API Keys** and save a Tavily key and either an OpenAI or OpenRouter key. Select **Live** on the start screen and enter a company name or its official domain. OpenAI enables outreach rewriting and review. OpenRouter supports research and template drafts. A Live LinkedIn note needs OpenAI review before copying. Providers may charge for usage.

Keys saved in the app stay in the gitignored `config/local-keys.yml`. For shell setup, use `.env.example` as a reference and export the variables. Environment credentials take precedence.

## From research to outreach

- **Research** brings together Summary, Company Overview, AI Overview, and Internal Data. Follow the citations to inspect a finding. CRM notes in the DBS demo are fictional.
- **Draft outreach** opens a contact’s Email, LinkedIn, or Warm intro options. The direct sequence has a Day 0 email and LinkedIn note, a Day 3 follow-up, and a short Day 7 question. Email delivery happens in Gmail. Mark the step as sent in the app after sending.
- **Search history** reopens saved reports and drafts. Keep the checkout’s `runs/` directory when updating or restarting.

## Set preferences and correct a fact

In **Feedback → Draft preferences**, choose the length, tone, language, number of signals in the opening email, and whether to include customer case studies. Choose **Save preferences**. They apply across contacts on this local installation. Reopening a contact refreshes untouched, unsent DBS or Live drafts when these preferences change. Choose **Regenerate** to explicitly rewrite a sequence. Sent steps keep their saved text. The signal count applies to the opening email so the Day 7 follow-up stays a one-question reply. If the research has fewer distinct current signals than requested, the draft explains the gap. For a numeric opening-email limit, edit the maximum first-email word count under **Feedback → Active rules**. Live OpenAI rewriting also receives the per-step writing instructions. Offline drafting uses templates and recorded copy.

To flag a fact, select the relevant passage in Research, choose **Send feedback**, and mark it **Wrong** or **Outdated**. Research marks matching passages **Excluded from outreach**. Feedback shows the quoted passage and your comment. Matching evidence is excluded from subsequent drafts in that run. Approving the review extends the exclusion to matching research for the same account in other runs. A correction can include a public source for review. The drafting process uses eligible sourced facts and never promotes the comment itself to a verified claim.

Draft preferences are stored in the gitignored `config/drafts.local.yml`. The versioned defaults in `config/drafts.yml` apply on a fresh install. Free-form draft feedback can propose reusable rules, which you can review in Feedback.

## Troubleshooting and development

Run `agent doctor` to check the local installation. For startup and update commands, see the [startup guide](https://github.com/cerealbox39/account-research-agent/blob/landing-design-pilot/STARTUP.md). For API details, see the [Core API reference](https://github.com/cerealbox39/account-research-agent/blob/landing-design-pilot/docs/core-api.md). The [outreach guide](https://github.com/cerealbox39/account-research-agent/blob/landing-design-pilot/config/devin-outreach.md) defines the templates and cadence.

Run tests in a disposable clone. Some settings and rule tests write files or create local Git commits.

```bash
python -m pip install -e '.[dev,serve]'
python -m pytest -q
```

With Node 18 or later, run the browser UI regression suite using `node --test tests/web-ui.test.cjs`.

The bundled APAC name and domain directory includes data from [FinanceDatabase](https://github.com/JerBouma/FinanceDatabase/tree/ddb8432236b4ca145cefd505e44fb748eefd58b5/database/equities) under its [MIT license](https://github.com/cerealbox39/account-research-agent/blob/landing-design-pilot/agent/FinanceDatabase-LICENSE.txt).
