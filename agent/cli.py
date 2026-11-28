"""CLI shell over the core library. Nothing lives only in the UI or CLI.

Commands per SPEC.md §3. Steps not yet implemented are stubs that say which
build chunk implements them — `agent run` still writes a full-shape trace.
"""
import argparse
import json
import sys

from .company import company_summary, research_company
from .config import ROOT, load_run_config
from .contact_research import research_contacts
from .contacts import contact_summary
from .run import start_trace, load_trace, save_trace
from .sources import ResearchError

PENDING = {
    "route": "build chunk 05 (routing) implements this",
    "regenerate": "build chunk 08 (feedback) implements this",
    "approve": "build chunk 07 (checks and send) implements this",
    "feedback": "build chunk 08 (feedback) implements this",
    "refresh-positioning": "build chunk 06 (drafts/positioning) implements this",
    "serve": "build chunk 09 (web UI) implements this",
}


def cmd_run(args):
    cfg = load_run_config()
    max_spend = getattr(args, "max_spend", None)
    run_id, trace = start_trace(
        args.company, domain=getattr(args, "domain", None), offline=getattr(args, "offline", False),
        max_spend=max_spend, view=getattr(args, "view", "ae"),
    )
    trace["pipeline_status"] = {
        "company": "pending", "contacts": "pending",
        "evidence": "stub — chunk 04", "route": "stub — chunk 05",
        "drafts": "stub — chunk 06", "checks": "stub — chunk 07",
        "send": "stub — chunk 07", "feedback": "stub — chunk 08",
    }
    for step, research in (("company", research_company), ("contacts", research_contacts)):
        try:
            research(trace, cfg, max_spend)
        except ResearchError as exc:
            trace["pipeline_status"][step] = str(exc)
            save_trace(trace)
            print(f"{step.capitalize()} research failed ({run_id}): {exc}", file=sys.stderr)
            return 1
        trace["pipeline_status"][step] = "complete"
    save_trace(trace)
    print(f"run_id: {run_id}")
    print(f"mode: {trace['mode']}  send_mode: {cfg['send_mode']} (dry run delivers nothing)")
    print(f"trace: runs/{run_id}/trace.json")
    summary = company_summary(trace)
    print(f"Expected deal band: {summary['deal_band']}")
    for title, facts in summary["sections"].items():
        print(f"\n{title}:")
        for fact in facts:
            print(f"- {fact['claim']} [{fact['url']} · {fact['event_date']}]")
    print("\nWhat we don't know:")
    for gap in summary["what_we_dont_know"]:
        print(f"- {gap}")
    print("\nSource health:")
    for source in summary["source_health"]:
        print(f"- {source['type']}: {source['status']} — {source['reason']} ({source.get('url', 'no URL')})")
    contacts = contact_summary(trace)
    names = {row["id"]: row["name"] for row in trace["contacts"]}
    print("\nBuying centres:")
    for label, rows in contacts["buying_centres"].items():
        if rows:
            print(f"{label}:")
        for row in rows:
            selection = "included" if row["include_in_plan"] else "not included"
            print(f"- #{row['rank']} {row['name']} — {row['title']} ({row['role_status']}; {selection})")
            print(f"  {row['reason']}")
            if row["profile_url"]:
                print(f"  Open source/profile: {row['profile_url']}")
            if row["reports_to"]:
                print(f"  Reports to: {names[row['reports_to']]} (predicted from title hierarchy)")
    if contacts["missing_roles"]:
        print("\nMissing roles:")
        for title in contacts["missing_roles"]:
            print(f"- {title}: no named lead identified")


def cmd_show(args):
    trace = load_trace(args.run_id)
    if args.step == "company":
        print(json.dumps(company_summary(trace), indent=2, ensure_ascii=False))
    elif args.step:
        print(json.dumps(trace.get(args.step, {}), indent=2, ensure_ascii=False))
    else:
        print(json.dumps(trace, indent=2, ensure_ascii=False))


def cmd_export(args):
    trace = load_trace(args.run_id)
    out = ROOT / "outbox" / args.run_id
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"export.{args.format if args.format != 'clipboard' else 'md'}"
    path.write_text(json.dumps(trace, indent=2, ensure_ascii=False))
    print(f"exported: {path}")


def cmd_diff_runs(args):
    a, b = load_trace(args.run_a), load_trace(args.run_b)
    keys = sorted(set(a) | set(b))
    for key in keys:
        if key in ("run_id",):
            continue
        if a.get(key) != b.get(key):
            section = "RULES" if key in ("input", "mode", "versions", "deal_size", "paths", "route", "checks", "dropped_evidence") else "AI/mixed"
            print(f"{key}: DIFFERS [{section}]")
        else:
            print(f"{key}: same")
    print(f"rules_hash a={a.get('rules_hash', '')[:20]}… b={b.get('rules_hash', '')[:20]}…")


def cmd_rules(args):
    print("rules/rep-rules.md — candidate approval flow lands in chunk 08")
    print((ROOT / "rules/rep-rules.md").read_text()[:2000])


def cmd_stub(name):
    def inner(args):
        print(f"`agent {name}` is a stub: {PENDING[name]}")
        return 2
    return inner


def main(argv=None):
    p = argparse.ArgumentParser(prog="agent", description="Account research agent (local)")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run")
    r.add_argument("company")
    r.add_argument("--domain")
    r.add_argument("--offline", action="store_true")
    r.add_argument("--max-spend", type=float, default=None)
    r.add_argument("--view", choices=["ae", "sdr", "abm"], default="ae")
    r.set_defaults(func=cmd_run)

    s = sub.add_parser("show")
    s.add_argument("run_id")
    s.add_argument("--step")
    s.set_defaults(func=cmd_show)

    e = sub.add_parser("export")
    e.add_argument("run_id")
    e.add_argument("--format", choices=["md", "csv", "clipboard"], default="md")
    e.set_defaults(func=cmd_export)

    d = sub.add_parser("diff-runs")
    d.add_argument("run_a")
    d.add_argument("run_b")
    d.set_defaults(func=cmd_diff_runs)

    ru = sub.add_parser("rules")
    ru.add_argument("action", nargs="?", default="list")
    ru.add_argument("id", nargs="?")
    ru.set_defaults(func=cmd_rules)

    for name in PENDING:
        sp = sub.add_parser(name)
        sp.add_argument("args", nargs="*")
        sp.set_defaults(func=cmd_stub(name))

    loop = sub.add_parser("loop")
    loop.add_argument("company")
    loop.set_defaults(func=cmd_run)

    args = p.parse_args(argv)
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
