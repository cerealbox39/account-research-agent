"""Check a live account record: python -m lint.check state/<account>.yml [--rules state/rules.yml] [--prefs state/preferences.yml]

Runs the same executable gates the dry run uses, on the bot's own working files.
Exit 0 means every executable check passed. Exit 1 lists what failed.
Caps (word counts, LinkedIn length) come from preferences, not constants.
"""
import argparse
import sys
from pathlib import Path

import yaml

from .drafting import lint_draft, lint_followups, lint_swap
from .packet import lint_record, warm_recommendation
from .dry_run import catalog
from .prefs import merged

ROOT = Path(__file__).resolve().parent.parent


def load(path):
    path = Path(path)
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def check_record(record, rules, preferences):
    signals = record.get("signals") or []
    account = record.get("account") or {}
    people = record.get("people") or []
    claims = record.get("claims") or []
    drafts = record.get("drafts") or []
    errors = list(lint_record(record, signals) or [])
    examples = catalog()
    for d in drafts:
        errors.extend(
            f"{d.get('id')}: {e}"
            for e in lint_draft(
                d, facts=claims, signals=signals, people=people, rules=rules, catalog=examples,
                account=account, use_cases=d.get("use_cases") or [], context=d.get("context") or "",
                preferences=preferences,
            )
        )
    if drafts:
        errors.extend(lint_swap(drafts))
        errors.extend(lint_followups(drafts, examples))
    return errors


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("record")
    ap.add_argument("--rules", default=str(ROOT / "state" / "rules.yml"))
    ap.add_argument("--prefs", default=str(ROOT / "state" / "preferences.yml"))
    args = ap.parse_args(argv)
    record = load(args.record)
    rules = load(args.rules).get("rules") or []
    preferences = merged(load(args.prefs))
    errors = check_record(record, rules, preferences)
    warm = warm_recommendation(record.get("account") or {})
    print(f"Warm path: {warm['next']} - {warm['detail']}")
    print(f"Checked {len(record.get('claims') or [])} claims, {len(record.get('people') or [])} people, "
          f"{len(record.get('signals') or [])} signals, {len(record.get('drafts') or [])} drafts against {len(rules)} rules "
          f"and preference revision {preferences.get('revision')}.")
    if errors:
        print("FAILED:")
        for e in errors:
            print(f"- {e}")
        return 1
    print("PASSED: every executable check.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
