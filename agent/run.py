"""Run lifecycle: create run dirs, start traces, step stubs.

Pipeline steps 0–8 are implemented in build chunks 02–08. Until then each
step is a stub that records itself in the trace so the shape is already
correct end to end.
"""
import json
import re
import time
from datetime import date, datetime, timezone
from itertools import islice

from .config import ROOT, load_run_config, load_routing_config, rules_version, positioning_version
from .sources import DOMAIN, ascii_hostname
from .trace import atomic_text, write_trace, read_trace

OFFLINE_COMPANY_NAMES = {
    "uob": "UOB",
}


def offline_company_name(name):
    return OFFLINE_COMPANY_NAMES.get(" ".join(name.split()).casefold(), name)


def normalize_company(raw):
    """RULES: name/domain normalisation for step 0. No AI."""
    name = raw.strip()
    match = re.fullmatch(r"(?:https?://)?([^\s/:?#@]+?)/?", name, re.I)
    domain = ascii_hostname(match[1]) if match else ""
    return name, domain if DOMAIN.fullmatch(domain) else None


def new_run_id():
    return "r_" + time.strftime("%H%M%S") + "_" + hex(int(time.time() * 1000) % 0xFFFF)[2:]


def start_trace(raw_input, domain=None, offline=False, max_spend=None, view="ae"):
    run_cfg = load_run_config()
    routing_cfg = load_routing_config() or {}
    name, auto_domain = normalize_company(raw_input)
    mode = "offline" if offline else run_cfg.get("mode", "live")
    run_id = new_run_id()
    trace = {
        "run_id": run_id,
        "input": {
            "raw": raw_input,
            "name": name,
            "domain": domain or auto_domain,
            "domain_source": "given" if domain else ("resolved" if auto_domain else "unresolved"),
            "candidates": [],
            "view": view,
        },
        "mode": mode,
        "versions": {
            "routing_config": str(routing_cfg.get("version", "unknown")),
            "signals_config": "0.1",
            "rules": rules_version(),
            "positioning": positioning_version(),
            "prompts": "2026-11-28",
            "model": run_cfg.get("model") or "unset",
        },
        "sources": [],
        "facts": [],
        "deal_size": {"inputs": [], "total": 0, "known_inputs": 0, "band": "unknown",
                      "confidence": "low", "override": None,
                      "config_version": str(routing_cfg.get("version", "unknown"))},
        "contacts": [],
        "evidence": [],
        "dropped_evidence": [],
        "paths": {"warm_path_checked": "public_only", "connectors": [], "partners": [],
                  "partner_to_recruit": []},
        "route": {"name": "unrouted", "reason": "pipeline not yet implemented",
                  "actions": [], "cold_fallback": False},
        "drafts": [],
        "checks": [],
        "approvals": [],
        "exports": [],
        "outcomes": [],
        "feedback": [],
        "rule_candidates": [],
        "totals": {"tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0},
    }
    if mode == "live":
        trace["research_date"] = date.today().isoformat()
    run_dir = ROOT / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    write_trace(trace, run_dir / "trace.json")
    trace = read_trace(run_dir / "trace.json")
    return run_id, trace


def trace_path(run_id):
    return ROOT / "runs" / run_id / "trace.json"


def load_trace(run_id):
    trace = read_trace(trace_path(run_id))
    if trace.get("demo_fixture") == "dbs":
        from .dbs_demo import restore_verified_cio
        restore_verified_cio(trace)
    from .report_people import apply_verified_title
    apply_verified_title(trace)
    if (trace.get("ai_overview") or {}).get("imagine_url") and (trace.get("research_execution") or {}).get("state") != "running":
        from .report_people import include_reported_contacts
        include_reported_contacts(trace)
    return trace


def cleared_history():
    path = ROOT / "runs" / ".cleared-history.json"
    try:
        return set(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return set()


def clear_history(run_ids):
    if not all(re.fullmatch(r"[A-Za-z0-9_-]{1,100}", run_id) for run_id in run_ids):
        raise ValueError("Invalid run ID")
    ids = cleared_history().union(run_ids)
    path = ROOT / "runs" / ".cleared-history.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_text(path, json.dumps(sorted(ids)))


def list_runs(*, limit: int | None = None) -> list[dict]:
    """Summarize local traces in last-updated order, without opening a run."""
    if limit is not None and (type(limit) is not int or limit < 0):
        raise ValueError("Run history limit must be a non-negative integer")
    cleared = cleared_history()
    return [{**row, "history_cleared": True} if row["run_id"] in cleared else row
            for row, _ in islice(iter_run_records(), limit)]


def iter_run_records():
    """Read each valid local run once for history and reporting."""
    traces = []
    for path in (ROOT / "runs").glob("*/trace.json"):
        if path.is_symlink() or path.parent.is_symlink() or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", path.parent.name):
            continue
        try:
            if path.is_file():
                traces.append((path.stat().st_mtime_ns, path))
        except OSError:
            continue

    for timestamp, path in sorted(traces, key=lambda item: (-item[0], item[1].parent.name)):
        try:
            trace = read_trace(path)
        except (OSError, ValueError):
            continue
        if not isinstance(trace, dict) or trace.get("run_id") != path.parent.name or not isinstance(trace.get("input"), dict):
            continue
        account = trace["input"]
        identity = trace.get("company_identity") or {}
        yield {
            "run_id": trace["run_id"],
            **({"account_key": identity["account_key"]} if identity.get("account_key") else {}),
            "company": identity.get("display_name") or account.get("name") or account.get("raw") or account.get("domain"),
            "domain": account.get("domain"),
            "mode": trace.get("mode"),
            "view": account.get("view"),
            "updated_at": datetime.fromtimestamp(timestamp / 1_000_000_000, timezone.utc).isoformat().replace("+00:00", "Z"),
            "deal_band": trace["deal_size"].get("band") if isinstance(trace.get("deal_size"), dict) else None,
            "route": trace["route"].get("name") if isinstance(trace.get("route"), dict) else None,
            "signal_count": len(trace["evidence"]) if isinstance(trace.get("evidence"), list) else 0,
            "contact_count": len(trace["contacts"]) if isinstance(trace.get("contacts"), list) else 0,
            "draft_count": len(trace["drafts"]) if isinstance(trace.get("drafts"), list) else 0,
        }, trace


def save_trace(trace):
    write_trace(trace, trace_path(trace["run_id"]))
