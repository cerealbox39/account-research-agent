"""Write the run log: python -m lint.runlog state/<account>.yml [--date YYYY-MM-DD]

Writes state/runs/<date>-<account>.md: inputs, sources and labels, signals accepted and rejected,
the contact list, drafts, lint results, and what was sent (with Gmail ids). The full record snapshot
is embedded so the run can be replayed with lint.check. Kept in the bot's own state; export only on request.
"""
import argparse
import sys
from datetime import date
from pathlib import Path

import yaml

from .check import check_record, load
from .people import contact_list
from .prefs import merged

ROOT = Path(__file__).resolve().parent.parent


def render(record, *, rules, preferences, sent_log, slug, run_day):
    preferences = merged(preferences)
    account = record.get("account") or {}
    errors = check_record(record, rules, preferences)
    lines = [f"# Run log: {account.get('name') or slug}, {run_day}", "",
             "Private bot state. Export only when Brie asks.", "",
             "## Inputs", "",
             f"- Account: {account.get('name')} ({account.get('domain')}). Research date: {account.get('research_date')}.",
             f"- Fit: {account.get('fit')} ({account.get('fit_reason') or 'no reason recorded'}).",
             f"- Preferences revision {preferences.get('revision')}: depth {preferences.get('depth')}, send mode {preferences['send'].get('mode')}.",
             f"- Warm path: {(account.get('warm_path') or {}).get('status', 'not_checked')}.", "",
             "## Sources", ""]
    for row in record.get("claims") or []:
        lines.append(f"- {row.get('id')} [{row.get('source_label', 'unlabelled')}] {row.get('url') or 'no url'} "
                     f"(event {row.get('event_date') or 'unknown'}, checked {row.get('date_checked')}, status {row.get('status')})")
    for row in record.get("proof_search") or []:
        lines.append(f"- proof_search {row.get('source')}: {row.get('query') or row.get('url')} on {row.get('date')}, {row.get('status')}")
    lines += ["", "## Signals", ""]
    for row in record.get("signals") or []:
        tail = f"rejected: {row.get('reject_reason')}" if row.get("status") == "rejected" else f"accepted ({row.get('signal_type')}, weight {row.get('weight', 1)})"
        lines.append(f"- {row.get('id')}: {tail}. {row.get('url')}")
    lines += ["", "## Contact list (Brie picks)", ""]
    for row in contact_list(record.get("people") or []):
        lines.append(f"- {row['group']}: {row['name']}, {row['title']} [{row['status']}] {row['reason'] or ''}".rstrip())
    picked = [row.get("id") for row in record.get("selected_contacts") or []]
    lines += ["", f"Picked by Brie: {', '.join(picked) or 'none yet'}.", "", "## Drafts", ""]
    for row in record.get("drafts") or []:
        lines += [f"### {row.get('id')} ({row.get('channel')}, {row.get('step') or row.get('kind')}) to {row.get('recipient_id')}", "",
                  f"Subject: {row.get('subject') or '-'}", "", "```", row.get("text") or "", "```", ""]
    lines += ["## Lint", "", "PASSED: every executable check." if not errors else "FAILED:"]
    lines += [f"- {e}" for e in errors]
    lines += ["", "## Sent", ""]
    sends = [row for row in (sent_log or {}).get("sends") or [] if row.get("account") == slug]
    lines += [f"- {row['draft_id']} to {row.get('contact_id')} at {row.get('sent_at')} (mode {row.get('mode')}), "
              f"Gmail message {row.get('gmail_message_id')}, thread {row.get('gmail_thread_id')}" for row in sends] or ["- Nothing sent."]
    lines += ["", "## Replay", "", "Save the snapshot below as a record file and run `python -m lint.check <file>`.", "",
              "```yaml", yaml.safe_dump(record, sort_keys=True, allow_unicode=True).rstrip(), "```", ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("record")
    ap.add_argument("--date", default=date.today().isoformat())
    ap.add_argument("--state", default=str(ROOT / "state"))
    args = ap.parse_args(argv)
    state = Path(args.state)
    slug = Path(args.record).stem
    text = render(load(args.record), rules=load(state / "rules.yml").get("rules") or [],
                  preferences=load(state / "preferences.yml"), sent_log=load(state / "sent-log.yml"),
                  slug=slug, run_day=args.date)
    out = state / "runs" / f"{args.date}-{slug}.md"
    n = 2
    while out.exists():  # never overwrite an earlier run from the same day
        out = state / "runs" / f"{args.date}-{slug}-{n}.md"
        n += 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
