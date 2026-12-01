"""CLI shell over the core library. Nothing lives only in the UI or CLI.

Commands per SPEC.md §3. Steps not yet implemented are stubs that say which
build chunk implements them — `agent run` still writes a full-shape trace.
"""
import argparse
import json
import shutil
import subprocess
import sys
from importlib import import_module

import yaml

from .approval import REPLY_TAGS
from .company import ACCOUNT_DETAILS, search_company_candidates
from .config import ROOT, load_run_config
from .core import (
    RunStepError, approve_positioning, approve_rule, company_summary, contact_summary, edit_rule, evidence_summary, export_run, get_settings,
    key_status, list_rules, load_sequence, load_trace, record_outcome, refresh_positioning, regenerate, reroute, run_checks, send, start_run, submit_feedback,
)
from .drafts import settings_for
from .feedback import TAGS
from .routing import BANNER
from .sources import Exa, MissingSnapshot, ResearchError, Snapshots, Spend
from .trace import RULES_SECTIONS


def print_claim(fact, prefix="- "):
    date = fact.get("event_date") or "no event date"
    status = fact.get("recency")
    label = f" · {status}" if status and status != "current" else ""
    print(f"{prefix}{fact['claim']} [{fact['url']} · {date}{label}]")


def cmd_gmail_auth(_args):
    try:
        from .gmail import GmailSetupError, authenticate, status
        state = status()
        if state["authenticated"]:
            print("Gmail is already authenticated. Delete the Keychain entry to re-authorize.")
            return
        authenticate()
        print("Gmail authorized. The token is stored in your macOS Keychain.")
    except GmailSetupError as exc:
        print(exc, file=sys.stderr)
        return 1


def start_and_print_run(args, *, send_mode=None):
    try:
        run_id, trace = start_run(
            args.company, domain=getattr(args, "domain", None), offline=getattr(args, "offline", False),
            max_spend=getattr(args, "max_spend", None), view=getattr(args, "view", "ae"),
        )
    except RunStepError as exc:
        print(exc, file=sys.stderr)
        return
    if send_mode is None:
        send_mode = get_settings("run")["send_mode"]
    print(f"run_id: {run_id}")
    print(f"mode: {trace['mode']}  send_mode: {send_mode} (dry run delivers nothing)")
    print(f"Research date: {trace['research_date']}")
    print(f"trace: runs/{run_id}/trace.json")
    summary = company_summary(trace)
    print("\nKey account details:")
    for key, label in ACCOUNT_DETAILS.values():
        if detail := summary["account_details"][key]:
            print(f"- {label}: {detail['value']} [{detail['url']} · {detail['event_date'] or 'undated'}]")
        else:
            print(f"- {label}: Unknown")
    if rev := summary.get("annual_revenue"):
        tags = []
        if rev["estimated"]:
            tags.append("estimated")
        if rev["recency"] not in {"current", "unknown"}:
            tags.append(rev["recency"])
        note = f" ({', '.join(tags)})" if tags else ""
        print(f"- Annual revenue: {rev['display']} ({rev['currency']}, {rev['period']}){note} [{rev['url']} · {rev['event_date'] or 'undated'}]")
    else:
        print("- Annual revenue: Unknown")
    print(f"Expected deal band: {summary['deal_band']} — {BANNER}")
    if triggers := summary.get("why_now"):
        print("\nWhy now:")
        for row in triggers:
            print(f"- [{row['label']}] {row['text']} [{row['url']} · {row['event_date']}]")
    if relationships := summary["crm"]["relationships"]:
        print("\nCRM relationships (proprietary):")
        for row in relationships:
            print(f"- {row['name']} — {row['role']}; {row['status']}; owner: {row['owner']}")
    for title, facts in summary["sections"].items():
        print(f"\n{title}:")
        for fact in facts:
            print_claim(fact)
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
    evidence = evidence_summary(trace)
    print(f"\nEvidence (priors, not learned): {evidence['verdict']}")
    names = {row["id"]: row["name"] for row in trace["contacts"]}
    for card in evidence["cards"]:
        print(f"- {card['signal']} — {card['tier']} ({card['score']}, {card['independent_sources']} independent sources)")
        print(f"  {card['why_it_matters']} Pilot: {card['suggested_pilot']}")
        for fact in card["sources"]:
            print(f"  {fact['claim']} [{fact['url']} · {fact['event_date']}]")
        if card["contacts"]:
            print("  Related contacts: " + ", ".join(names[key] for key in card["contacts"] if key in names))
    for heading, rows in (("Public lifecycle", evidence["tech_stack"]), ("Supporting regulation", evidence["regulatory_context"])):
        for fact in rows:
            print_claim(fact, prefix=f"{heading}: ")
    footprint = evidence["ai_footprint"]
    print(f"AI-tool footprint: {footprint['angle']}")
    print(f"Devin position: {footprint['devin_position']} — {footprint['devin_position_basis']}")
    if footprint["tools"]:
        print("AI coding tools detected: " + ", ".join(footprint["tools"]))
    for fact in footprint["sources"]:
        print_claim(fact, prefix="  ")
    if evidence["inactive_evidence"]:
        print("Inactive evidence (context only):")
        for fact in evidence["inactive_evidence"]:
            print_claim(fact, prefix=f"- {fact['signal']}: ")
    if evidence["lookalike"]:
        match = evidence["lookalike"]
        print(f"Public lookalike: {match['name']} — {match['why']} [{match['url']}; {match['label']}]")
    if evidence["dropped"]:
        print("Dropped, and why:")
        for row in evidence["dropped"]:
            print(f"- {row['signal']}: {row['reason']}")
    if not evidence["drafts_enabled_by_default"]:
        print("Signal strength below strong-signal cutoff; drafts use a light-touch opener.")
    print_route(trace)
    print_drafts(trace)
    return run_id, trace


def cmd_run(args):
    if start_and_print_run(args) is None:
        return 1


def cmd_loop(args):
    interactive = sys.stdin.isatty()
    started = start_and_print_run(args, send_mode="dry_run" if interactive else None)
    if started is None:
        return 1
    run_id, trace = started
    if not interactive or not trace["drafts"]:
        return
    try:
        return review_draft(run_id, trace)
    except EOFError:
        return
    except (ResearchError, ValueError, FileNotFoundError) as exc:
        print(exc, file=sys.stderr)
        return 1


def review_draft(run_id, trace):
    print("\nDrafts for review:")
    drafts = {(row["contact"], row["touch"]): row for row in trace["drafts"]}
    for (contact, touch), row in sorted(drafts.items()):
        print(f"- {contact} · touch {touch} · Day {row['day']} · {row['channel']}")
    contact = input("Contact ID (blank to stop): ").strip()
    if not contact:
        return
    touch = input("Touch number (blank to stop): ").strip()
    if not touch:
        return
    touch = int(touch)
    draft = drafts.get((contact, touch))
    if draft is None:
        raise ValueError("Choose a contact and touch from the draft list")
    if draft["subject"]:
        print(f"Subject: {draft['subject']}")
    print(draft["text"])

    scope = {"contact_ids": [contact], "touch": touch}
    checks = run_checks(run_id, **scope)
    for row in checks:
        print(f"{row['result'].upper()} {row['id']}: {row['detail']}")
    if any(row["result"] == "fail" for row in checks):
        print("Dry-run send blocked by pre-send checks.", file=sys.stderr)
        return 1
    acknowledged = []
    for row in checks:
        if row["result"] == "warn":
            if input(f"Acknowledge {row['id']}? [y/N] ").strip().lower() not in {"y", "yes"}:
                return
            acknowledged.append(row["id"])
    if input("Approve dry-run send? [y/N] ").strip().lower() not in {"y", "yes"}:
        return
    result = send(run_id, **scope, send_mode="dry_run", acknowledged_warnings=acknowledged)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if not result["exports"]:
        return 1

    if any(row["status"] == "sent" for row in result["outcomes"]):
        status = input("Simulated outcome (replied/bounced, blank to skip): ").strip().lower()
        if status:
            if status not in {"replied", "bounced"}:
                raise ValueError("Choose replied or bounced")
            reply_tag = None
            if status == "replied":
                reply_tag = input(f"Reply tag ({', '.join(REPLY_TAGS.values())}): ").strip()
            outcome = record_outcome(run_id, contact, touch, status=status, reply_tag=reply_tag)
            print(json.dumps(outcome, indent=2, ensure_ascii=False))

    tags = ask_feedback_tags()
    text = input("Feedback text (blank for none): ").strip()
    if tags or text:
        try:
            candidates = submit_feedback(run_id, contact_id=contact, tags=tags, text=text)
        except MissingSnapshot as exc:
            print("The dry-run send is saved, but offline mode has no recorded model response for this feedback. "
                  "No rules were proposed and nothing was sent to the model. "
                  "Use a preset tag, or run without --offline to turn free text into rules.", file=sys.stderr)
            print(exc, file=sys.stderr)
            return 1
        print(json.dumps(candidates, indent=2, ensure_ascii=False))


def ask_feedback_tags():
    while True:
        answer = input(f"Feedback tags ({', '.join(sorted(TAGS))}; comma-separated, blank for none): ")
        tags = [tag.strip() for tag in answer.split(",") if tag.strip()]
        unknown = [tag for tag in tags if tag.casefold().replace("’", "'") not in TAGS]
        if not unknown:
            return tags
        names = ", ".join(f'"{tag}"' for tag in unknown)
        verb = "is not a preset tag" if len(unknown) == 1 else "are not preset tags"
        print(f"{names} {verb}. Choose tags from the list, "
              "or leave this blank and type your own note at the next prompt.", file=sys.stderr)


def print_route(trace):
    deal, route, paths = trace["deal_size"], trace["route"], trace["paths"]
    print(f"\nRouting — {BANNER}")
    print(f"Deal band: {deal['band']} ({deal['total']} points; {deal['known_inputs']} known inputs; confidence: {deal['confidence']})")
    for item in deal["inputs"]:
        print(f"- {item['name']}: {item['value']} ({item['label']}; {item['pts']} pts; source: {item['source']})")
    if deal["override"]:
        print(f"REP band override: {deal['override']['reason']}")
    held = [row["name"] for row in paths["connectors"] if not row.get("intro_gate")]
    if paths["warm_path_checked"] == "none_found" and held:
        print(f"Weak warm path: {', '.join(held)} (held)")
    else:
        print(f"Warm path checked: {paths['warm_path_checked']}")
    for row in paths["connectors"]:
        print(f"- {row['name']}: {row['level']} ({row['score']}); intro gate: {'pass' if row['intro_gate'] else 'hold'} — {row['evidence']}")
    for row in paths["partners"]:
        source = f" [{row['source']} · {row['event_date']}]" if row.get("source") else ""
        print(f"- {row['name']}: {row['status']}{source}")
    for row in paths["partner_to_recruit"]:
        url = next((source["url"] for source in trace["sources"] if source["id"] == row["source"]), row["source"])
        print(f"- Partner to recruit: {row['name']} [{url} · {row['event_date']}]")
    print(f"Route: {route['name']} — {route['reason']}")
    print("Actions: " + "; ".join(route["actions"]))


def cmd_route(args):
    try:
        reroute(args.run_id, band=args.band, reason=args.reason)
    except (ValueError, ResearchError, FileNotFoundError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print_route(load_trace(args.run_id))


def print_drafts(trace):
    versions = trace["versions"]
    print(f"\nDrafts — rules v{versions['rules']} · positioning v{versions['positioning']}")
    rulebook = list_rules(run_id=trace["run_id"])
    if rulebook["version"] == versions["rules"]:
        for row in rulebook["rules"]:
            if row["enabled"]:
                print(f"  {row['kind']}: {row['text']}")
    if not trace["drafts"]:
        print("No personal drafts generated.")
    for step in load_sequence(trace["run_id"]):
        if step["status"] == "blocked":
            print(f"- {step['contact']} · Day {step['day']} · {step['channel']} · Blocked: {step['reason']}")
    for draft in trace["drafts"]:
        strength = draft.get("signal_strength_label") or "Strong signal"
        heading = f"- {draft['contact']} · Day {draft['day']} · {draft['channel']} · {strength} · ICP {draft['icp_badge']} ({draft['icp_branch']})"
        if draft["collapsed"]:
            print(f"{heading} · FALLBACK cold draft (collapsed; use agent show {trace['run_id']} --step drafts)")
            continue
        if draft["label"] == "FALLBACK_COLD":
            heading += " · FALLBACK: cold, no warm path found"
        print(f"{heading} · focus {draft['focus_signal']}")
        if draft["subject"]:
            print("  Subject: " + draft["subject"])
        print("  " + draft["text"].replace("\n", "\n  "))
        if first_touch := draft.get("first_touch"):
            proof = draft.get("proof")
            if proof and proof["published_metric"] in draft["text"]:
                print(f"  Proof used: {proof['name']} · {proof['published_metric']} · {proof['url']}")
            else:
                print("  Proof used: No matching case study cited.")
            print(f"  {first_touch['angle']} · {first_touch['why']}")


def cmd_regenerate(args):
    try:
        regenerate(args.run_id, contact_id=args.contact, focus_signal=args.focus_signal, use_notes=args.use_notes)
    except (ResearchError, ValueError, FileNotFoundError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print_drafts(load_trace(args.run_id))


def cmd_positioning(args):
    try:
        result = approve_positioning(args.approve) if args.approve else refresh_positioning(offline=args.offline)
    except (ResearchError, ValueError, FileNotFoundError) as exc:
        print(exc, file=sys.stderr)
        return 1
    if result["status"] == "pending":
        print(f"Positioning proposal: {result['id']} (pending approval)")
        print(result["diff"], end="")
    elif result["status"] == "approved":
        print(f"Approved positioning v{result['version']}")
    else:
        print("No dated positioning changes found")


def cmd_show(args):
    trace = load_trace(args.run_id)
    if args.step == "company":
        print(json.dumps(company_summary(trace), indent=2, ensure_ascii=False))
    elif args.step:
        print(json.dumps(trace.get(args.step, {}), indent=2, ensure_ascii=False))
    else:
        print(json.dumps(trace, indent=2, ensure_ascii=False))


def copy_to_clipboard(content):
    for command in (("pbcopy",), ("wl-copy",), ("xclip", "-selection", "clipboard"), ("clip.exe",)):
        if not shutil.which(command[0]):
            continue
        try:
            result = subprocess.run(command, input=content.encode("utf-8"), stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0:
            return True
    return False


def cmd_export(args):
    format = "md" if args.format == "clipboard" else args.format
    content = export_run(args.run_id, format=format)
    out = ROOT / "outbox" / args.run_id
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"export.{format}"
    path.write_bytes(content.encode("utf-8"))
    if args.format == "clipboard":
        if copy_to_clipboard(content):
            print("Copied Markdown to clipboard")
        else:
            print(content, end="")
            return
    print(f"exported: {path}")


def cmd_diff_runs(args):
    a, b = load_trace(args.run_a), load_trace(args.run_b)
    keys = sorted(set(a) | set(b))
    for key in keys:
        if key in ("run_id",):
            continue
        if a.get(key) != b.get(key):
            section = "RULES" if key in RULES_SECTIONS else "AI/mixed"
            print(f"{key}: DIFFERS [{section}]")
        else:
            print(f"{key}: same")
    print(f"rules_hash a={a.get('rules_hash', '')[:20]}… b={b.get('rules_hash', '')[:20]}…")


def cmd_rules(args):
    try:
        if args.action != "list" and not args.id:
            raise ValueError("Supply a rule or candidate ID")
        if args.action == "list":
            result = list_rules(run_id=args.run)
        elif args.action == "approve":
            result = approve_rule(args.id, run_id=args.run)
        else:
            result = edit_rule(args.id, text=args.text, enabled=args.enabled, delete=args.delete)
    except (ResearchError, ValueError, FileNotFoundError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))


def cmd_feedback(args):
    try:
        result = submit_feedback(args.run_id, contact_id=args.contact, tags=args.tag, text=args.text)
    except (ResearchError, ValueError, FileNotFoundError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))


def cmd_approve(args):
    try:
        scope = {"contact_ids": args.contact, "touch": args.touch}
        if args.outcome:
            if len(args.contact or []) != 1 or args.touch is None:
                raise ValueError("Recording an outcome requires one --contact and --touch")
            result = record_outcome(args.run_id, args.contact[0], args.touch, status=args.outcome, reply_tag=args.reply_tag)
        elif args.send:
            recipients = {}
            for item in args.recipient:
                if "=" not in item:
                    raise ValueError("Use --recipient contact=email@example.com")
                key, _, value = item.partition("=")
                recipients[key.strip()] = value.strip()
            send_mode = args.send_mode or load_run_config().get("send_mode", "dry_run")
            result = send(args.run_id, **scope, send_mode=send_mode, acknowledged_warnings=args.ack,
                          approved=args.approved, recipient_emails=recipients)
        else:
            result = {"checks": run_checks(args.run_id, **scope)}
    except (ValueError, FileNotFoundError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if args.send and not result.get("exports") and not (result.get("delivery") or {}).get("delivered"):
        return 1



CONFIG_FILES = (
    "config/connectors.yml", "config/contact_hierarchy.yml", "config/drafts.yml",
    "config/outreach-templates.yml", "config/partners.yml", "config/rep_prefs.yml",
    "config/routing.yml", "config/run.yml", "config/signals.yml",
)


def check_config_files():
    problems = []
    for relpath in CONFIG_FILES:
        path = ROOT / relpath
        if not path.is_file():
            problems.append(f"{relpath} is missing")
            continue
        try:
            if not isinstance(yaml.safe_load(path.read_text(encoding="utf-8")), dict):
                problems.append(f"{relpath} is not a YAML mapping")
        except (OSError, UnicodeError, ValueError, yaml.YAMLError):
            problems.append(f"{relpath} is not readable YAML")
    if problems:
        print("Config files: " + "; ".join(problems) + ".")
        return False
    try:
        load_run_config()
    except (ValueError, KeyError) as exc:
        print(f"Config files: config/run.yml is invalid: {exc}.")
        return False
    try:
        settings_for()
    except (ValueError, KeyError, TypeError) as exc:
        print(f"Config files: config/drafts.yml is invalid: {exc}.")
        return False
    print(f"Config files: all {len(CONFIG_FILES)} parse and load.")
    return True


def cmd_doctor(_args):
    python_ok = sys.version_info >= (3, 10)
    print(f"Python: {'.'.join(map(str, sys.version_info[:3]))} (requires 3.10 or later)")
    configs_ok = check_config_files()
    try:
        keys = key_status()
    except ValueError:
        keys = {}
        print("Provider settings: local key file cannot be read.")
    for name, status in keys.items():
        source = {"env": "environment", "local": "local settings", "missing": "not set"}[status["source"]]
        print(f"{name}: {source}")
    live_ready = keys.get("TAVILY_API_KEY", {}).get("present") and any(
        keys.get(name, {}).get("present") for name in ("OPENAI_API_KEY", "OPENROUTER_API_KEY")
    )
    print("Live research: required keys are set (not tested)." if live_ready
          else "Live research: set a Tavily key and an OpenAI or OpenRouter key.")

    snapshots = Snapshots(offline=True, root=ROOT)
    try:
        candidates, _ = search_company_candidates("UOB", Exa(snapshots, Spend(0)))
        found = any(row["domain"] == "uob.com.sg" for row in candidates)
    except ResearchError:
        found = False
    print(f"Offline fixture for UOB: {'found' if found else 'missing or unreadable'}")
    offline_ready = python_ok and found
    model_snapshots = any((ROOT / "snapshots" / "model").glob("*.json"))
    print(f"Offline model snapshots: {'found' if model_snapshots else 'missing'}")
    offline_ready = offline_ready and model_snapshots
    try:
        import_module(".web", __package__)
        import_module("uvicorn")
    except ImportError:
        print('Web UI: optional dependencies missing. Run: pip install ".[serve]"')
    else:
        print("Web UI: serve dependencies are installed.")
    print("Offline replay: ready." if offline_ready else "Offline replay: not ready.")
    return 0 if offline_ready and configs_ok else 1


def cmd_serve(args):
    try:
        from .web import serve
    except ImportError:
        print('Web dependencies missing. Run: pip install ".[serve]"', file=sys.stderr)
        return 2
    if not 1 <= args.port <= 65535:
        print("Port must be between 1 and 65535", file=sys.stderr)
        return 2
    serve(host=args.host, port=args.port, offline=args.offline)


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

    route = sub.add_parser("route")
    route.add_argument("run_id")
    route.add_argument("--reuse-research", action="store_true")
    route.add_argument("--band")
    route.add_argument("--reason")
    route.set_defaults(func=cmd_route)

    regen = sub.add_parser("regenerate")
    regen.add_argument("run_id")
    regen.add_argument("--contact")
    regen.add_argument("--focus-signal")
    regen.add_argument("--use-notes", action="store_true")
    regen.set_defaults(func=cmd_regenerate)

    positioning = sub.add_parser("refresh-positioning")
    positioning_options = positioning.add_mutually_exclusive_group()
    positioning_options.add_argument("--offline", action="store_true")
    positioning_options.add_argument("--approve", metavar="PROPOSAL_ID")
    positioning.set_defaults(func=cmd_positioning)

    e = sub.add_parser("export")
    e.add_argument("run_id")
    e.add_argument("--format", choices=["md", "csv", "clipboard"], default="md")
    e.set_defaults(func=cmd_export)

    d = sub.add_parser("diff-runs")
    d.add_argument("run_a")
    d.add_argument("run_b")
    d.set_defaults(func=cmd_diff_runs)

    approve = sub.add_parser("approve")
    approve.add_argument("run_id")
    approve.add_argument("--contact", action="append")
    approve.add_argument("--touch", type=int)
    approve.add_argument("--ack", action="append", default=[])
    approve.add_argument("--send-mode", choices=["dry_run", "gmail_draft", "gmail_send"],
                         help="dry_run writes the outbox only; gmail_draft creates Gmail drafts for review; gmail_send delivers immediately")
    approve.add_argument("--approved", action="store_true",
                         help="Confirm you reviewed the drafts; required for gmail_draft and gmail_send")
    approve.add_argument("--recipient", action="append", default=[],
                         help="Recipient email as contact-id=address or name=address; repeatable")
    action = approve.add_mutually_exclusive_group()
    action.add_argument("--send", action="store_true")
    action.add_argument("--outcome", choices=["sent", "replied", "bounced"])
    approve.add_argument("--reply-tag")
    approve.set_defaults(func=cmd_approve)

    gmail = sub.add_parser("gmail-auth", help="Authorize Gmail delivery once; the token is stored in the macOS Keychain")
    gmail.set_defaults(func=cmd_gmail_auth)

    ru = sub.add_parser("rules")
    ru.add_argument("action", nargs="?", choices=["list", "approve", "edit"], default="list")
    ru.add_argument("id", nargs="?")
    ru.add_argument("--run")
    ru.add_argument("--text")
    toggle = ru.add_mutually_exclusive_group()
    toggle.add_argument("--enable", dest="enabled", action="store_true")
    toggle.add_argument("--disable", dest="enabled", action="store_false")
    toggle.add_argument("--delete", action="store_true")
    ru.set_defaults(enabled=None)
    ru.set_defaults(func=cmd_rules)

    feedback = sub.add_parser("feedback")
    feedback.add_argument("run_id")
    feedback.add_argument("--contact")
    feedback.add_argument("--tag", action="append", default=[])
    feedback.add_argument("--text", default="")
    feedback.set_defaults(func=cmd_feedback)

    web = sub.add_parser("serve", help="Open the local research interface")
    web.add_argument("--host", default="127.0.0.1", help="127.0.0.1 or localhost only")
    web.add_argument("--port", type=int, default=8000)
    web.add_argument("--offline", action="store_true", help="Replay local snapshots without API keys")
    web.set_defaults(func=cmd_serve)

    doctor = sub.add_parser("doctor", help="Check local offline and live research readiness")
    doctor.set_defaults(func=cmd_doctor)

    loop = sub.add_parser("loop")
    loop.add_argument("company")
    loop.add_argument("--offline", action="store_true", help="Replay local snapshots without API keys")
    loop.set_defaults(func=cmd_loop)

    args = p.parse_args(argv)
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
