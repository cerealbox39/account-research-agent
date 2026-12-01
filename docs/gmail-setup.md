# Open in Gmail

**Open in Gmail** needs no Google Cloud project, OAuth credentials, or app setup. Sign in to Gmail in your browser. **Dry run** remains the CLI default and delivers nothing.

To review one email, open the contact's sequence and click **Review Step N**. Enter the recipient email at the top of the dialog and edit the subject or draft if needed. Tick **I've reviewed the draft** to save any edits and refresh the checks for that email. **Send via email** opens the prepared draft in Gmail. If the browser blocks the new tab, use **Open in Gmail** in the dialog. Click **Send** in Gmail, then tick **Confirm sent** and save to record it in outreach history. **Send later** leaves the draft available to reopen.

For bulk approval, open **Review & approve** from the Outreach plan:

1. Enter a recipient email for each email draft and tick **I reviewed the selected drafts**.
2. Pre-send checks refresh automatically. The checklist shows **Claims & facts sourced** and **Right person & company**. Failed rules, length, warm-path, and sequence checks show their reasons next to the button and block preparation. Check warnings don't block Gmail compose.
3. Click **Open in Gmail** to prepare one link per approved email. At this point the app records the approval as `gmail_compose` in the sent log and advances the sequence. Click each link individually in the **After-send log** to open its prefilled Gmail compose tab without triggering a burst of pop-ups. The links stay in the log when you return to the run.
4. Review the recipient, subject, and message in Gmail, then click **Send** there. The app can't confirm delivery. LinkedIn remains **Copy** and **Open profile**.

Open **Outreach → Sent & replies** to review messages by recipient across saved runs for the same account. You can log replies manually or connect Gmail. Prepared messages that have not been matched in Gmail can still be confirmed manually in **Drafts**.

## Connect Gmail for reply sync

1. Install the optional Gmail support with `pip install -e '.[gmail]'`. Set up the **Desktop app** OAuth client below if you have not done so.
2. Open **Connections** or **Sent & replies**, click **Connect Gmail**, and approve read-only access in your browser. Use the same mailbox you sent the outreach from.
3. In **Sent & replies**, click **Refresh**. Reopening the page also checks Gmail. Imported replies are saved on this computer and pause later outreach steps for that contact.

For a compose link, the app matches the saved recipient, subject, and body to a single message in Sent. If the message was substantially edited or Gmail finds more than one match, you can still confirm the send and log replies manually. The read-only connection is stored separately from the CLI sending permission. Use **Disconnect** to remove the local reply-sync connection.

## Google Cloud OAuth setup

These steps are shared by reply sync and the optional CLI sending modes.

### Steps

1. Go to [console.cloud.google.com](https://console.cloud.google.com) and sign in with the Google account you want to send from.
2. Create a project: open the project picker in the top bar, click **New project**, name it anything (for example `account-research-agent`), and create it. No organization needed.
3. Enable the Gmail API: in the left menu go to **APIs and services → Library**, search for **Gmail API**, open it, and click **Enable**.
4. Configure the consent screen: go to **APIs and services → OAuth consent screen**.
   - Choose **External** if offered, then create.
   - App name: anything (for example `Account research agent`). User support email: your own email.
   - Developer contact email: your own email. Save and continue through the remaining steps; defaults are fine.
   - Under **Test users**, add your own email address. While the app stays in testing mode only these users can authorize it, and that is all we need.
5. Create the OAuth client: go to **APIs and services → Credentials → Create credentials → OAuth client ID**.
   - Application type: **Desktop app**. Name: anything.
   - Download the JSON file when offered.
6. Open **Connections** in Account Cracker and choose the downloaded file under **Google Desktop OAuth file**. Click **Connect Gmail**. For manual setup, save the downloaded file as `credentials.json` outside this repo — we recommend `~/.config/account-research-agent/credentials.json`. Alternatively, point `GOOGLE_APPLICATION_CREDENTIALS` to the file.

### What happens after

For CLI sending, run `agent gmail-auth` once. A browser window opens, Google shows a warning that the app is unverified — that is expected for a personal testing app. Click **Advanced → continue** and approve. The token is stored in the system keyring when available; otherwise it is stored in `~/.config/account-research-agent/gmail-token.json` with user-only permissions. The app refreshes it when possible.

Use `agent approve <run_id> --send --send-mode gmail_draft --contact <contact_id> --touch <touch> --approved --recipient <contact_id>=<email>`, repeating `--ack <check_id>` for each warning you accept. Use `gmail_send` instead of `gmail_draft` only when you want to send immediately.

### Notes

- Personal-use apps are exempt from Google verification review; the unverified-app warning is the only friction, and you click through it once.
- If the CLI token expires, run `agent gmail-auth` again. For reply sync, use **Reconnect Gmail**.
- The CLI sending scope is `gmail.compose`, which covers creating drafts and sending mail, and nothing else — no reading your inbox.
