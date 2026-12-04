"""Resolve research flagged by a rep before using it in outreach."""
import re

import yaml

from .config import ROOT


def text_key(value):
    return " ".join(re.findall(r"\w+", (value or "").casefold()))


def disputed_research(trace):
    domain = (trace.get("input", {}).get("domain") or "").lower().removeprefix("www.")
    items = list(trace.get("feedback", []))
    path = ROOT / "knowledge" / "research-feedback.yml"
    if domain and path.exists():
        items.extend(row for row in yaml.safe_load(path.read_text(encoding="utf-8")) or []
                     if (row.get("account_domain") or "").lower().removeprefix("www.") == domain)
    ids, excerpts = set(), set()
    for row in items:
        if row.get("type") == "research_review" and row.get("kind") in {"wrong", "outdated"}:
            if row.get("fact_id") and (not row.get("run_id") or row["run_id"] == trace.get("run_id")):
                ids.add(row["fact_id"])
            if excerpt := text_key(row.get("quote")):
                excerpts.add(excerpt)
    excerpts.update(text_key(row.get("claim")) for row in trace.get("facts", []) if row["id"] in ids)
    return ids, excerpts - {""}


def disputed(holds, key, *texts):
    ids, excerpts = holds
    if key in ids:
        return True
    if not excerpts:
        return False
    for text in filter(None, texts):
        value = f" {text_key(text)} "
        if any(f" {quote} " in value for quote in excerpts):
            return True
    return False
