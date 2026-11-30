# Work queue

Source of truth for outstanding requests. Rules:

- Items stay on this list until the work is **completed and merged to main in a PR**. Partially done or open-but-unmerged work stays on the list.
- New requests are inserted where they make sense by priority; reorder when needed.
- Work proceeds from the top item down.
- When asked "where are you at", answer from this list.

## Queue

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
