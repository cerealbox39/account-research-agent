"""Run lifecycle: create run dirs, start traces, step stubs.

Pipeline steps 0–8 are implemented in build chunks 02–08. Until then each
step is a stub that records itself in the trace so the shape is already
correct end to end.
"""
import json
import re
import time
from datetime import date, datetime, timezone
from pathlib import Path

from .config import ROOT, load_run_config, load_routing_config, rules_version, positioning_version
from .trace import write_trace, read_trace


def normalize_company(raw):
    """RULES: name/domain normalisation for step 0. No AI."""
    name = raw.strip()
    domain = None
    m = re.match(r"^(?:https?://)?([a-z0-9.-]+\.[a-z]{2,})/?$", name, re.I)
    if m and " " not in name:
        domain = m.group(1).lower()
    return name, domain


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
    return read_trace(trace_path(run_id))


def save_trace(trace):
    write_trace(trace, trace_path(trace["run_id"]))


def run_summary(path):
    """One run-history row from a trace.json path; None when unreadable."""
    try:
        trace = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(trace, dict) or not trace.get("run_id"):
        return None
    inputs = trace.get("input") or {}
    updated = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat().replace("+00:00", "Z")
    return {
        "run_id": trace["run_id"],
        "company": inputs.get("name") or inputs.get("raw") or "",
        "domain": inputs.get("domain"),
        "mode": trace.get("mode") or "live",
        "view": inputs.get("view") or "ae",
        "updated_at": updated,
        "deal_band": (trace.get("deal_size") or {}).get("band") or "unknown",
        "route": (trace.get("route") or {}).get("name") or "unrouted",
        "signal_count": len(trace.get("evidence") or []),
        "contact_count": len(trace.get("contacts") or []),
        "draft_count": len(trace.get("drafts") or []),
    }


def scan_runs(*, limit=None):
    """Newest-first run summaries from runs/*/trace.json. `limit` caps the list."""
    rows = []
    for path in (ROOT / "runs").glob("*/trace.json"):
        row = run_summary(path)
        if row is not None:
            rows.append((path.stat().st_mtime, row["run_id"], row))
    rows.sort(key=lambda entry: (-entry[0], entry[1]))
    summaries = [row for _, _, row in rows]
    return summaries[:limit] if limit is not None else summaries
