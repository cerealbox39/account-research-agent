# account-research-agent
Local account research agent for Cognition AEs — research, buying centres, evidence, drafts, dry-run send, feedback loop

## Company research

```sh
python -m pip install -e .
agent run "Meridian Bank" --offline
agent show <run_id> --step company
```

Meridian Bank is fictional. Offline runs replay recorded source and model responses without network access; missing snapshots are errors. The company brief links each extracted fact to its source and event date and reports unavailable sources separately.

Live research requires `EXA_API_KEY` for search and indexed content and `OPENAI_API_KEY` for fact extraction (default model: `gpt-4o-mini`). A domain can be supplied with `--domain` if the name does not resolve uniquely. SEC requests use the contact configured in `config/run.yml`; override it with `SEC_USER_AGENT` to use your own name or organisation and contact email. Install Poppler's `pdftotext` for direct PDF extraction; it is not needed for replay. Outbound email defaults to dry run.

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

`agent approve <run_id>` shows pre-send checks. Add `--contact c_james --touch 1 --send` to simulate that Meridian touch and repeat `--ack <check_id>` for each warning you accept. Dry runs write Markdown and CSV plus a local sent log; they deliver nothing. LinkedIn is copy/open only. To simulate a reply, use the same contact and touch with `--outcome replied --reply-tag Interested` instead of `--send`.

The unsupported-claim check is intentionally strict: a sentence you add to a draft is treated as a claim, even a sign-off or courtesy line such as “Thanks for reading.” Map it to a dated, sourced fact or remove it. An unsupported claim blocks Send; it is not a warning you can acknowledge.

`agent feedback <run_id>` uses saved draft edits; add `--tag "too long"` or `--text "…"` to submit more context. Review the candidates with `agent rules list --run <run_id>`, approve explicitly with `agent rules approve <candidate_id>`, and then run `agent regenerate <run_id>`. Offline requests need exact snapshots; the Meridian edit-and-regenerate demo is covered in `tests/test_feedback.py`.

The write-up should distinguish hand-set scoring weights from the outcome report (contacts per positive reply, by signal). Fitting weights to those outcomes is a later step; v1 never retunes them.
