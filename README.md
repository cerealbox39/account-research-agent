# account-research-agent
Local account research agent for Cognition AEs — research, buying centres, evidence, drafts, dry-run send, feedback loop

## Company research

```sh
python -m pip install -e .
agent run "Meridian Bank" --offline
agent show <run_id> --step company
```

Meridian Bank is fictional. Offline runs replay recorded source and model responses without network access; missing snapshots are errors. The company brief links each extracted fact to its source and event date and reports unavailable sources separately.

Live research requires `EXA_API_KEY` for search and indexed content and `OPENAI_API_KEY` for fact extraction (default model: `gpt-4o-mini`). A domain can be supplied with `--domain` if the name does not resolve uniquely. For SEC filings, set `SEC_USER_AGENT` to your organisation and contact email. Install Poppler's `pdftotext` for direct PDF extraction; it is not needed for replay. Outbound email defaults to dry run.
