"""Adapter contract tests: core owns persistence and all send decisions."""
from copy import deepcopy

import pytest

from agent.web_core import CoreBackend, CoreRequestError


class ResearchError(RuntimeError):
    run_id = "r_failed"
    step = "company"


class Core:
    ResearchError = ResearchError

    def __init__(self):
        self.saved = {"run_id": "r_demo", "contacts": [{"id": "linh", "include_in_plan": True}]}
        self.calls = []

    def load_trace(self, run_id):
        if run_id != "r_demo":
            raise FileNotFoundError(run_id)
        return deepcopy(self.saved)

    def save_trace(self, trace):
        self.saved = deepcopy(trace)

    def company_summary(self, trace):
        return {"sections": {}, "deal_band": "unknown"}

    def contact_summary(self, trace):
        return {"buying_centres": {"Engineering": trace["contacts"]}}

    def load_panel_order(self):
        return ["section_nav", "my_notes", "source_health"]

    def search_accounts(self, query, *, offline=False):
        self.calls.append(("search", query, offline))
        return [{"name": "Meridian Bank", "domain": "meridianbank.example"}]

    def start_run(self, company, *, domain=None, offline=False, view="ae"):
        self.calls.append(("start", company, domain, offline, view))
        return "r_demo", self.load_trace("r_demo")

    def set_included(self, trace, contact_id, included):
        assert contact_id == "linh"
        trace["contacts"][0]["include_in_plan"] = included
        return trace["contacts"][0]

    def send(self, run_id, *, send_mode="dry_run", approved=False, acknowledged_warnings=()):
        self.calls.append(("send", run_id, send_mode, approved, acknowledged_warnings))
        raise ValueError("Core check failed; no send")

    def load_sequence(self, run_id, *, contact_id=None):
        raise NotImplementedError("Sequence is not implemented")

    def next_steps(self, run_id):
        return {}

    def whatsapp_eligibility(self, run_id, contact_id):
        return {"eligible": False, "reason": "No warm introduction."}

    def prepare_whatsapp_draft(self, run_id, contact_id):
        self.calls.append(("prepare-whatsapp", run_id, contact_id))
        return {"id": "intro", "contact": contact_id, "touch": 1, "channel": "whatsapp"}

    def list_research_notes(self, run_id):
        raise NotImplementedError("Notes are not implemented")

    def list_research_feedback(self, run_id):
        return []

    def list_rules(self, *, run_id=None):
        return {"version": "0.1", "rules": [], "candidates": []}

    def add_research_comment(self, run_id, *, quote, section, author, text, fact_id=None):
        raise NotImplementedError("Notes are not implemented")

    def submit_research_feedback(self, run_id, *, kind, section, text=""):
        self.calls.append(("research-feedback", run_id, kind, section, text))
        return {"id": "feedback-1", "kind": kind, "section": section, "text": text, "status": "queued"}

    def export_run(self, run_id, *, format="md"):
        self.calls.append(("export", run_id, format))
        return "# Export from core\n"


@pytest.fixture
def backend():
    return CoreBackend(core=Core(), offline=True)


def test_search_and_start_use_shared_core_and_server_mode(backend):
    assert backend.search("   ") == []
    backend.search(" Meridian ")
    view = backend.start("Meridian Bank", domain="meridianbank.example", view="sdr")
    assert view["trace"]["run_id"] == "r_demo"
    assert backend.core.calls == [
        ("search", "Meridian", True),
        ("start", "Meridian Bank", "meridianbank.example", True, "sdr"),
    ]


def test_contact_action_persists_through_core_not_only_in_browser(backend):
    backend.action("r_demo", "select-contact", {"contact_id": "linh", "included": False})
    assert backend.get("r_demo")["trace"]["contacts"][0]["include_in_plan"] is False


def test_missing_chunks_are_explicit_not_fictional_successes(backend):
    view = backend.get("r_demo")
    assert view["sequence"] == []
    assert view["unavailable"] == ["load_sequence", "list_research_notes"]
    with pytest.raises(NotImplementedError, match="Notes"):
        backend.action("r_demo", "comment", {"quote": "", "section": "notes", "author": "Rep", "text": "My note"})


def test_unknown_browser_fields_never_reach_send(backend):
    with pytest.raises(ValueError, match="checks"):
        backend.action("r_demo", "send", {"checks": [{"result": "pass"}], "approved": True})
    assert backend.core.calls == []


def test_whatsapp_eligibility_and_preparation_are_owned_by_core(backend):
    assert backend.get("r_demo")["whatsapp_eligibility"] == {
        "linh": {"eligible": False, "reason": "No warm introduction."},
    }
    draft = backend.action("r_demo", "prepare-whatsapp", {"contact_id": "linh"})
    assert draft["channel"] == "whatsapp"
    assert backend.core.calls == [("prepare-whatsapp", "r_demo", "linh")]


def test_missing_whatsapp_core_support_has_no_enabled_contacts(backend, monkeypatch):
    monkeypatch.delattr(Core, "whatsapp_eligibility")
    assert backend.get("r_demo")["whatsapp_eligibility"] == {}


def test_send_keeps_core_default_and_does_not_swallow_block(backend):
    with pytest.raises(ValueError, match="Core check failed"):
        backend.action("r_demo", "send", {})
    assert backend.core.calls == [("send", "r_demo", "dry_run", False, ())]


def test_export_uses_shared_formatter(backend):
    assert backend.export("r_demo", "md").startswith("# Export from core")
    assert backend.core.calls == [("export", "r_demo", "md")]


def test_bug_report_is_queued_in_core_without_proposing_draft_rules(backend):
    result = backend.action("r_demo", "bug-feedback", {"text": "The button did not respond"})
    assert result["status"] == "queued"
    assert backend.core.calls == [
        ("research-feedback", "r_demo", "suggestion", "Application bug", "The button did not respond"),
    ]


def test_action_cannot_replace_the_run_from_the_url(backend):
    with pytest.raises(ValueError, match="request URL"):
        backend.action("r_demo", "approve-rule", {"candidate_id": "rule-1", "run_id": "other-run"})


def test_saved_failure_retains_recoverable_run_id(backend):
    def fail(company, *, domain=None, offline=False, view="ae"):
        raise ResearchError("Missing offline snapshot")

    backend.core.start_run = fail
    with pytest.raises(CoreRequestError) as failure:
        backend.start("Missing account")
    assert failure.value.run_id == "r_failed"
    assert failure.value.step == "company"
