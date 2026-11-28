"""Shared application API for the CLI and local UI."""
from typing import Any, Iterable

from .approval import append_outcomes, check_plan, outcome, save_sequence, write_dry_run
from .company import company_summary, normalize_domain, research_company, search_company_candidates
from .config import load_run_config, load_yaml, positioning_version, rules_version
from .contact_research import research_contacts
from .contacts import add_contact, contact_summary, set_included, verify_contact
from .drafts import edit_saved_draft, read_sequence, research_drafts, settings_for, write_draft_settings, write_sequence
from .evidence import evidence_summary, research_evidence
from .exports import render_export
from .positioning import apply_positioning, propose_positioning
from .routing import research_route, write_connectors
from .run import load_trace, normalize_company, save_trace, start_trace, trace_path
from .sources import Exa, ResearchError, Snapshots, Spend

Record = dict[str, Any]

__all__ = [
    "RunStepError", "search_accounts", "start_run", "load_trace", "save_trace", "company_summary",
    "contact_summary", "add_contact", "set_included", "verify_contact", "evidence_summary", "export_run",
    "reroute", "edit_draft", "regenerate", "refresh_positioning", "approve_positioning",
    "run_checks", "send", "load_sequence", "record_outcome",
    "submit_feedback", "list_rules", "approve_rule", "edit_rule",
    "list_research_notes", "add_research_comment", "list_research_feedback", "submit_research_feedback",
    "approve_research_feedback", "get_settings", "update_settings", "load_panel_order", "save_panel_order",
    "reset_panel_order",
]


class RunStepError(ResearchError):
    def __init__(self, run_id: str, step: str, error: ResearchError):
        self.run_id = run_id
        self.step = step
        super().__init__(f"{step.capitalize()} research failed ({run_id}): {error}")


def search_accounts(query: str, *, offline: bool = False, max_spend: float | None = None) -> list[Record]:
    name, domain = normalize_company(query)
    if not name:
        return []
    if domain:
        domain = normalize_domain(domain)
        return [{"name": domain, "domain": domain, "url": f"https://{domain}/"}]
    config = load_run_config()
    snapshots = Snapshots(offline or config["mode"] == "offline")
    spend = Spend(config["max_spend"] if max_spend is None else max_spend)
    candidates, _ = search_company_candidates(name, Exa(snapshots, spend))
    return candidates


def start_run(
    company: str, *, domain: str | None = None, offline: bool = False,
    max_spend: float | None = None, view: str = "ae",
) -> tuple[str, Record]:
    config = load_run_config()
    run_id, trace = start_trace(company, domain=domain, offline=offline, max_spend=max_spend, view=view)
    trace["pipeline_status"] = {
        "company": "pending", "contacts": "pending",
        "evidence": "pending", "route": "pending",
        "drafts": "pending", "checks": "pending",
        "send": "pending", "feedback": "stub — chunk 08",
    }
    for step, research in (("company", research_company), ("contacts", research_contacts), ("evidence", research_evidence),
                           ("route", research_route), ("drafts", research_drafts)):
        try:
            research(trace, config, max_spend)
        except ResearchError as exc:
            trace["pipeline_status"][step] = str(exc)
            save_trace(trace)
            raise RunStepError(run_id, step, exc) from exc
        trace["pipeline_status"][step] = "complete"
    save_trace(trace)
    write_sequence(trace_path(run_id).with_name("sequence.yml"), trace, config["send_mode"])
    return run_id, load_trace(run_id)


def reroute(run_id: str, *, band: str | None = None, reason: str | None = None) -> Record:
    trace = load_trace(run_id)
    research_route(trace, band=band, reason=reason, reuse=True)
    trace["pipeline_status"]["route"] = "complete"
    save_trace(trace)
    return load_trace(run_id)["route"]


def export_run(run_id: str, *, format: str = "md") -> str:
    return render_export(load_trace(run_id), format)


def edit_draft(
    run_id: str, contact_id: str, channel: str, touch: int, *, text: str,
    subject: str | None = None, facts_used: Iterable[str] | None = None,
) -> Record:
    trace = load_trace(run_id)
    row = edit_saved_draft(trace, contact_id, channel, touch, text, subject, facts_used)
    save_trace(trace)
    return row


def regenerate(
    run_id: str, *, contact_id: str | None = None, focus_signal: str | None = None, use_notes: bool = False,
) -> list[Record]:
    if use_notes:
        raise NotImplementedError("Chunk 08 — My notes")
    trace = load_trace(run_id)
    config = load_run_config()
    drafts = research_drafts(trace, config, contact_id=contact_id, focus_signal=focus_signal)
    trace["pipeline_status"]["drafts"] = "complete"
    save_trace(trace)
    write_sequence(trace_path(run_id).with_name("sequence.yml"), trace, config["send_mode"])
    return drafts


def refresh_positioning(*, offline: bool = False) -> Record:
    return propose_positioning(offline or load_run_config()["mode"] == "offline")


def approve_positioning(proposal_id: str) -> Record:
    return apply_positioning(proposal_id)


def run_checks(
    run_id: str, *, contact_ids: Iterable[str] | None = None, touch: int | None = None,
    recipient_emails: dict[str, str] | None = None,
) -> list[Record]:
    trace = load_trace(run_id)
    _, trace["checks"] = check_plan(trace, load_sequence(run_id), None if contact_ids is None else tuple(contact_ids),
                                   touch, recipient_emails or {}, account_aliases(trace))
    trace["pipeline_status"]["checks"] = "complete"
    save_trace(trace)
    return trace["checks"]


def account_aliases(trace):
    return (load_run_config().get("domain_aliases") or {}).get(trace["input"]["domain"], [])


def send(
    run_id: str, *, contact_ids: Iterable[str] | None = None, touch: int | None = None,
    send_mode: str = "dry_run", acknowledged_warnings: Iterable[str] = (), approved: bool = False,
    recipient_emails: dict[str, str] | None = None,
) -> Record:
    if send_mode != "dry_run":
        raise ValueError("Only dry_run is available; no live mailbox is connected")
    trace = load_trace(run_id)
    path = trace_path(run_id)
    steps = load_sequence(run_id)
    drafts, checks = check_plan(trace, steps, None if contact_ids is None else tuple(contact_ids), touch,
                                recipient_emails or {}, account_aliases(trace))
    trace["checks"] = checks
    trace["pipeline_status"]["checks"] = "complete"
    acknowledged = set(acknowledged_warnings)
    result = {"send_mode": send_mode, "checks": checks, "outcomes": [], "exports": {}}
    if any(row["result"] == "fail" or row["result"] == "warn" and row["id"] not in acknowledged for row in checks):
        save_trace(trace)
        return result
    event = f"send-{len(trace['approvals']) + 1:03}"
    result["exports"] = write_dry_run(path.parents[2] / "outbox" / run_id / event, drafts,
                                      {row["id"]: row for row in trace["contacts"]})
    copies = {row["id"] for row in drafts if row["channel"] != "email"}
    for step in steps:
        if step["id"] in copies:
            step["status"] = "copy_ready"
    for draft in drafts:
        if draft["channel"] == "email":
            result["outcomes"].append(outcome(trace, steps, draft["contact"], draft["touch"], "sent", None, send_mode))
    trace["outcomes"].extend(result["outcomes"])
    trace["exports"].append({"id": event, "send_mode": send_mode, "formats": result["exports"]})
    trace["approvals"].append({"id": event, "drafts": [row["id"] for row in drafts], "send_mode": send_mode,
                               "acknowledged_warnings": sorted(acknowledged & {row["id"] for row in checks if row["result"] == "warn"})})
    trace["pipeline_status"]["send"] = "complete"
    save_sequence(path.with_name("sequence.yml"), trace, send_mode, steps)
    append_outcomes(path.with_name("sent-log.yml"), result["outcomes"] or [
        {"id": event, "status": "copy_ready", "send_mode": send_mode, "drafts": sorted(copies)}])
    save_trace(trace)
    return result


def load_sequence(run_id: str, *, contact_id: str | None = None) -> list[Record]:
    rows = read_sequence(trace_path(run_id).with_name("sequence.yml"))
    return [row for row in rows if contact_id is None or row["contact"] == contact_id]


def record_outcome(run_id: str, contact_id: str, touch: int, *, status: str, reply_tag: str | None = None) -> Record:
    trace = load_trace(run_id)
    steps = load_sequence(run_id)
    path = trace_path(run_id)
    row = outcome(trace, steps, contact_id, touch, status, reply_tag, "dry_run")
    trace["outcomes"].append(row)
    save_sequence(path.with_name("sequence.yml"), trace, "dry_run", steps)
    append_outcomes(path.with_name("sent-log.yml"), [row])
    save_trace(trace)
    return row


def submit_feedback(
    run_id: str, *, contact_id: str | None = None, tags: Iterable[str] = (), text: str = "",
) -> list[Record]:
    raise NotImplementedError("Chunk 08 — feedback")


def list_rules(*, run_id: str | None = None) -> Record:
    raise NotImplementedError("Chunk 08 — versioned rules")


def approve_rule(candidate_id: str, *, run_id: str | None = None) -> Record:
    raise NotImplementedError("Chunk 08 — rule approval")


def edit_rule(
    rule_id: str, *, text: str | None = None, enabled: bool | None = None, delete: bool = False,
) -> Record:
    raise NotImplementedError("Chunk 08 — rule edits")


def list_research_notes(run_id: str) -> list[Record]:
    raise NotImplementedError("Chunk 08 — research notes")


def add_research_comment(
    run_id: str, *, quote: str, section: str, author: str, text: str, fact_id: str | None = None,
) -> Record:
    raise NotImplementedError("Chunk 08 — research notes")


def list_research_feedback(run_id: str) -> list[Record]:
    raise NotImplementedError("Chunk 08 — research review queue")


def submit_research_feedback(
    run_id: str, *, kind: str, section: str, quote: str | None = None, fact_id: str | None = None,
    text: str = "", source_url: str | None = None,
) -> Record:
    raise NotImplementedError("Chunk 08 — research review queue")


def approve_research_feedback(run_id: str, item_id: str, *, refresh_source: bool = False) -> Record:
    raise NotImplementedError("Chunk 08 — research review approval")


def get_settings(section: str | None = None) -> Record:
    files = ("routing", "signals", "partners", "connectors", "rep_prefs")
    if section is None:
        return {name: get_settings(name) for name in ("run", *files, "drafts", "versions")}
    if section == "run":
        config = load_run_config()
        return {key: config.get(key) for key in ("mode", "send_mode", "max_spend", "model")}
    if section in files:
        return load_yaml(f"config/{section}.yml") or {}
    if section == "drafts":
        return settings_for()
    if section == "versions":
        return {"rules": rules_version(), "positioning": positioning_version()}
    raise ValueError(f"Unknown settings section: {section}")


def update_settings(section: str, changes: Record) -> Record:
    if section == "connectors":
        return write_connectors(changes)
    if section == "drafts":
        return write_draft_settings(changes)
    raise NotImplementedError("Chunks 06–08 — rep settings")


def load_panel_order() -> list[str]:
    return list(load_yaml("config/rep_prefs.yml")["panel_order"])


def save_panel_order(panel_order: Iterable[str]) -> list[str]:
    raise NotImplementedError("Chunk 08 — shared panel preferences")


def reset_panel_order() -> list[str]:
    raise NotImplementedError("Chunk 08 — shared panel preferences")
