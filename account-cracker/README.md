# Account Cracker for Grok Bot

A drop-in folder for Grok Bot: a paste-in prompt, eight skills, two routine specs (both off), the outreach rules, and a lint the owner can run. It is not installed in Grok Bot by being in this repo. Updated 3 Dec 2026 with Brie's decisions: the bot may send email through her connected Gmail, only when `python -m lint.send` allows it. See `BOT_PROMPT.installed.md` and `/home/ubuntu/repos/account-research-agent/manuals/account-cracker.md`.

The source of truth is the Account Cracker repo on `landing-design-pilot`: `rules/rep-rules.md`, `config/devin-outreach.md`, and `config/drafts.yml`. Copies live in `knowledge/`. The mapping of every lint rule is `knowledge/source-and-lint-rules.md`.

The reviewer branch is `review/current-app-on-main`. This folder does not change it, and it does not change the keyless DBS replay under `data/demos/dbs`.

## Setup

Python 3.10 or newer. PyYAML is already a dependency of the main app. From the repository root:

```bash
python3 -m pip install -e '.[dev,serve]'
cd grok-bot
python3 -m pytest -q
python3 -m lint
```

`pytest` runs the executable checks. `python -m lint` rewrites `examples/dry-run/` from those checks. Open `examples/dry-run/README.md` for the saved DBS output.

## First commands to try in Grok Bot, after you paste the prompt

Paste `BOT_PROMPT.md` into the bot. Add the `skills/` folders as private skills. Do not enable `routines/weekly-media-rundown.md`.

Then ask, in order:

1. Research DBS. Give me the short version.
2. Who should I speak to at DBS about Devin?
3. Why would DBS use Devin now?
4. Draft an email and a LinkedIn note for Eugene Huang at DBS. (After Brie picks from the contact list.)
5. Keep my emails under 80 words and stop using that outdated claim.
6. Crack DBS and get outreach ready.
7. Run this week's media rundown for my tracked accounts.

The bot should ask TL;DR or full before the first research if depth is not saved, and it should ask industry, signal definition, roles, and competitors before the first media scan. If it cannot see the app's tracked list, it should use `examples/sample-tracked-accounts.yml` and say that.

## Test checklist

- [ ] `python3 -m pytest -q` from `grok-bot/` passes.
- [ ] `python3 -m lint` completes and the dry-run pages match the tests.
- [ ] An accepted signal and a rejected signal are both in `examples/dry-run/01-signals.md`.
- [ ] The final email's claims each have a URL in `examples/dry-run/02-drafts.md`.
- [ ] A second run after "under 80 words" is shorter, and tone plus case studies are still on.
- [ ] The segment figure is excluded and the rep's comment is not a new fact.
- [ ] The second media scan does not repeat `media_joy` and still says X was not checked.
- [ ] The new-leader decay (60 full, half every 30, zero after 180) is demonstrated on the labelled fixture, not by pretending DBS has a qualifying start.
- [ ] `examples/dry-run/07-sequence-send-gate.md` shows a failing draft blocked from sending.
- [ ] `routines/reply-and-sequence-watch.md` still says `enabled: false`.
- [ ] The weekly routine file still says `enabled: false`.
- [ ] The original keyless DBS demo still passes (commands below).

## Keyless DBS demo

From the repository root, with no provider keys:

```bash
python3 -m agent.cli doctor
python3 -m pytest -q tests/test_web_integration.py::test_dbs_demo_replays_the_same_account_in_two_clean_workspaces
```

`doctor` should report `Offline fixture for DBS: found` and `Offline replay: ready.` The pytest posts DBS to the offline app twice, in temporary directories, with network calls blocked and provider keys unset.

To click through it:

```bash
python3 -m agent.cli serve --offline --port 8173
```

Open http://127.0.0.1:8173 and choose **Open DBS demo**. Stop the server with Ctrl+C. The demo's CRM notes are fictional.

## What is executable

`grok-bot/lint/` fails closed on sourced claims, numbers, word caps, banned phrases, the security lead, sponsor pilots, dates in openers, LinkedIn length, swapped names, cadence shape, case scope, the 60-day leader rule, hiring-clause blanks, and media dedupe.

The skills are the instructions: voice, which gap to chase, and the AE, SDR, and ABM wrappers. `knowledge/source-and-lint-rules.md` lists what was carried, changed, and dropped from the app.
