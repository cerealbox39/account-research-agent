"""Thin view-model adapter over the same public core used by the CLI.

No research, ranking, routing, approval, or send decisions live here. Missing
pipeline chunks stay visibly unavailable; they never become demo successes.
"""
from inspect import signature
from threading import RLock


from ._keys import _NAMES
from .company import COMPANY_IDENTITY_FIELDS, UOB_OFFLINE_DOMAINS, preferred_company_identity


def _require_demo_account(company, domain=None):
    name = company.strip().casefold()
    selected_domain = domain.strip().casefold().rstrip(".").removeprefix("www.") if domain else None
    if name not in ("uob", *UOB_OFFLINE_DOMAINS) or (domain and selected_domain not in UOB_OFFLINE_DOMAINS):
        raise ValueError("Demo mode only includes UOB. Switch to Live to research another company.")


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
        "prepare-whatsapp": "prepare_whatsapp_draft",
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
        candidates = self._call(self.core.search_accounts, query.strip(), offline=offline)
        with self._lock:
            if offline != self.offline:
                return candidates
            for row in candidates:
                key = (row["name"], row["domain"])
                self._searched_company_names.pop(key, None)
                if row.get("legal_name"):
                    self._searched_company_names[key] = {field: row[field] for field in COMPANY_IDENTITY_FIELDS if field in row}
            while len(self._searched_company_names) > 50:
                del self._searched_company_names[next(iter(self._searched_company_names))]
        return candidates

    def start(self, company, *, domain=None, view="ae"):
        with self._lock:
            offline = self.offline
            identity = self._searched_company_names.get((company, domain))
        if offline:
            _require_demo_account(company, domain)
        run_id, trace = self._call(
            self.core.start_run, company, domain=domain, view=view, offline=offline, generate_drafts=False,
        )
        if identity:
            researched = trace.get("company_identity")
            preferred = preferred_company_identity(researched, identity)
            if preferred != researched:
                trace["company_identity"] = preferred
                with self._lock:
                    self.core.save_trace(trace)
        return self.get(run_id)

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

    def gtm_engineer(self):
        with self._lock:
            return self._call(self.core.gtm_engineer_dashboard)

    def outreach_history(self, run_id):
        from .outreach_history import load_history

        with self._lock:
            return load_history(run_id)

    def update_outreach_history(self, run_id, outcome_id, **data):
        from .outreach_history import update_history

        with self._lock:
            update_history(run_id, outcome_id, **data)

    def get(self, run_id):
        with self._lock:
            trace = self.trace(run_id)
            unavailable = []

            def optional(name, default, **kwargs):
                try:
                    return self._call(getattr(self.core, name), **kwargs)
                except NotImplementedError:
                    unavailable.append(name)
                    return default

            return {
                "trace": trace,
                "company": self.core.company_summary(trace),
                **(self.core.report_sections_view(trace) if hasattr(self.core, "report_sections_view") else {}),
                "contacts": self.core.contact_summary(trace),
                "evidence": self.core.evidence_summary(trace) if hasattr(self.core, "evidence_summary") else {},
                "panel_order": self.core.load_panel_order(),
                "sequence": optional("load_sequence", [], run_id=run_id),
                "next_steps": self.core.next_steps(run_id),
                "whatsapp_eligibility": {
                    row["id"]: self._call(self.core.whatsapp_eligibility, run_id, row["id"])
                    for row in trace["contacts"] if row.get("centre") != "connector"
                } if hasattr(self.core, "whatsapp_eligibility") else {},
                "notes": optional("list_research_notes", [], run_id=run_id),
                "research_feedback": optional("list_research_feedback", [], run_id=run_id),
                "rules": optional("list_rules", {"rules": [], "candidates": []}, run_id=run_id),
                "unavailable": unavailable,
            }

    def action(self, run_id, operation, data):
        with self._lock:
            if operation not in self.operations:
                raise ValueError("Unknown action")
            if "run_id" in data:
                raise ValueError("The run is set by the request URL")
            if operation == "bug-feedback":
                return self._call(self._bug_feedback, run_id, **data)
            if operation in self.CONTACT_ACTIONS:
                trace = self.trace(run_id)
                result = self._call(getattr(self.core, self.CONTACT_ACTIONS[operation]), trace, **data)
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
