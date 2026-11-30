# Work queue

Source of truth for outstanding requests. Rules:

- Items stay on this list until the work is **completed and merged to main in a PR**. Partially done or open-but-unmerged work stays on the list.
- New requests are inserted where they make sense by priority; reorder when needed.
- Work proceeds from the top item down.
- When asked "where are you at", answer from this list.
- When the remaining Codex credit reaches 5%, save the current work, push the working branch, and record any open items here.

## Queue

### 11. Verify and ship the Tavily report and AI Overview

The local implementation uses Company Research Agent to plan targeted inquiries, search Tavily, curate results and extract sources. OpenRouter's free model turns the evidence into cited bullets. AI Overview uses Imagine.ai where a profile matches and falls back to Account Cracker evidence elsewhere.

- [ ] Run the pipeline with live Tavily and OpenRouter credentials. Use DBS or Deloitte to check the Imagine.ai path and Airwallex to check the fallback. Review source quality across all four Detailed Report cards, the top three Why Now reasons, the Devin recommendation and Recent Job Postings.
- [ ] Update the Gemini mocks in the two live replay test files. Nine failures reproduced on the original branch because the fixtures do not handle the existing Gemini grounded company-brief request.
- [ ] Open a PR from `account-cracker-source-preferences` and merge the changes.

### 12. Use Tavily for core company facts

- [ ] Make Tavily the primary search provider for industry, headquarters, products, headcount, revenue, ARR, and funding. Use field-specific queries, prefer official sources, and use a free OpenRouter model to extract cited values into the core account fields.
- [ ] Compare coverage and citation accuracy with Gemini's grounded search on DBS, Deloitte, and Airwallex before retiring the Gemini key requirement. Keep Exa available for contacts and reporting lines while Tavily's people search is evaluated separately.

### 13. Show progress during live research

- [ ] Show a loading spinner during the live run and update its status as the backend moves through **Creating prompts**, **Pulling data**, and **Creating summary**. Clear the spinner when the run completes or fails.

### 7. Search rules

- Detect AI tools in use from vendor customer case studies. Use the [Google Cloud Airwallex case study](https://cloud.google.com/customers/airwallex-ai) as a regression case. Tech stack should list Gemini on Vertex AI as confirmed engineering use for generating and reviewing test code, cite the case study, and leave the adoption date unknown if the source does not supply it. Keep customer-facing integrations, planned deployments, and incidental mentions separate from internal tool use.

### 8. Open Gmail immediately on "Send via email"

After confirming the email and clicking "Send via email", immediately open the draft in Gmail.

### 9. Add "Confirm sent" vs "Send later" checkbox to the send pop-up

In the remaining pop-up after opening Gmail, include a checkbox for "Confirm sent" vs "Send later".

### 10. Enable live run after submitting API keys

After submitting API keys, allow starting a live run.

## Verified

- [x] [Open in Gmail](docs/gmail-setup.md) end-to-end in a real Gmail inbox (confirmed by Brie).
