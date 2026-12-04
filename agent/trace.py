"""Deterministic run trace.

RULES sections must be byte-stable for the same input: stable key order,
sorted lists, ties broken by id. `rules_hash` covers the deterministic
sections only, so `agent diff-runs` can separate RULES vs AI differences.
"""
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

TRACE_VERSION = "2026-11-28"

TRACE_KEYS = [
    "run_id", "input", "mode", "research_date", "versions", "sources", "facts", "deal_size",
    "contacts", "evidence", "dropped_evidence", "inactive_evidence", "use_case_fit", "paths", "route", "drafts",
    "checks", "approvals", "exports", "outcomes", "feedback",
    "rule_candidates", "totals", "rules_hash",
]

# Sections produced by deterministic code/config only — never by the LLM.
RULES_SECTIONS = [
    "input", "versions", "deal_size", "paths", "route", "checks",
    "dropped_evidence", "research_date", "inactive_evidence",
]


def sort_key(item):
    if isinstance(item, dict) and "id" in item:
        return str(item["id"])
    return json.dumps(item, sort_keys=True, default=str)


def canonicalize(obj, *, keep_order=False):
    """Recursively sort lists of dicts by id and dict keys, for stable output."""
    if isinstance(obj, dict):
        return {k: canonicalize(obj[k], keep_order=k == "formatting") for k in sorted(obj)}
    if isinstance(obj, list):
        canon = [canonicalize(x) for x in obj]
        if not keep_order and all(isinstance(x, dict) for x in canon):
            return sorted(canon, key=sort_key)
        return canon
    return obj


def rules_hash(trace):
    rules_part = {k: trace.get(k) for k in RULES_SECTIONS
                  if k in trace or k not in {"research_date", "inactive_evidence"}}
    if isinstance(rules_part["versions"], dict):
        rules_part["versions"] = {k: v for k, v in rules_part["versions"].items() if k != "model"}
    canon = canonicalize(rules_part)
    blob = json.dumps(canon, sort_keys=True, separators=(",", ":"), default=str)
    return "sha256:" + hashlib.sha256(blob.encode()).hexdigest()


def write_trace(trace, path):
    trace = dict(trace)
    trace["rules_hash"] = rules_hash(trace)
    ordered = {}
    for key in TRACE_KEYS:
        if key in trace:
            ordered[key] = trace[key]
    for key in sorted(set(trace) - set(ordered)):
        ordered[key] = trace[key]
    ordered = canonicalize(ordered)
    # canonicalize sorts keys alphabetically; restore the stable top-level order
    final = {}
    for key in TRACE_KEYS:
        if key in ordered:
            final[key] = ordered[key]
    for key in ordered:
        if key not in final:
            final[key] = ordered[key]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(final, indent=2, ensure_ascii=False, default=str) + "\n"
    atomic_text(path, text)
    return text


def atomic_text(path, text):
    output = NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    temporary = Path(output.name)
    try:
        with output:
            output.write(text)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def read_trace(path):
    with open(path, encoding="utf-8") as f:
        trace = json.load(f)
    # Older writers sorted formatting runs. The saved plain body retains the original order.
    from .draft_format import draft_bodies
    for draft in trace.get("drafts") or ():
        if draft.get("formatting") and draft_bodies(draft["formatting"])[0] != draft.get("text"):
            draft.pop("formatting")
    return trace
