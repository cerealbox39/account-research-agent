Live working state for the Account Cracker bot. Schema: ../knowledge/account-record.md.
- preferences.yml: global rep preferences. depth starts unset (ask TL;DR or full first). lengths holds every length cap the lint reads. sequence holds the outreach steps (suggested default days 0/0/3/7, confirmed at setup). send.mode starts null (ask manual or auto on the first researched-and-drafted account).
- rules.yml: standing rules. Starter rules only; rep rules are appended by Apply Rep Feedback.
- <account-slug>.yml: one shared account and evidence record per account (claims with source labels, people with buckets, signals, hypotheses, selected_contacts, proof_search, drafts, send_queue).
- track-state.yml: accounts (media dedupe ids for Track Accounts) and tracked_accounts (every account with a sent email, per-contact Gmail thread, status and due dates).
- sent-log.yml: one row per email the Gmail send tool confirmed, with message and thread ids.
- runs/<date>-<account>.md: the run log after every run, with a replay snapshot. Export only when Brie asks.
- feedback-log.md: dated log of every approved preference or correction and the check it added.
Recipient addresses are only ever ones Brie pasted (send_queue). No credentials, no inbox mail bodies, no live CRM data.
