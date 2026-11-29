# Gmail delivery — one-time Google Cloud setup

This is the only part of Gmail delivery that requires you to click through Google yourself. It takes about ten minutes. Everything else is code.

## Steps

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
6. Save the downloaded file as `credentials.json` in a folder outside this repo — we recommend `~/.config/account-research-agent/credentials.json`. The app also looks for `GOOGLE_APPLICATION_CREDENTIALS` or a `credentials.json` path in Settings; never put it inside the repo.

## What happens after

Run `agent gmail-auth` once. A browser window opens, Google shows a warning that the app is unverified — that is expected for a personal testing app. Click **Advanced → continue** and approve. The token is stored in your macOS Keychain, not on disk in plaintext, and refreshes itself afterwards.

## Notes

- Personal-use apps are exempt from Google verification review; the unverified-app warning is the only friction, and you click through it once.
- If the token ever expires (testing-mode tokens can expire after 7 days of disuse), run `agent gmail-auth` again.
- The scope requested is `gmail.compose`, which covers creating drafts and sending mail, and nothing else — no reading your inbox.
