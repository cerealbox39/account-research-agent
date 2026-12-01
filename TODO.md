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
- [x] Update the manual-source and live account test fixtures for Tavily and OpenRouter.
- [ ] Open a PR from `account-cracker-source-preferences` and merge the changes.

### 12. Use Tavily for core company facts

- [ ] Verify the implemented Tavily-first and OpenRouter Free pipeline with live credentials. Check company facts, contacts, reports, drafts, and Exa fallback.
- [ ] Compare coverage and citation accuracy with saved Gemini-grounded runs on DBS, Deloitte, and Airwallex. Check that Tavily extraction preserves all eight Imagine.ai Snapshot fields.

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

## After build sign-off

- [ ] Remind the user to add a **Quick Tour** page after they confirm they're satisfied with the build. Walk through the key features, including account research, contacts, tracking accounts, outreach drafts, and Gmail reply sync.

## Verified

- [x] [Open in Gmail](docs/gmail-setup.md) end-to-end in a real Gmail inbox (confirmed by Brie).
