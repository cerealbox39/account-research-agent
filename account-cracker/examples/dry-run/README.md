# DBS dry run

DRY RUN. Not installed in Grok Bot. No message was sent.

Produced by `python -m lint` from `grok-bot/`. The inputs are the sanitised DBS record and the fixture leader. The checks are the lint tests.

- `01-signals.md` — one accepted initiative and the rejected items, including the stale CIO start.
- `02-drafts.md` — the Stripe source changing the opener, then the sources under the final email and LinkedIn note.
- `03-preference-and-correction.md` — the under-80 rule on a fresh run, and the segment figure kept out.
- `04-media-scans.md` — the same items twice, no duplicate delivery, X left as a gap.
- `05-new-leader-fixture.md` — the leader decay (60 full, half every 30, zero after 180), because DBS has no qualifying start.
- `06-crack-account.md` — the one-pass recommendation. Cold only because the warm path was checked and none was found.
- `07-sequence-send-gate.md` — send mode not chosen, lint fail blocks a send, manual approval, LinkedIn copy-only, Tracked Account, due steps, wrong-person reply (fixture ids, nothing sent).
- `08-run-log-sample.md` — a rendered run log with the replay snapshot (fixture).
- `workspace/` — the preference, rule, account, signal, and dedupe files a later run would read.

Verified live on 2026-12-03: the EBANX and Itaú customer pages. Not verified here: the DBS pages (snippets from the saved demo), a transcript, or an X search.
