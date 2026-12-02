"""Thin view-model adapter over the same public core used by the CLI.

No research, ranking, routing, approval, or send decisions live here. Missing
pipeline chunks stay visibly unavailable; they never become demo successes.
"""
from concurrent.futures import ThreadPoolExecutor
from inspect import signature
import logging
from threading import RLock
from uuid import uuid4


from .outreach_feedback import disputed_research
from .outreach_guide import stale_openers, templates as outreach_templates
from .account_names import dbs_demo_candidate, rerun_target
from .evidence import evidence_facts
from .outreach_writer import needs_linkedin_review
from ._keys import _NAMES
from .company import COMPANY_IDENTITY_FIELDS, UOB_OFFLINE_DOMAINS, preferred_company_identity
from .research_execution import EXECUTION, REPORT_PARTS, ResearchExecution

log = logging.getLogger(__name__)


def _require_demo_account(company, domain=None):
    name = company.strip().casefold()
    selected_domain = domain.strip().casefold().rstrip(".").removeprefix("www.") if domain else None
    if dbs_demo_candidate(name, selected_domain):
        return
    if name not in ("uob", *UOB_OFFLINE_DOMAINS) or (domain and selected_domain not in UOB_OFFLINE_DOMAINS):
        raise ValueError("Demo mode only includes UOB and DBS. Switch to Live to research another company.")


class CoreRequestError(RuntimeError):
    def __init__(self, error):
        super().__init__(str(error))
        self.run_id = getattr(error, "run_id", None)
        self.step = getattr(error, "step", None)


class CoreBackend:
    # Only these shared functions can be reached through the action endpoint.
    RUN_ACTIONS = {
        "reroute": "reroute",
        "edit-draft": "edit_draft",
        "regenerate": "regenerate",
        "append-email": "append_outreach_email",
        "checks": "run_checks",
        "send": "send",
        "sequence": "load_sequence",
        "outcome": "record_outcome",
        "feedback": "submit_feedback",
        "notes": "list_research_notes",
        "comment": "add_research_comment",
        "research-feedback": "submit_research_feedback",
        "approve-research-feedback": "approve_research_feedback",
    }
    CONTACT_ACTIONS = {
        "add-contact": "add_contact",
        "select-contact": "set_included",
        "verify-contact": "verify_contact",
        "deprioritise-contact": "deprioritise_contact",
        "restore-contact": "restore_contact",
        "rank-contact": "rank_contact",
    }
    operations = frozenset(RUN_ACTIONS) | frozenset(CONTACT_ACTIONS) | {
        "rules", "approve-rule", "edit-rule", "bug-feedback",
    }

    def __init__(self, *, offline=False, core=None):
        if core is None:
            from . import core
        self.core = core
        self.offline = offline
        self._lock = RLock()
        self._searched_company_names = {}
        self._jobs = {}
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="research")

    def _call(self, function, *args, **kwargs):
        # Validate only the public call boundary, not errors inside core code.
        try:
            signature(function).bind(*args, **kwargs)
        except TypeError as error:
            raise ValueError(str(error)) from error
        try:
            return function(*args, **kwargs)
        except getattr(self.core, "ResearchError", ()) as error:
            raise CoreRequestError(error) from error

    def search(self, query):
        if not query.strip():
            return []
        offline = self.offline
        if offline:
            _require_demo_account(query)
        measurements = None
        if offline:
            candidates = self._call(self.core.search_accounts, query.strip(), offline=offline)
        else:
            lookup = ResearchExecution(None)
            token = EXECUTION.set(lookup)
            try:
                with lookup.stage("account_lookup"):
                    candidates = self._call(self.core.search_accounts, query.strip(), offline=offline)
            finally:
                EXECUTION.reset(token)
            measurements = lookup.measurements()
        with self._lock:
            if offline != self.offline:
                return candidates
            for row in candidates:
                key = (row["name"], row["domain"])
                self._searched_company_names.pop(key, None)
                identity = {field: row[field] for field in COMPANY_IDENTITY_FIELDS if field in row} if row.get("legal_name") else {}
                self._searched_company_names[key] = (identity, measurements)
            while len(self._searched_company_names) > 50:
                del self._searched_company_names[next(iter(self._searched_company_names))]
        return candidates

    def start(self, company, *, domain=None, view="ae", on_ready=None, return_view=True):
        with self._lock:
            offline = self.offline
            identity, lookup = self._searched_company_names.get((company, domain), ({}, None))
        if offline:
            _require_demo_account(company, domain)
        run_id, trace = self._call(
            self.core.start_run, company, domain=domain, view=view, offline=offline, generate_drafts=False,
            **({"on_ready": on_ready, "lookup_metrics": lookup} if on_ready else {}),
        )
        if identity:
            researched = trace.get("company_identity")
            preferred = preferred_company_identity(researched, identity)
            if preferred != researched:
                trace["company_identity"] = preferred
                with self._lock:
                    self.core.save_trace(trace)
        return self.get(run_id) if return_view else None

    def _queue(self, operation, *, run_id=None):
        with self._lock:
            if run_id:
                self._ensure_writable(run_id)
            if sum(job["state"] == "running" for job in self._jobs.values()) >= 2:
                raise ValueError("Two research runs are already active. Wait for one to finish.")
            if len(self._jobs) >= 30:
                oldest = next(key for key, job in self._jobs.items() if job["state"] != "running")
                del self._jobs[oldest]
            job_id = uuid4().hex
            job = self._jobs[job_id] = {"state": "running", "run_id": run_id, "job_id": job_id}

        def ready(assigned_id):
            with self._lock:
                job["run_id"] = assigned_id

        def run_job():
            error = None
            try:
                operation(ready)
            except (ValueError, CoreRequestError, FileNotFoundError) as exc:
                error = str(exc)
            except Exception:
                log.exception("Research job failed")
                error = "Research stopped unexpectedly. Open Run history for any results already saved."
            finally:
                with self._lock:
                    job.update(state="failed" if error else "complete", error=error)

        self._pool.submit(run_job)
        return {"job_id": job_id}

    def start_job(self, company, *, domain=None, view="ae"):
        return self._queue(lambda ready: self.start(company, domain=domain, view=view, on_ready=ready, return_view=False))

    def retry_section(self, run_id, section):
        trace = self.trace(run_id)
        if self.offline or trace["mode"] != "live" or section not in REPORT_PARTS:
            raise ValueError("Choose a supported report section in Live mode.")
        return self._queue(lambda _: self._call(self.core.retry_report_section, run_id, section), run_id=run_id)

    def job(self, job_id, *, after, final_only=False):
        with self._lock:
            job = self._jobs.get(job_id) or next((job for job in reversed(self._jobs.values())
                                                 if job["run_id"] == job_id), None)
            if job is None:
                raise FileNotFoundError(job_id)
            result = dict(job)
            if final_only and result["state"] == "running":
                return result
            if run_id := result["run_id"]:
                trace = self.trace(run_id)
                metrics = trace.get("research_execution") or {}
                result["revision"] = metrics.get("revision", 0)
                result["phase"] = metrics.get("phase")
                result["first_result"] = metrics.get("first_result_ms") is not None
                if result["revision"] != after or result["state"] != "running":
                    result["view"] = self.get(run_id, trace=trace)
            return result

    def _ensure_writable(self, run_id):
        if any(job["run_id"] == run_id and job["state"] == "running" for job in self._jobs.values()):
            raise ValueError("Wait for the active report update before editing this run.")

    def trace(self, run_id):
        with self._lock:
            return self.core.load_trace(run_id)

    def rerun_with_source(self, run_id, *, url, pdf=None):
        if self.offline:
            raise ValueError("Switch to Live before adding a source.")
        new_run_id, _ = self._call(self.core.rerun_with_source, run_id, url=url, pdf=pdf, generate_drafts=False)
        return self.get(new_run_id)

    def runs(self, *, limit=None):
        with self._lock:
            return self._call(self.core.list_runs, limit=limit)

    def clear_history(self, run_ids):
        from .run import clear_history

        with self._lock:
            clear_history(run_ids)

    def tracked_accounts(self):
        from .tracked_accounts import tracked_accounts

        with self._lock:
            return tracked_accounts()

    def track_account(self, run_id, tracked):
        from .tracked_accounts import set_tracked

        with self._lock:
            return set_tracked(run_id, tracked)

    def gtm_engineer(self):
        with self._lock:
            return self._call(self.core.gtm_engineer_dashboard)

    def outreach_history(self, run_id):
        from .outreach_history import load_history

        with self._lock:
            return load_history(run_id)

    def sync_gmail_replies(self, run_id):
        from .outreach_history import sync_gmail

        with self._lock:
            if self.trace(run_id).get("demo_fixture"):
                return self.outreach_history(run_id)
            return sync_gmail(run_id)

    def update_outreach_history(self, run_id, outcome_id, **data):
        from .outreach_history import update_history

        with self._lock:
            update_history(run_id, outcome_id, **data)

    def get(self, run_id, *, trace=None):
        from .outreach_history import pending_gmail_compose_ids

        with self._lock:
            trace = trace if trace is not None else self.trace(run_id)
            unavailable = []

            def optional(name, default, **kwargs):
                try:
                    return self._call(getattr(self.core, name), **kwargs)
                except NotImplementedError:
                    unavailable.append(name)
                    return default

            steps = optional("load_sequence", [], run_id=run_id)
            delivered = {s["id"] for s in steps if s.get("status") in {"sent", "opened", "replied", "bounced"}}
            notes = [r for r in trace.get("drafts", []) if r.get("channel") == "linkedin" and r["id"] not in delivered]
            facts = evidence_facts(trace) if notes and trace.get("mode") == "live" else {}
            disputed_ids, disputed_quotes = disputed_research(trace)
            return {
                "outreach_exclusions": {"fact_ids": sorted(disputed_ids), "quotes": sorted(disputed_quotes)},
                "pending_linkedin_review": [r["id"] for r in notes if needs_linkedin_review(trace, r, facts)],
                "pending_gmail_compose_ids": pending_gmail_compose_ids(trace),
                "trace": trace,
                "rerun_target": rerun_target(trace.get("input", {})),
                "company": self.core.company_summary(trace),
                **(self.core.report_sections_view(trace) if hasattr(self.core, "report_sections_view") else {}),
                "contacts": self.core.contact_summary(trace),
                "evidence": self.core.evidence_summary(trace) if hasattr(self.core, "evidence_summary") else {},
                "panel_order": self.core.load_panel_order(),
                "sequence": steps,
                "stale_openers": stale_openers(trace, steps),
                "next_steps": self.core.next_steps(run_id),
                "introduction_templates": outreach_templates()["Warm introductions"],
                "notes": optional("list_research_notes", [], run_id=run_id),
                "research_feedback": optional("list_research_feedback", [], run_id=run_id),
                "rules": optional("list_rules", {"rules": [], "candidates": []}, run_id=run_id),
                "unavailable": unavailable,
            }

    def action(self, run_id, operation, data):
        with self._lock:
            if operation not in self.operations:
                raise ValueError("Unknown action")
            if operation not in {"notes", "rules", "sequence"}:
                self._ensure_writable(run_id)
            if "run_id" in data:
                raise ValueError("The run is set by the request URL")
            if operation == "bug-feedback":
                return self._call(self._bug_feedback, run_id, **data)
            if operation in self.CONTACT_ACTIONS:
                trace = self.trace(run_id)
                action_trace = trace
                partner_id = data.get("contact_id")
                partner_action = (operation in {"deprioritise-contact", "restore-contact"}
                                  and str(partner_id).startswith("crm_partner_"))
                if partner_action:
                    from .crm import proprietary_context
                    _, crm = proprietary_context(trace)
                    action_trace = {"contacts": crm.get("partner_contacts", [])}
                result = self._call(getattr(self.core, self.CONTACT_ACTIONS[operation]), action_trace, **data)
                if partner_action:
                    priorities = trace.setdefault("crm_partner_priorities", {})
                    if result.get("deprioritised_reason"):
                        priorities[partner_id] = result["deprioritised_reason"]
                    else:
                        priorities.pop(partner_id, None)
                self.core.save_trace(trace)
                return result
            if operation in self.RUN_ACTIONS:
                if operation == "feedback":
                    data = {**data, "send_to_engineer": True}
                if operation == "regenerate":
                    if not isinstance(data.get("contact_id"), str) or not data["contact_id"].strip():
                        raise ValueError("Choose one contact to draft outreach.")
                    data = {**data, "include_linkedin": True}
                return self._call(getattr(self.core, self.RUN_ACTIONS[operation]), run_id, **data)
            # Rule edits are global, but a run-specific request must still name
            # a real run. Never accept a browser-supplied replacement run ID.
            self.trace(run_id)
            if operation == "rules":
                return self._call(self.core.list_rules, run_id=run_id, **data)
            if operation == "approve-rule":
                return self._call(self.core.approve_rule, run_id=run_id, **data)
            return self._call(self.core.edit_rule, **data)

    def _bug_feedback(self, run_id, *, text):
        # App reports go to the same GTM Engineer inbox as research feedback.
        return self._call(
            self.core.submit_research_feedback, run_id,
            kind="suggestion", section="Application bug", text=text,
        )

    def settings(self):
        settings = {**self.core.get_settings(), "offline": self.offline}
        try:
            status = self.core.key_status()
            local = self.core.local_key_settings()
        except ValueError:
            # A bad optional provider file must not prevent keyless replay.
            # Do not invent missing statuses or echo file contents in errors.
            return {**settings, "provider_error": "Saved provider settings could not be read."}
        return {**settings, "key_status": status, "local_key_settings": local}

    def _save_local_keys(self, *, keys):
        names = set(_NAMES)
        if not isinstance(keys, dict) or any(name not in names or not isinstance(value, str)
                                             for name, value in keys.items()):
            raise ValueError("Supply only supported provider settings as text.")
        keys = {name: value.strip() for name, value in keys.items() if value.strip()}
        status = self.core.key_status()
        # Do not store a replacement for a credential owned by the environment.
        for name in ("GEMINI_API_KEY", "OPENAI_API_KEY", "EXA_API_KEY", "SERPAPI_API_KEY", "TAVILY_API_KEY", "OPENROUTER_API_KEY"):
            if status.get(name, {}).get("source") == "env":
                keys.pop(name, None)
        if "GEMINI_API_KEY" in keys:
            defaults = {
                "OPENAI_BASE_URL": "https://generativelanguage.googleapis.com/v1beta/openai/",
                "OPENAI_MODEL": "gemini-3.1-flash-lite",
            }
            # Use local presence, including values shadowed by the environment:
            # Core pairs a local credential only with local connection settings.
            for name, value in defaults.items():
                if not status[name]["local"]:
                    keys.setdefault(name, value)
        if keys:
            self._call(self.core.validate_provider_keys, keys)
            self._call(self.core.set_local_keys, **keys)
        return self.core.key_status()

    def save_settings(self, data):
        with self._lock:
            data = dict(data)
            operation = data.pop("operation", "update")
            if operation == "local-keys":
                return self._call(self._save_local_keys, **data)
            if operation in ("enable-live-research", "enable-demo-research"):
                return self._call(self._set_research_mode, operation == "enable-demo-research", **data)
            if operation == "update":
                return self._call(self.core.update_settings, **data)
            if operation == "panel-order":
                return self._call(self.core.save_panel_order, **data)
            if operation == "reset-panels":
                return self._call(self.core.reset_panel_order, **data)
            if operation == "refresh-positioning":
                if "offline" in data:
                    raise ValueError("Research mode is set by the server")
                return self._call(self.core.refresh_positioning, offline=self.offline, **data)
            if operation == "approve-positioning":
                return self._call(self.core.approve_positioning, **data)
            raise ValueError("Unknown settings action")

    def _set_research_mode(self, offline, /):
        if not offline:
            settings = self.settings()
            if settings.get("provider_error"):
                raise ValueError(settings["provider_error"])
            keys = settings["key_status"]
            if not keys.get("TAVILY_API_KEY", {}).get("present") or not any(
                keys.get(name, {}).get("present") for name in ("OPENAI_API_KEY", "OPENROUTER_API_KEY")
            ):
                raise ValueError("Save a Tavily key and an OpenAI or OpenRouter key before starting live research.")
            if settings.get("run", {}).get("mode") == "offline":
                raise ValueError("Set mode to live in config/run.yml before starting live research.")
        if self.offline != offline:
            self._searched_company_names.clear()
            self.offline = offline
        return {"offline": self.offline}

    def export(self, run_id, format):
        formatter = getattr(self.core, "export_run", None)
        if formatter is None:
            raise NotImplementedError("Shared Markdown/CSV export is not available yet")
        return self._call(formatter, run_id, format=format)
