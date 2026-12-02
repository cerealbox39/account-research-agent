"""Shared application API for the CLI and local UI."""
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import nullcontext
from contextvars import copy_context
from copy import deepcopy
from datetime import datetime, timezone
from functools import partial
from hashlib import sha256
from typing import Any, Iterable, Literal, TypedDict
from urllib.parse import urlencode

from . import run
from .account_names import dbs_demo_candidate, known_candidates, learned_candidates, regional_candidates, rerun_target, selected_identity
from ._keys import _NAMES, _read_local_keys, _resolve_keys, _write_local_keys
from .approval import (
    EMAIL, OPEN, append_outcomes, canonical_domain, check_plan, current_route, outcome, outcome_entry,
    save_sequence, select_steps, warm_connectors, warm_intro_recipient_id, write_dry_run,
)
from .company import company_account_details, early_company_news, candidate_page_name, company_summary, normalize_domain, research_company, search_company_candidates
from .config import ROOT, load_run_config, load_yaml, positioning_version, rules_version
from .contact_report import contact_summary
from .contact_research import prefetch_contact_sources, research_contacts
from .contacts import add_contact, deprioritise_contact, name_key, rank_contact, restore_contact, set_included, verify_contact
from .draft_format import draft_bodies
from .drafts import (
    DELIVERED_STATES, LEGACY_DRAFT_DEFAULTS, copy_contents, edit_saved_draft, read_sequence, research_drafts,
    settings_for, use_whatsapp_copy, write_draft_settings, write_sequence,
)
from .evidence import evidence_summary, prefetch_evidence_searches, research_evidence
from .evidence_sources import recorded_research_date
from .exports import render_export
from .feedback import PANEL_ORDER, approve_research, comment, engineer_dashboard, outcome_metrics, propose_rules, queue_research, research_items, write_panel_order
from .model import (
    FALLBACK, GEMINI_FALLBACK_MODEL, GEMINI_FALLBACK_URL, ModelUnavailable, _parse_openai_base_url,
    _validate_openai_model, live_model, model_fallback_scope,
)
from .openai_research import search_reservation
from .partner_evidence import PartnerEvidence
from .positioning import apply_positioning, propose_positioning
from .rep_rules import apply_candidate, clean_rule_text, enforceable, read_rulebook, replace_active_rules, update_rule
from .research_execution import EXECUTION, REPORT_PARTS, ResearchExecution
from .research_overview import (
    early_ai_research, early_profile_discovery, report_sections_view, research_report_sections,
    retrieve_detailed_report, section_state,
)
from .report_people import early_people_search
from .routing import research_route, write_connectors
from .run import iter_run_records, list_runs, load_trace, normalize_company, offline_company_name, save_trace, start_trace, trace_path
from .sources import (
    MAX_SOURCE_PDF_BYTES, ResearchSearch, ResearchSite, MissingSnapshot, ResearchError, Snapshots, Spend,
    json_request, pdf_text, public_url, source_result,
)

Record = dict[str, Any]


class KeyStatus(TypedDict):
    present: bool
    source: Literal["env", "local", "missing"]
    local: bool


__all__ = [
    "RunStepError", "search_accounts", "start_run", "rerun_with_source", "list_runs", "load_trace", "save_trace", "company_summary",
    "PartnerEvidence", "contact_summary", "add_contact", "set_included", "verify_contact", "evidence_summary", "export_run",
    "reroute", "append_outreach_email", "whatsapp_eligibility", "prepare_whatsapp_draft", "edit_draft", "regenerate",
    "refresh_positioning", "approve_positioning",
    "run_checks", "send", "load_sequence", "next_steps", "record_outcome",
    "submit_feedback", "list_rules", "approve_rule", "edit_rule",
    "list_research_notes", "add_research_comment", "list_research_feedback", "submit_research_feedback",
    "approve_research_feedback", "get_settings", "update_settings", "load_panel_order", "save_panel_order",
    "reset_panel_order", "set_local_keys", "key_status", "local_key_settings", "validate_provider_keys",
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
    config = load_run_config()
    snapshots = Snapshots(offline or config["mode"] == "offline")
    if snapshots.offline and (candidate := dbs_demo_candidate(name)):
        return [candidate]
    if not snapshots.offline:
        lookup = normalize_domain(domain) if domain else name
        if rows := known_candidates(lookup) or learned_candidates(run.ROOT, lookup) or regional_candidates(lookup):
            return rows
    spend = Spend(config["max_spend"] if max_spend is None else max_spend)
    if domain:
        domain = normalize_domain(domain)
        row = {"name": domain, "domain": domain, "url": f"https://{domain}/"}
        return [{**row, **candidate_page_name(row, name, ResearchSite(snapshots, spend))}]
    exa = ResearchSearch(snapshots, spend)
    try:
        candidates, result = search_company_candidates(name, exa)
    except MissingSnapshot:
        alias = offline_company_name(name)
        if not snapshots.offline or alias == name:
            raise
        candidates, result = search_company_candidates(alias, exa)
    if not candidates and not snapshots.offline:
        if result.get("status") == "skipped" and result.get("provider") == "tavily":
            raise ResearchError("Add a Tavily key under Connections to search by company name.")
        if result.get("status") == "blocked":
            reason = result.get("reason") or "no response"
            raise ResearchError(f"Company search is unavailable ({reason}). Check your Tavily key and try again.")
    return candidates


@model_fallback_scope()
def start_run(
    company: str, *, domain: str | None = None, offline: bool = False,
    max_spend: float | None = None, view: str = "ae",
    manual_sources: tuple[Record, ...] = (), generate_drafts: bool = True, on_ready=None, lookup_metrics=None,
) -> tuple[str, Record]:
    config = load_run_config()
    if manual_sources and (offline or config["mode"] == "offline"):
        raise ValueError("Adding a source requires Live mode.")
    run_id, trace = start_trace(company, domain=domain, offline=offline, max_spend=max_spend, view=view)
    if trace["mode"] == "offline" and dbs_demo_candidate(company, domain):
        from .dbs_demo import open_demo
        result = open_demo(trace)
        if on_ready:
            on_ready(run_id)
        return result
    if trace["mode"] == "live" and (identity := selected_identity(company, trace["input"].get("domain"))):
        trace["company_identity"] = identity
    if manual_sources:
        trace["input"]["manual_sources"] = list(manual_sources)
    execution = None
    if trace["mode"] == "live":
        execution = ResearchExecution(save_trace, ready=on_ready, prior_stages=lookup_metrics)
    token = EXECUTION.set(execution)
    try:
        if execution:
            execution.checkpoint(trace)
        elif on_ready:
            on_ready(run_id)
        if execution and trace["input"].get("domain") and _resolve_keys("TAVILY_API_KEY")["TAVILY_API_KEY"][0]:
            with ThreadPoolExecutor(max_workers=7) as pool:
                execution.prefetch_pool = pool
                execution.overview_discovery = pool.submit(copy_context().run, early_profile_discovery,
                                                           dict(trace["input"]), execution)
                identity = {"input": dict(trace["input"]), "sources": [], "research_date": trace["research_date"]}
                key = _resolve_keys("OPENAI_API_KEY")["OPENAI_API_KEY"][0]
                cap = config["max_spend"] if max_spend is None else max_spend
                reservation = search_reservation()
                if key and reservation <= cap * 0.1:
                    execution.early_ai_spend = Spend(reservation)
                    execution.early_ai = pool.submit(copy_context().run, early_ai_research,
                                                     {**identity, "sources": []}, execution, key)
                # Tavily news needs only the selected identity and research date.
                if not generate_drafts:
                    execution.contact_sources = pool.submit(copy_context().run, prefetch_contact_sources, identity, execution)
                    inputs = (trace["input"]["name"], trace["input"]["domain"], recorded_research_date(trace))
                    execution.evidence_search = (inputs, pool.submit(
                        copy_context().run, prefetch_evidence_searches, *inputs,
                    ))
                execution.company_news = pool.submit(copy_context().run, early_company_news, identity, execution)
                if not generate_drafts and key and execution.early_ai and not manual_sources:
                    planning = deepcopy(trace)
                    known_profile = None
                    for summary, prior in iter_run_records():
                        if (summary["domain"] == trace["input"]["domain"] and summary["mode"] == "live"
                                and prior.get("research_execution", {}).get("state") == "complete"):
                            hints = company_account_details(prior)
                            planning["company_brief"] = {"details": {field: hints[field] for field in
                                ("industry", "hq_location") if hints.get(field)}}
                            known_profile = prior.get("ai_overview", {}).get("imagine_url")
                            break
                    allowance = (cap - reservation) * 0.25
                    if allowance >= reservation:
                        execution.early_detailed_spend = Spend(allowance)
                        execution.early_detailed = pool.submit(copy_context().run, retrieve_detailed_report,
                            planning, execution.early_detailed_spend)
                    people_budget = search_reservation(6)
                    if not known_profile and people_budget <= cap * 0.1:
                        execution.early_people_spend = Spend(people_budget)
                        execution.early_people = pool.submit(copy_context().run, early_people_search,
                            deepcopy(trace), key, execution.early_people_spend)
                return _finish_run(trace, config, max_spend, generate_drafts, execution)
        return _finish_run(trace, config, max_spend, generate_drafts, execution)
    except Exception:
        if execution and execution.state == "running":
            if execution.early_ai_spend or execution.early_detailed_spend or execution.early_people_spend:
                failure_spend = Spend(config["max_spend"] if max_spend is None else max_spend)
                failure_spend.add(trace["totals"])
                charge_early_research(execution, failure_spend)
                save_report_usage(trace, failure_spend)
            execution.checkpoint(trace, state="failed")
        raise
    finally:
        EXECUTION.reset(token)


RESEARCH_PHASES = {
    "company": "identifying_account", "contacts": "finding_contacts", "evidence": "checking_evidence",
    "route": "planning_outreach", "drafts": "creating_summary",
}


def _finish_run(trace, config, max_spend, generate_drafts, execution):
    run_id = trace["run_id"]
    name = trace["input"]["name"]
    alias = offline_company_name(name) if trace["mode"] == "offline" else name
    cap = config["max_spend"] if max_spend is None else max_spend
    available = cap - execution.early_ai_spend.maximum if execution and execution.early_ai_spend else cap
    if execution:
        for reserved in (execution.early_detailed_spend, execution.early_people_spend):
            if reserved:
                available -= reserved.maximum
    for attempt in dict.fromkeys((name, alias)):
        if attempt != name:
            trace = load_trace(run_id)
            trace["input"]["name"] = attempt
        trace["pipeline_status"] = dict.fromkeys(
            ("company", "contacts", "evidence", "route", "drafts", "checks", "send", "feedback"), "pending",
        )
        blocked_steps = []
        stages = [("company", research_company), ("contacts", research_contacts), ("evidence", research_evidence),
                  ("route", research_route)]
        if generate_drafts:
            stages.append(("drafts", partial(research_drafts, blocked_steps=blocked_steps)))
        for step, research in stages:
            try:
                with execution.stage(step) if execution else nullcontext():
                    research(trace, config, available if available != cap else max_spend)
            except ResearchError as exc:
                if attempt != alias and isinstance(exc, MissingSnapshot):
                    break
                trace["pipeline_status"][step] = str(exc)
                if trace["mode"] == "live" and isinstance(exc, ModelUnavailable):
                    # Let the source-backed report finish without another model call in this run.
                    trace["research_model_unavailable"] = {"step": step, "reason": str(exc)}
                    for later in ("contacts", "evidence", "route", "drafts"):
                        if trace["pipeline_status"][later] == "pending":
                            trace["pipeline_status"][later] = "deferred"
                    break
                save_trace(trace)
                raise RunStepError(run_id, step, exc) from exc
            trace["pipeline_status"][step] = "complete"
            if execution:
                if step == "company" and execution.prefetch_pool and not generate_drafts and not execution.early_detailed:
                    allowance = (available - trace["totals"]["cost_usd"]) * 0.25
                    keys = _resolve_keys("OPENAI_API_KEY", "OPENROUTER_API_KEY")
                    if allowance >= search_reservation() and any(value[0] for value in keys.values()):
                        execution.early_detailed_spend = Spend(allowance)
                        execution.early_detailed = execution.prefetch_pool.submit(
                            copy_context().run, retrieve_detailed_report, deepcopy(trace),
                            execution.early_detailed_spend, openrouter_unavailable=FALLBACK.get().openrouter_unavailable,
                        )
                        available -= allowance
                if step == "contacts" and execution.prefetch_pool and not generate_drafts and execution.domain_overview_search and not execution.early_people:
                    key = _resolve_keys("OPENAI_API_KEY")["OPENAI_API_KEY"][0]
                    reservation = search_reservation(6)
                    if key and reservation <= (available - trace["totals"]["cost_usd"]) * 0.25:
                        execution.early_people_spend = Spend(reservation)
                        execution.early_people = execution.prefetch_pool.submit(
                            copy_context().run, early_people_search, deepcopy(trace), key, execution.early_people_spend,
                        )
                        available -= reservation
                next_step = next((name for name, _ in stages if trace["pipeline_status"][name] == "pending"), None)
                execution.checkpoint(trace, RESEARCH_PHASES.get(next_step, "building_reports"))
        else:
            break
    report_spend = Spend(available)
    report_spend.add(trace["totals"])
    fallback = FALLBACK.get()
    fallback.report_spend = report_spend
    try:
        research_report_sections(trace, spend=report_spend)
    except (ResearchError, OSError) as exc:
        trace.setdefault("business_report", {"sections": {}, "status": str(exc)})
    if execution:
        charge_early_research(execution, report_spend)
    save_report_usage(trace, report_spend)
    write_sequence(trace_path(run_id).with_name("sequence.yml"), trace, config["send_mode"], blocked_steps=blocked_steps)
    if execution:
        for part, status in execution.parts.items():
            if status in {"pending", "running"}:
                execution.parts[part] = section_state(trace, part)
        execution.checkpoint(trace, "complete", state="complete")
    else:
        save_trace(trace)
    return run_id, load_trace(run_id)


def charge_early_research(execution, spend):
    for field in ("early_ai", "early_detailed", "early_people"):
        spend_field = field + "_spend"
        if usage := getattr(execution, spend_field):
            wait([getattr(execution, field)])
            spend.add({"cost_usd": usage.cost, "tokens_in": usage.tokens_in, "tokens_out": usage.tokens_out})
            setattr(execution, spend_field, None)


def save_report_usage(trace, spend):
    trace["totals"] = {"cost_usd": round(spend.cost, 8), "tokens_in": spend.tokens_in, "tokens_out": spend.tokens_out}
    if FALLBACK.get().used:
        trace["model_fallback"] = GEMINI_FALLBACK_MODEL


@model_fallback_scope()
def retry_report_section(run_id: str, section: str) -> None:
    trace = load_trace(run_id)
    if trace["mode"] != "live" or not trace["input"].get("domain") or section not in REPORT_PARTS:
        raise ValueError("Choose a supported report section from a Live run.")
    previous = trace.get("research_execution") or {}
    sections = {part: section_state(trace, part) for part in REPORT_PARTS}
    if sections[section] != "gap":
        raise ValueError("This report section already has supported findings.")
    spend = Spend(load_run_config()["max_spend"])
    spend.add(trace["totals"])
    FALLBACK.get().report_spend = spend

    def save_checkpoint(updated):
        metrics = updated["research_execution"]
        # Preserve original run timings and record a targeted retry separately.
        attempts = previous.get("section_retries", [])
        retry = {"section": section, "phase": metrics["phase"], "stages": metrics["stages"]}
        if "settled_ms" in metrics:
            retry.update(elapsed_ms=metrics["settled_ms"], result=metrics["sections"][section])
            attempts = [*attempts[-9:], retry]
        updated["research_execution"] = {
            **previous, "state": metrics["state"], "phase": metrics["phase"], "sections": metrics["sections"],
            "revision": previous.get("revision", 0) + metrics["revision"], "section_retries": attempts,
        }
        updated["research_execution"].setdefault("first_result_ms", metrics["first_result_ms"])
        if metrics["state"] == "running":
            updated["research_execution"]["retrying"] = section
        save_trace(updated)

    execution = ResearchExecution(save_checkpoint, first_result=previous.get("first_result_ms"))
    execution.parts.update(sections)
    token = EXECUTION.set(execution)
    try:
        research_report_sections(trace, spend=spend, only=section)
        save_report_usage(trace, spend)
        execution.checkpoint(trace, "complete", state="complete")
    except Exception:
        execution.parts[section] = section_state(trace, section)
        save_report_usage(trace, spend)
        execution.checkpoint(trace, "complete", state="complete")
        raise
    finally:
        EXECUTION.reset(token)


def rerun_with_source(run_id: str, *, url: str, pdf: bytes | None = None,
                      generate_drafts: bool = True) -> tuple[str, Record]:
    previous = load_trace(run_id)
    account = previous["input"]
    if previous["mode"] != "live" or load_run_config()["mode"] == "offline" or not account.get("domain"):
        raise ValueError("Add a source to a Live run with a resolved company domain.")
    url = public_url(url.strip())
    if not url:
        raise ValueError("Enter a public HTTP or HTTPS source URL.")
    entries = {item["url"]: item for item in account.get("manual_sources", ())}
    if url not in entries and len(entries) >= 5:
        raise ValueError("A run can use up to five added sources.")
    entry = {"url": url}
    if pdf is not None:
        if len(pdf) > MAX_SOURCE_PDF_BYTES or not pdf.startswith(b"%PDF-"):
            raise ValueError("Choose a PDF file up to 20 MB.")

        def extract():
            text = pdf_text(pdf)
            if not text:
                raise ValueError("This PDF has no readable text. Try a text-based copy.")
            return source_result("ok", "Read from an uploaded PDF", url=url, text=text)

        result = Snapshots(False).call("manual-source-pdf", (url, sha256(pdf).hexdigest()), extract, reuse=True)
        entry["snapshot"] = result["snapshot"]
    entries[url] = entry
    target = rerun_target(account)
    return start_run(target["name"], domain=target["domain"], view=account.get("view", "ae"),
                     manual_sources=tuple(entries.values()), generate_drafts=generate_drafts)


def reroute(run_id: str, *, band: str | None = None, reason: str | None = None) -> Record:
    trace = load_trace(run_id)
    research_route(trace, band=band, reason=reason, reuse=True)
    trace["pipeline_status"]["route"] = "complete"
    save_trace(trace)
    return load_trace(run_id)["route"]


def export_run(run_id: str, *, format: str = "md") -> str:
    return render_export(load_trace(run_id), format)


def _whatsapp_intro(trace: Record, contact_id: str, steps: list[Record]) -> tuple[Record | None, str | None]:
    if not any(row["id"] == contact_id and row["centre"] != "connector" for row in trace["contacts"]):
        return None, "Select a known outreach contact."
    if not warm_connectors(trace, contact_id):
        return None, "WhatsApp requires an eligible warm connector for this contact."
    if trace["route"]["name"] != "partner_or_warm_intro":
        return None, "The current outreach plan does not use a warm intro."
    open_ids = {row["id"] for row in steps if row["status"] in OPEN}
    draft = next((row for row in trace["drafts"] if row["contact"] == contact_id and row["id"] in open_ids
                  and row["route"] == "warm_intro" and row["kind"] == "intro_note"
                  and row["channel"] in {"email", "whatsapp"} and current_route(trace, row)), None)
    if draft is None:
        return None, "No open warm intro draft for the current connector; regenerate if the path changed."
    return draft, None


def whatsapp_eligibility(run_id: str, contact_id: str) -> Record:
    _, reason = _whatsapp_intro(load_trace(run_id), contact_id, load_sequence(run_id))
    return {"eligible": reason is None, "reason": reason}


def prepare_whatsapp_draft(run_id: str, contact_id: str) -> Record:
    raise ValueError("WhatsApp outreach has been retired.")


def append_outreach_email(run_id: str, contact_id: str, day: int, after_touch: int) -> Record:
    from . import outreach_guide, outreach_writer
    from .drafts import active_rules
    from .evidence import evidence_facts

    trace = load_trace(run_id)
    steps = load_sequence(run_id)
    own = [r for r in steps if r["contact"] == contact_id]
    drafts = [r for r in trace["drafts"] if r["contact"] == contact_id and r["route"] == "direct"]
    if not drafts or trace["input"]["view"] == "abm":
        raise ValueError("Generate a direct outreach sequence first.")
    if any(r["status"] in {"paused", "stopped"} for r in own) or any(
        o["contact"] == contact_id and o["status"] == "replied" for o in trace["outcomes"]
    ):
        raise ValueError("Follow-ups are paused after a reply.")
    if not own:
        raise ValueError("Generate a direct outreach sequence first.")
    latest = max(r["touch"] for r in own)
    repeat = next((r for r in drafts if r.get("added_after") == after_touch and r["day"] == day), None)
    if repeat:
        if not any(step["id"] == repeat["id"] for step in steps):
            write_sequence(trace_path(run_id).with_name("sequence.yml"), trace, load_run_config()["send_mode"],
                           blocked_steps=[r for r in steps if r["status"] == "blocked"])
        return repeat
    if latest != after_touch:
        raise ValueError("The sequence changed. Refresh before adding an email.")
    if type(day) is not int or day <= max(r["day"] for r in own):
        raise ValueError("Choose a day after the last step.")
    base = next((r for r in drafts if r.get("guide")), None)
    if not base:
        from .drafts import add_report_outreach_facts, company_news_facts
        contact = next(c for c in trace["contacts"] if c["id"] == contact_id)
        add_report_outreach_facts(trace)
        guide, _ = outreach_guide.select_context(trace, contact, company_news_facts(trace), evidence_facts(trace))
        base = {**LEGACY_DRAFT_DEFAULTS, **drafts[0], "guide": guide, "recipient": contact["name"],
                "label": "PRIMARY", "collapsed": False}
        for field in ("cold_template", "first_touch"):
            base.pop(field, None)
    row = {**base, "id": f"d_{contact_id}_{latest+1:02}", "touch": latest+1, "day": day,
           "channel": "email", "kind": "follow_up", "added_after": latest, "proof": None,
           "template_id": "guide_extra", "guide": {**base["guide"], "block": "Follow-up"}, "edit_diff": ""}
    row["facts_used"] = [base["guide"]["trigger"]] if base["guide"]["trigger"] else []
    title, body = outreach_guide.render(trace, row, evidence_facts(trace))
    row.pop("writing_pass", None)
    row.pop("formatting", None)
    row.update(subject=title, text=body)
    rules = active_rules((ROOT / "rules" / "rep-rules.md").read_text(encoding="utf-8"))
    outreach_writer.polish(trace, [row], evidence_facts(trace), settings_for(), rules, load_run_config()["max_spend"])
    row.update(word_count=len(row["text"].split()), original={"text": row["text"], "subject": row["subject"],
                                                              "facts_used": list(row["facts_used"])})
    trace["drafts"].append(row)
    save_trace(trace)
    write_sequence(trace_path(run_id).with_name("sequence.yml"), trace, load_run_config()["send_mode"],
                   blocked_steps=[r for r in steps if r["status"] == "blocked"])
    return row


def edit_draft(
    run_id: str, contact_id: str, channel: str, touch: int, *, text: str,
    subject: str | None = None, facts_used: Iterable[str] | None = None, formatting: list | None = None,
) -> Record:
    trace = load_trace(run_id)
    steps = review_steps(trace, load_sequence(run_id), [contact_id], touch, channel == "email")
    if any((row["contact"], row["channel"], row["touch"]) == (contact_id, channel, touch)
           and row["status"] in DELIVERED_STATES for row in steps):
        raise ValueError("Cannot edit a delivered sequence step; choose an unsent step")
    row, changed = edit_saved_draft(trace, contact_id, channel, touch, text, subject, facts_used, formatting)
    if changed and channel == "whatsapp" and any(step["id"] == row["id"] and step["status"] == "copy_ready" for step in steps):
        blocked_steps = [step for step in steps if step["status"] == "blocked"]
        write_sequence(trace_path(run_id).with_name("sequence.yml"), trace, load_run_config()["send_mode"],
                       blocked_steps=blocked_steps, changed_copy_ids={row["id"]})
    save_trace(trace)
    return row


@model_fallback_scope()
def regenerate(
    run_id: str, *, contact_id: str | None = None, focus_signal: str | None = None, use_notes: bool = False,
    include_linkedin: bool = False, only_if_missing: bool = False, retry_note: str | None = None,
) -> list[Record]:
    trace = load_trace(run_id)
    if retry_note and not contact_id:
        raise ValueError("Select the contact whose LinkedIn note needs revision.")
    if (only_if_missing or retry_note) and contact_id:
        drafts = [row for row in trace["drafts"] if row["contact"] == contact_id
                  and row["channel"] in {"email", "linkedin"}]
        if drafts:
            from .outreach_guide import stale_openers
            steps = load_sequence(run_id)
            if stale_ids := stale_openers(trace, steps, retry_note=retry_note).get(contact_id):
                config = load_run_config()
                research_drafts(trace, config, contact_id=contact_id, previous_steps=steps, refresh_ids=stale_ids)
                if retry_note and any(r.get("edit_diff") or r.get("formatting") for r in drafts if r["id"] == retry_note):
                    replacement = next(r for r in trace["drafts"] if r["id"] == retry_note)
                    if not replacement.get("writing_pass"):
                        raise ValueError(replacement.get("writing_notice") or "LinkedIn review did not approve a replacement.")
                save_trace(trace)
                write_sequence(trace_path(run_id).with_name("sequence.yml"), trace, config["send_mode"],
                               blocked_steps=[s for s in steps if s["status"] == "blocked"])
                return [r for r in trace["drafts"] if r["contact"] == contact_id and r["channel"] in {"email", "linkedin"}]
            if retry_note:
                raise ValueError("Only an unsent LinkedIn note in an active sequence can be retried.")
            return drafts
        if retry_note:
            raise ValueError("LinkedIn draft not found.")
    config = load_run_config()
    if trace["mode"] == "live":
        trace["versions"]["model"] = live_model()
    steps = [row for row in load_sequence(run_id)
             if row["kind"] != "forwardable" or row["status"] in DELIVERED_STATES]
    delivered = {row["id"] for row in steps if row["status"] in DELIVERED_STATES}
    trace["drafts"] = [row for row in trace["drafts"] if row["kind"] != "forwardable" or row["id"] in delivered]
    trace["route"]["actions"] = [action for action in trace["route"]["actions"] if action != "forwardable_blurb"]
    blocked_steps = [row for row in steps if row["status"] == "blocked" and contact_id and row["contact"] != contact_id]
    before_copy = {row["id"]: copy_contents(row) for row in trace["drafts"]}
    history = {row["id"]: row for row in trace["drafts"] if row["id"] in delivered}
    notes = [{key: row[key] for key in ("section", "quote", "text")} for row in research_items(trace, "research_note")] if use_notes else ()
    drafts = research_drafts(trace, config, contact_id=contact_id, focus_signal=focus_signal, notes=notes,
                            blocked_steps=blocked_steps, previous_steps=steps, include_linkedin=include_linkedin, vary_demo=not only_if_missing)
    if history:
        restored = [{**LEGACY_DRAFT_DEFAULTS, **row} for row in history.values()]
        trace["drafts"] = [row for row in trace["drafts"] if row["id"] not in history] + restored
        drafts = [row for row in drafts if row["id"] not in history]
        blocked_steps = [row for row in blocked_steps if row["id"] not in history]
    trace["pipeline_status"]["drafts"] = "complete"
    if FALLBACK.get().used:
        trace["model_fallback"] = GEMINI_FALLBACK_MODEL
    save_trace(trace)
    changed = {r["id"] for r in drafts if r["id"] in before_copy and before_copy[r["id"]] != copy_contents(r)}
    write_sequence(trace_path(run_id).with_name("sequence.yml"), trace, config["send_mode"],
                   blocked_steps=blocked_steps, changed_copy_ids=changed)
    return drafts


def refresh_positioning(*, offline: bool = False) -> Record:
    return propose_positioning(offline or load_run_config()["mode"] == "offline")


def approve_positioning(proposal_id: str) -> Record:
    return apply_positioning(proposal_id)


def review_steps(trace, steps, contact_ids, touch, prefer_email):
    """Treat one unconfirmed Gmail composition as open during an explicit review."""
    if not prefer_email or touch is None or not contact_ids or len(contact_ids) != 1:
        return steps
    from .outreach_history import pending_gmail_compose_ids
    pending = set(pending_gmail_compose_ids(trace))
    keys = {(row["contact"], row["touch"]) for row in trace.get("outcomes", []) if row["id"] in pending}
    return [dict(step, status="draft") if step["channel"] == "email" and step["status"] == "sent"
            and step["contact"] == contact_ids[0] and step["touch"] == touch
            and (step["contact"], touch) in keys else step for step in steps]


def run_checks(
    run_id: str, *, contact_ids: Iterable[str] | None = None, touch: int | None = None,
    recipient_emails: dict[str, str] | None = None, prefer_email: bool = False,
) -> list[Record]:
    trace = load_trace(run_id)
    scope = None if contact_ids is None else tuple(contact_ids)
    steps = review_steps(trace, load_sequence(run_id), scope, touch, prefer_email)
    _, trace["checks"] = check_plan(trace, steps, scope,
                                   touch, recipient_emails or {}, account_aliases(trace), prefer_email=prefer_email)
    trace["pipeline_status"]["checks"] = "complete"
    save_trace(trace)
    return trace["checks"]


def account_aliases(trace):
    domain = canonical_domain(trace["input"]["domain"] or "")
    return [alias for account, aliases in (load_run_config().get("domain_aliases") or {}).items()
            if canonical_domain(account) == domain for alias in aliases]


def recipient_for(draft, contacts, recipient_emails, *, require_connector=False, connector_id=None):
    """Resolve the recipient email for one draft. Intro notes go to the connector, not the target."""
    supplied = {key.strip(): value.strip() for key, value in (recipient_emails or {}).items()
                if isinstance(value, str) and value.strip()}
    target_id = draft["contact"]
    if draft.get("kind") == "intro_note":
        if require_connector and connector_id:
            return supplied.get(connector_id)
        recipient_name = name_key(draft.get("recipient") or "")
        connectors = [cid for cid, row in contacts.items()
                      if recipient_name and name_key(row["name"]) == recipient_name]
        if require_connector and (len(connectors) != 1 or connectors[0] == target_id):
            return None
        if connectors:
            target_id = connectors[0]
    contact = contacts.get(target_id, {})
    for key in (target_id, contact.get("name") or "", name_key(contact.get("name") or "")):
        if key and key in supplied:
            return supplied[key]
    return None


def send(
    run_id: str, *, contact_ids: Iterable[str] | None = None, touch: int | None = None,
    send_mode: str = "dry_run", acknowledged_warnings: Iterable[str] = (), approved: bool = False,
    recipient_emails: dict[str, str] | None = None, gmail_service=None, prefer_email: bool = False,
    address_in_gmail: bool = False,
) -> Record:
    gmail_api = send_mode in {"gmail_draft", "gmail_send"}
    gmail_compose = send_mode == "gmail_compose"
    live = gmail_api or gmail_compose
    if send_mode != "dry_run" and not live:
        raise ValueError("Choose dry_run, gmail_draft or gmail_send (CLI), or gmail_compose (web)")
    gmail_action = "Open in Gmail" if gmail_compose else "Live Gmail delivery"
    if live and not approved:
        raise ValueError(f"{gmail_action} requires explicit approval; review the checks and approve first")
    trace = load_trace(run_id)
    path = trace_path(run_id)
    steps = load_sequence(run_id)
    scope = None if contact_ids is None else tuple(contact_ids)
    checked_steps = review_steps(trace, steps, scope, touch, gmail_compose and prefer_email)
    drafts, checks = check_plan(trace, checked_steps, scope, touch,
                                recipient_emails or {}, account_aliases(trace), prefer_email=gmail_compose and prefer_email)
    trace["checks"] = checks
    trace["pipeline_status"]["checks"] = "complete"
    acknowledged = set(acknowledged_warnings)
    result = {"send_mode": send_mode, "checks": checks, "outcomes": [], "exports": {}}
    if gmail_compose:
        blocking_checks = {"disputed_fact", "hard_rules", "length", "whatsapp_warm", "warm_path_checked", "route_current", "sequence"}
        blocked = any(row["id"] in blocking_checks and row["result"] == "fail" for row in checks)
    else:
        blocked = any(row["result"] == "fail" or row["result"] == "warn" and row["id"] not in acknowledged
                      for row in checks)
    if blocked:
        save_trace(trace)
        return result
    contacts = {row["id"]: row for row in trace["contacts"]}
    recipients = {}
    if live:
        missing = []
        for draft in drafts:
            if draft["channel"] != "email":
                continue
            connector_id = warm_intro_recipient_id(trace, draft) if gmail_compose else None
            email = recipient_for(draft, contacts, recipient_emails, require_connector=gmail_compose,
                                  connector_id=connector_id)
            if email and (EMAIL.fullmatch(email) if gmail_compose else "@" in email):
                recipients[draft["id"]] = email
            elif (address_in_gmail is True and gmail_compose and not recipient_emails and len(drafts) == 1
                  and draft["kind"] != "intro_note"):
                recipients[draft["id"]] = ""
            else:
                missing.append(draft["id"])
        if missing:
            save_trace(trace)
            if gmail_compose and prefer_email and len(drafts) == 1:
                raise ValueError(f"{gmail_action} needs a recipient email for this draft")
            raise ValueError(f"{gmail_action} needs a recipient email for every email draft; missing: "
                             + ", ".join(sorted(missing)))
    if any(original is not checked for original, checked in zip(steps, checked_steps)):
        from .gmail import compose_url
        draft, = drafts
        record = next(row for row in reversed(trace["outcomes"]) if row["contact"] == draft["contact"]
                      and row["touch"] == touch and row["channel"] == "email" and row["status"] == "sent")
        address = recipients[draft["id"]]
        url = compose_url(address, draft["subject"], draft["text"])
        record.update(to=address, compose_url=url)
        result.update(compose=[{"id": draft["id"], "to": address, "url": url}], outcomes=[record])
        save_trace(trace)
        return result
    event = f"send-{len(trace['approvals']) + 1:03}"
    result["exports"] = write_dry_run(path.parents[2] / "outbox" / run_id / event, drafts, contacts)
    copies = {row["id"] for row in drafts if row["channel"] != "email"}
    delivery = {"delivered": [], "failed": []}
    if gmail_compose:
        from .gmail import compose_url
        result["compose"] = [
            {"id": draft["id"], "contact": draft["contact"], "touch": draft["touch"], "to": recipients[draft["id"]],
             "url": compose_url(recipients[draft["id"]], draft["subject"], draft["text"])}
            for draft in drafts if draft["channel"] == "email"
        ]
    elif gmail_api:
        if gmail_service is None:
            from .gmail import build_service
            gmail_service = build_service()
        from .gmail import create_draft, send_message
        for draft in drafts:
            if draft["channel"] != "email":
                continue
            try:
                deliver = send_message if send_mode == "gmail_send" else create_draft
                options = {"html": draft_bodies(draft["formatting"])[1]} if draft.get("formatting") else {}
                gmail_id = deliver(gmail_service, recipients[draft["id"]], draft["subject"], draft["text"], **options)
                delivery["delivered"].append({"id": draft["id"], "gmail_id": gmail_id})
                if send_mode == "gmail_draft":
                    copies.add(draft["id"])
            except Exception as exc:
                delivery["failed"].append({"id": draft["id"], "error": str(exc)})
        result["delivery"] = delivery
    prior_outcome_ids = {row["id"] for row in trace["outcomes"]}
    copied = []
    for step in steps:
        if step["id"] in copies:
            step["status"] = "copy_ready"
            record = outcome_entry(step, "copy_ready", send_mode)
            if record["id"] in prior_outcome_ids:
                record = outcome_entry(step, "copy_ready", send_mode, approval_event=event)
            copied.append(record)
    sent_ids = {row["id"] for row in delivery["delivered"]} if gmail_api else {row["id"] for row in drafts if row["channel"] == "email"}
    delivery_by_id = {row["id"]: row["gmail_id"] for row in delivery["delivered"]}
    compose_by_id = {row["id"]: row for row in result.get("compose", ())}
    for draft in drafts:
        if draft["channel"] == "email" and draft["id"] in sent_ids and send_mode != "gmail_draft":
            record = outcome(trace, steps, draft["contact"], draft["touch"], "sent", None, send_mode)
            if compose := compose_by_id.get(draft["id"]):
                record.update(to=compose["to"], compose_url=compose["url"],
                              prepared_at=datetime.now(timezone.utc).isoformat())
            elif draft["id"] in delivery_by_id:
                record.update(to=recipients[draft["id"]], gmail_message_id=delivery_by_id[draft["id"]])
            result["outcomes"].append(record)
    result["outcomes"].extend(copied)
    trace["outcomes"].extend(result["outcomes"])
    trace["exports"].append({"id": event, "send_mode": send_mode, "formats": result["exports"]})
    approval = {"id": event, "drafts": [row["id"] for row in drafts], "send_mode": send_mode,
                "acknowledged_warnings": sorted(acknowledged & {row["id"] for row in checks if row["result"] == "warn"})}
    if gmail_api:
        approval["delivery"] = delivery
    trace["approvals"].append(approval)
    if not delivery["failed"]:
        trace["pipeline_status"]["send"] = "complete"
    save_sequence(path.with_name("sequence.yml"), trace, send_mode, steps)
    append_outcomes(path.with_name("sent-log.yml"), result["outcomes"])
    save_trace(trace)
    return result


def load_sequence(run_id: str, *, contact_id: str | None = None) -> list[Record]:
    rows = read_sequence(trace_path(run_id).with_name("sequence.yml"))
    return [row for row in rows if contact_id is None or row["contact"] == contact_id]


def next_steps(run_id: str) -> dict[str, str]:
    """Recommend each contact's next draft using the same selection as checks/send."""
    trace = load_trace(run_id)
    steps = load_sequence(run_id)
    contacts = [row["id"] for row in trace["contacts"]]
    rows, _, steps_by_id = select_steps(trace, steps, contacts, None)
    result = {}
    for row in rows:
        result.setdefault(row["contact"], row["id"])
    connectors = {name_key(row["name"]): row["id"] for row in trace["contacts"] if row["centre"] == "connector"}
    if connectors:
        for draft in sorted(trace.get("drafts", ()), key=lambda d: (d.get("collapsed", False), d["touch"], d["id"])):
            if (draft.get("kind") == "intro_note" and not draft.get("collapsed")
                    and current_route(trace, draft)
                    and steps_by_id.get(draft["id"], {}).get("status") in OPEN):
                if connector_id := connectors.get(name_key(draft.get("recipient", ""))):
                    result.setdefault(connector_id, draft["id"])
    return result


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
    run_id: str, *, contact_id: str | None = None, tags: Iterable[str] = (), text: str = "", send_to_engineer: bool = False,
) -> list[Record]:
    trace = load_trace(run_id)
    try:
        rows = propose_rules(trace, load_run_config(), contact_id=contact_id, tags=tags, text=text,
                             on_queued=save_trace if send_to_engineer else None)
    except ResearchError:
        save_trace(trace)
        if send_to_engineer:
            return []
        raise
    trace.setdefault("pipeline_status", {})["feedback"] = "complete"
    save_trace(trace)
    return rows


def gtm_engineer_dashboard() -> Record:
    return engineer_dashboard(iter_run_records())


def rule_runs(run_id):
    if run_id is not None:
        yield load_trace(run_id)
    else:
        for path in sorted(trace_path("").parent.glob("*/trace.json")):
            yield load_trace(path.parent.name)


def find_candidate(candidate_id, run_id=None):
    for trace in rule_runs(run_id):
        for row in trace["rule_candidates"]:
            if row["id"] == candidate_id:
                return trace, row
    raise ValueError("Unknown rule candidate")


def list_rules(*, run_id: str | None = None) -> Record:
    _, version, rows = read_rulebook(ROOT)
    candidates, outcomes = [], []
    for trace in rule_runs(run_id):
        candidates.extend({**row, "run_id": trace["run_id"]} for row in trace["rule_candidates"])
        outcomes.extend({**row, "run_id": trace["run_id"]} for row in outcome_metrics(trace))
    return {"version": version, "rules": [{key: value for key, value in row.items() if key != "line"} for row in rows],
            "candidates": candidates, "outcomes": outcomes}


def approve_rule(candidate_id: str, *, run_id: str | None = None) -> Record:
    trace, candidate = find_candidate(candidate_id, run_id)
    if candidate["status"] != "pending":
        raise ValueError("Only a pending rule candidate can be approved")
    result = apply_candidate(candidate, root=ROOT)
    candidate.update(status="approved", rule_id=result["id"])
    save_trace(trace)
    return result


def edit_rule(
    rule_id: str, *, text: str | None = None, enabled: bool | None = None, delete: bool = False,
) -> Record:
    if rule_id.startswith("rc_"):
        trace, row = find_candidate(rule_id)
        if row["status"] != "pending" or enabled is not None or delete and text is not None:
            raise ValueError("Choose a pending candidate and either revise or reject it")
        if delete:
            row["status"] = "rejected"
        elif text is not None:
            row["text"] = clean_rule_text(text)
            if row["kind"] == "hard" and not enforceable(row["text"]):
                row["kind"] = "soft"
        save_trace(trace)
        return {**row, "version": read_rulebook(ROOT)[1]}
    return update_rule(rule_id, text=text, enabled=enabled, delete=delete, root=ROOT)


def list_research_notes(run_id: str) -> list[Record]:
    return research_items(load_trace(run_id), "research_note")


def add_research_comment(
    run_id: str, *, quote: str, section: str, author: str, text: str, fact_id: str | None = None,
) -> Record:
    trace = load_trace(run_id)
    row = comment(trace, quote=quote, section=section, author=author, text=text, fact_id=fact_id)
    save_trace(trace)
    return row


def list_research_feedback(run_id: str) -> list[Record]:
    return research_items(load_trace(run_id), "research_review")


def submit_research_feedback(
    run_id: str, *, kind: str, section: str, quote: str | None = None, fact_id: str | None = None,
    text: str = "", source_url: str | None = None,
) -> Record:
    trace = load_trace(run_id)
    row = queue_research(trace, kind=kind, section=section, quote=quote, fact_id=fact_id, text=text, source_url=source_url)
    save_trace(trace)
    return row


def approve_research_feedback(run_id: str, item_id: str, *, refresh_source: bool = False) -> Record:
    trace = load_trace(run_id)
    row = approve_research(trace, item_id, refresh_source=refresh_source, root=ROOT)
    save_trace(trace)
    return row


def get_settings(section: str | None = None) -> Record:
    files = ("routing", "signals", "partners", "connectors", "rep_prefs")
    if section is None:
        return {name: get_settings(name) for name in ("run", *files, "drafts", "versions", "active_rules")}
    if section == "run":
        config = load_run_config()
        return {key: config.get(key) for key in ("mode", "send_mode", "max_spend", "model")}
    if section in files:
        return load_yaml(f"config/{section}.yml") or {}
    if section == "drafts":
        return settings_for()
    if section == "active_rules":
        _, version, rules = read_rulebook(ROOT)
        return {"version": version, "rules": rules}
    if section == "versions":
        return {"rules": rules_version(), "positioning": positioning_version()}
    raise ValueError(f"Unknown settings section: {section}")


def update_settings(section: str, changes: Record) -> Record:
    if section == "active_rules":
        return replace_active_rules(changes.get("text"), changes.get("version"), root=ROOT)
    if section == "connectors":
        return write_connectors(changes)
    if section == "drafts":
        return write_draft_settings(changes)
    if section == "rep_prefs" and set(changes) == {"panel_order"}:
        return {"panel_order": save_panel_order(changes["panel_order"])}
    raise ValueError(f"Settings section is read-only or unsupported: {section}")


def set_local_keys(**keys: str) -> None:
    if (base_url := keys.get("OPENAI_BASE_URL")):
        _parse_openai_base_url(base_url)
    if (model := keys.get("OPENAI_MODEL")):
        _validate_openai_model(model)
    _write_local_keys(keys)



def validate_provider_keys(keys: dict[str, str]) -> None:
    """Live-check candidate credentials before they are saved. Never logs or returns key values."""
    if not isinstance(keys, dict):
        raise ValueError("Provider keys must be a mapping of names to values.")
    if key := keys.get("OPENAI_API_KEY"):
        reply = json_request("https://api.openai.com/v1/models", headers={"Authorization": f"Bearer {key}"})
        _check_validation_reply(reply, "OpenAI")
    if key := keys.get("GEMINI_API_KEY"):
        reply = json_request(
            GEMINI_FALLBACK_URL,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            payload={"model": GEMINI_FALLBACK_MODEL, "messages": [{"role": "user", "content": "ping"}], "max_tokens": 1},
        )
        _check_validation_reply(reply, "Gemini")
    if key := keys.get("EXA_API_KEY"):
        reply = json_request(
            "https://api.exa.ai/search",
            headers={"x-api-key": key, "Content-Type": "application/json"},
            payload={"query": "cognition ai", "type": "auto", "numResults": 1},
        )
        _check_validation_reply(reply, "Exa")
    if key := keys.get("SERPAPI_API_KEY"):
        reply = json_request("https://serpapi.com/account.json?" + urlencode({"api_key": key}))
        if reply.get("status") == "ok" and (not isinstance(reply.get("data"), dict) or reply["data"].get("error")):
            raise ValueError("SerpAPI could not validate this API key. Check that you pasted the whole key.")
        _check_validation_reply(reply, "SerpAPI")
    if key := keys.get("OPENROUTER_API_KEY"):
        reply = json_request("https://openrouter.ai/api/v1/key", headers={"Authorization": f"Bearer {key}"})
        _check_validation_reply(reply, "OpenRouter")
    if key := keys.get("TAVILY_API_KEY"):
        reply = json_request("https://api.tavily.com/usage", headers={"Authorization": f"Bearer {key}"})
        _check_validation_reply(reply, "Tavily")


def _check_validation_reply(reply: Record, provider: str) -> None:
    if reply.get("status") == "ok":
        return
    reason = reply.get("reason", "")
    if reason in ("HTTP 400", "HTTP 401", "HTTP 403"):
        raise ValueError(f"{provider} rejected this API key. Check that you pasted the whole key.")
    if reason == "Request failed or timed out":
        raise ValueError(f"Could not reach {provider} to check the key. Check your connection and try again.")
    # Quota or provider-side errors mean the key authenticated; they are not key problems.


def key_status() -> dict[str, KeyStatus]:
    local = _read_local_keys()
    return {name: {"present": source != "missing", "source": source, "local": bool(local.get(name))}
            for name, (_, source) in _resolve_keys(*_NAMES, local=local).items()}


def local_key_settings() -> dict[str, str | None]:
    local = _read_local_keys()
    return {name: local.get(name) or None for name in ("OPENAI_BASE_URL", "OPENAI_MODEL")}


def load_panel_order() -> list[str]:
    return list(load_yaml("config/rep_prefs.yml")["panel_order"])


def save_panel_order(panel_order: Iterable[str]) -> list[str]:
    return write_panel_order(panel_order, root=ROOT)


def reset_panel_order() -> list[str]:
    return save_panel_order(PANEL_ORDER)
