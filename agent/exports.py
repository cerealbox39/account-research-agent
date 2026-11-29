"""Render saved trace content without re-running research."""
import csv
import io
import re

from .company import IDENTITY_DETAILS
from .evidence import evidence_summary
from .evidence_sources import iso_day, recorded_research_date, signal_recency
from .report_facts import annual_revenue, why_now
from .sources import profile_url, public_url

FIELDS = ("section", "id", "record", "field", "value", "source_url", "event_date")
SECTIONS = {
    "facts": "Sourced facts", "contacts": "Contacts", "evidence": "Evidence",
    "inactive_evidence": "Inactive evidence (context only)",
    "dropped_evidence": "Dropped evidence", "drafts": "Drafts", "checks": "Checks",
    "approvals": "Approvals", "outcomes": "Outcomes", "feedback": "Feedback",
    "rule_candidates": "Rule candidates", "deal_size": "Deal size", "route": "Route",
    "paths": "Paths", "sources": "Source health",
}


def flatten(value, field=""):
    if isinstance(value, dict):
        for name, child in sorted(value.items()):
            yield from flatten(child, f"{field}.{name}" if field else name)
    elif isinstance(value, list):
        for index, child in enumerate(value, 1):
            yield from flatten(child, f"{field}[{index}]")
    elif value is not None and value != "":
        yield field, str(value)


def export_records(trace):
    sources = {row["id"]: row.get("url", "") for row in trace["sources"]}
    facts = {row["id"]: row for row in trace["facts"]}
    reference = recorded_research_date(trace)
    evidence = evidence_summary(trace)
    yield "Account", "", trace["input"]["name"] or trace["input"]["domain"], [
        (key, trace["input"][key], "", "") for key in ("domain", "view") if trace["input"].get(key)
    ]
    if rev := annual_revenue(trace):
        qualifiers = []
        if rev["estimated"]:
            qualifiers.append("estimated")
        if rev["recency"] not in {"current", "unknown"}:
            qualifiers.append(rev["recency"])
        suffix = f" ({', '.join(qualifiers)})" if qualifiers else ""
        summary = f"{rev['display']} ({rev['currency']}, {rev['period']}){suffix} — {rev['claim']}"
        yield "Annual revenue", "", rev["period"], [("annual_revenue", summary, rev["url"], rev["event_date"] or "undated")]
    for idx, trigger in enumerate(why_now(trace), 1):
        yield "Why now", f"why_now_{idx}", trigger["label"], [(trigger["trigger"], trigger["text"], trigger["url"], trigger["event_date"])]
    for section, label in SECTIONS.items():
        if section == "evidence":
            data = [{key: value for key, value in card.items() if key != "sources"} for card in evidence["cards"]]
        elif section == "inactive_evidence":
            data = evidence["inactive_evidence"]
        else:
            data = trace.get(section)
        for row in ([data] if isinstance(data, dict) else data or []):
            key = row.get("id", "")
            title = next((row[field] for field in ("name", "signal", "subject", "type", "label")
                          if isinstance(row.get(field), str) and row[field]), key)
            if section == "facts":
                url, day = sources.get(row["source"], ""), row.get("event_date", "")
                identity = key.startswith(tuple(f"f_{kind}_" for kind in IDENTITY_DETAILS)) and "value" in row
                if url and (day or (identity and public_url(url))):
                    status = signal_recency(iso_day(day), reference)
                    field = f"claim ({status})" if status not in {"current", "unknown"} else "claim"
                    yield label, key, title, [(field, row["claim"], url, day or "undated")]
                continue
            if section == "inactive_evidence":
                yield label, key, title, [(f"claim ({row['recency']})", row["claim"], row["url"], row["event_date"] or "undated")]
                continue
            parts = [(field, value, "", "") for field, value in flatten(row) if field != "id"]
            if section in {"evidence", "drafts"}:
                parts = [part for part in parts if not part[0].startswith(("facts[", "facts_used["))]
                for fact_id in row.get("facts" if section == "evidence" else "facts_used", []):
                    fact = facts.get(fact_id) if isinstance(fact_id, str) else None
                    if fact and (url := sources.get(fact["source"])) and fact.get("event_date"):
                        parts.append(("supporting claim", fact["claim"], url, fact["event_date"]))
            if parts:
                yield label, key, title, parts


def markdown(value):
    return re.sub(r"([\\`*_\[\]<>&])", r"\\\1", value.strip()).replace("\n", "  \n  ")


def spreadsheet_cell(value):
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")) else value


def render_export(trace, format):
    if format == "csv":
        out = io.StringIO(newline="")
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(FIELDS)
        for section, key, title, parts in export_records(trace):
            for part in parts:
                writer.writerow([spreadsheet_cell(value) for value in (section, key, title, *part)])
        return out.getvalue()
    if format != "md":
        raise ValueError("Export format must be 'md' or 'csv'")
    lines = ["# Account research export"]
    previous = None
    for section, key, title, parts in export_records(trace):
        if section != previous:
            lines.extend(("", f"## {section}"))
            previous = section
        if title and section != "Sourced facts":
            lines.extend(("", f"### {markdown(title)}"))
        for field, value, url, day in parts:
            line = f"- **{markdown(field)}:** {markdown(value)}"
            if url and day:
                link = f"<{url}>" if profile_url(url) and not set(url) & {"<", ">"} else markdown(url)
                line += f" ({link} · {markdown(day)})"
            lines.append(line)
    return "\n".join(lines) + "\n"
