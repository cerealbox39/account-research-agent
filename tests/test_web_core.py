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
        self.keys = {}
        self.env_keys = {}

    def get_settings(self):
        return {"drafts": {"tone": "conversational"}}

    def key_status(self):
        self.calls.append(("key-status",))
        return {name: {"present": name in self.keys or name in self.env_keys,
                       "source": "env" if name in self.env_keys else "local" if name in self.keys else "missing",
                       "local": name in self.keys}
                for name in ("GEMINI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "EXA_API_KEY", "SERPAPI_API_KEY",
                             "TAVILY_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY")}

    def local_key_settings(self):
        return {name: self.keys.get(name) for name in ("OPENAI_BASE_URL", "OPENAI_MODEL")}

    def validate_provider_keys(self, keys):
        self.calls.append(("validate-provider-keys", keys))

    def set_local_keys(self, **keys):
        self.calls.append(("set-local-keys", keys))
        self.keys.update(keys)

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
        return [{"name": "UOB", "domain": "uob.com.sg"}]

    def start_run(self, company, *, domain=None, offline=False, view="ae", generate_drafts=True):
        self.calls.append(("start", company, domain, offline, view, generate_drafts))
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
    backend.search(" UOB ")
    view = backend.start("UOB", domain="uob.com.sg", view="sdr")
    assert view["trace"]["run_id"] == "r_demo"
    assert backend.core.calls == [
        ("search", "UOB", True),
        ("start", "UOB", "uob.com.sg", True, "sdr", False),
    ]


def test_selected_search_identity_is_saved_when_research_cannot_find_it(backend, monkeypatch):
    identity = {
        "legal_name": "United Overseas Bank Limited", "abbreviation": "UOB",
        "display_name": "United Overseas Bank Limited (UOB)", "legal_name_url": "https://uob.com.sg/",
    }
    monkeypatch.setattr(backend.core, "search_accounts", lambda *a, **kw: [
        {"name": "UOB", "domain": "uob.com.sg", "url": "https://uob.com.sg/", **identity},
    ])
    backend.search("UOB")
    assert "company_identity" not in backend.start("UOB", domain="uobgroup.com")["trace"]
    assert backend.start("UOB", domain="uob.com.sg")["trace"]["company_identity"] == identity
    assert backend.get("r_demo")["trace"]["company_identity"] == identity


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
    def fail(company, *, domain=None, offline=False, view="ae", generate_drafts=True):
        raise ResearchError("Missing offline snapshot")

    backend.core.start_run = fail
    with pytest.raises(CoreRequestError) as failure:
        backend.start("UOB")
    assert failure.value.run_id == "r_failed"
    assert failure.value.step == "company"


def test_settings_returns_only_key_presence_and_source(backend):
    backend.core.keys["GEMINI_API_KEY"] = "fake-secret-not-for-response"
    result = backend.settings()
    assert result["key_status"]["GEMINI_API_KEY"] == {"present": True, "source": "local", "local": True}
    assert result["offline"] is True
    assert "fake-secret" not in str(result)


def test_switching_between_live_and_uob_demo_controls_search_and_runs(backend):
    enable = {"operation": "enable-live-research"}
    backend.save_settings({"operation": "local-keys", "keys": {"TAVILY_API_KEY": "dummy-tavily"}})
    with pytest.raises(ValueError, match="a Tavily key and an OpenAI or OpenRouter key"):
        backend.save_settings(enable)
    assert backend.settings()["offline"] is True

    backend.save_settings({"operation": "local-keys", "keys": {"OPENAI_API_KEY": "dummy-openai"}})
    assert backend.settings()["offline"] is True
    assert backend.save_settings(enable) == {"offline": False}
    backend.search("Other account")
    backend.start("Other account", domain="example.com")
    assert ("search", "Other account", False) in backend.core.calls
    assert ("start", "Other account", "example.com", False, "ae", False) in backend.core.calls

    assert backend.save_settings({"operation": "enable-demo-research"}) == {"offline": True}
    with pytest.raises(ValueError, match="Demo mode only includes UOB"):
        backend.search("Other account")
    with pytest.raises(ValueError, match="Demo mode only includes UOB"):
        backend.start("UOB", domain="example.com")
    backend.start("UOB")
    assert ("start", "UOB", None, True, "ae", False) in backend.core.calls


def test_unreadable_provider_settings_do_not_block_offline_startup(backend, monkeypatch):
    def unreadable():
        raise ValueError("Invalid local provider file: dummy-private-content")

    monkeypatch.setattr(backend.core, "key_status", unreadable)
    result = backend.settings()
    assert result["drafts"] == {"tone": "conversational"}
    assert result["offline"] is True
    assert "provider_error" in result
    assert "key_status" not in result
    assert "dummy-private-content" not in str(result)


def test_first_gemini_save_includes_connection_defaults_in_one_core_call(backend):
    result = backend.save_settings({"operation": "local-keys", "keys": {"GEMINI_API_KEY": "fake-gemini"}})
    assert backend.core.calls == [
        ("key-status",),
        ("validate-provider-keys", {"GEMINI_API_KEY": "fake-gemini",
                                    "OPENAI_BASE_URL": "https://generativelanguage.googleapis.com/v1beta/openai/",
                                    "OPENAI_MODEL": "gemini-3.1-flash-lite"}),
        ("set-local-keys", {"GEMINI_API_KEY": "fake-gemini",
                            "OPENAI_BASE_URL": "https://generativelanguage.googleapis.com/v1beta/openai/",
                            "OPENAI_MODEL": "gemini-3.1-flash-lite"}),
        ("key-status",),
    ]
    assert "fake-gemini" not in str(result)


def test_blank_provider_fields_keep_saved_values_and_optional_edits_are_explicit(backend):
    backend.core.keys.update(GEMINI_API_KEY="old-key", OPENAI_MODEL="custom-model", OPENAI_BASE_URL="https://custom.example/v1")
    backend.save_settings({"operation": "local-keys", "keys": {
        "GEMINI_API_KEY": "new-key", "OPENAI_MODEL": "  ", "EXA_API_KEY": "exa-key",
    }})
    assert backend.core.calls[1] == ("validate-provider-keys", {"GEMINI_API_KEY": "new-key", "EXA_API_KEY": "exa-key"})
    assert backend.core.calls[2] == ("set-local-keys", {"GEMINI_API_KEY": "new-key", "EXA_API_KEY": "exa-key"})
    assert backend.core.keys["OPENAI_MODEL"] == "custom-model"
    assert backend.core.keys["OPENAI_BASE_URL"] == "https://custom.example/v1"
    backend.save_settings({"operation": "local-keys", "keys": {"OPENAI_MODEL": "replacement-model"}})
    assert backend.core.keys["OPENAI_MODEL"] == "replacement-model"


@pytest.mark.parametrize("keys", [{"UNSUPPORTED": "secret-not-for-errors"}, {"GEMINI_API_KEY": 123}, []])
def test_bad_provider_payloads_never_echo_secrets_or_reach_core(backend, keys):
    with pytest.raises(ValueError, match="supported provider settings") as error:
        backend.save_settings({"operation": "local-keys", "keys": keys})
    assert "secret-not-for-errors" not in str(error)
    assert backend.core.calls == []


@pytest.mark.parametrize("local_present", [False, True])
def test_gemini_defaults_use_local_presence_even_when_environment_shadows_it(backend, local_present):
    backend.core.env_keys = {"OPENAI_BASE_URL": "https://environment.example/v1", "OPENAI_MODEL": "env-model"}
    if local_present:
        backend.core.keys.update(OPENAI_BASE_URL="https://local.example/v1", OPENAI_MODEL="local-model")
    backend.save_settings({"operation": "local-keys", "keys": {"GEMINI_API_KEY": "dummy-gemini"}})
    write = backend.core.calls[2]
    assert write[0] == "set-local-keys"
    assert write[1] == ({"GEMINI_API_KEY": "dummy-gemini"} if local_present else {
        "GEMINI_API_KEY": "dummy-gemini", "OPENAI_BASE_URL": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "OPENAI_MODEL": "gemini-3.1-flash-lite",
    })
    assert backend.core.keys["OPENAI_MODEL"] == ("local-model" if local_present else "gemini-3.1-flash-lite")
    assert backend.core.env_keys["OPENAI_MODEL"] == "env-model"


def test_environment_credentials_are_not_replaced_and_safe_local_settings_are_exposed(backend):
    backend.core.env_keys.update(GEMINI_API_KEY="dummy-env-gemini", EXA_API_KEY="dummy-env-exa")
    backend.core.keys.update(OPENAI_BASE_URL="https://local.example/v1", OPENAI_MODEL="local-model", SEC_USER_AGENT="Private Contact")
    backend.save_settings({"operation": "local-keys", "keys": {"GEMINI_API_KEY": "ignored-key", "EXA_API_KEY": "ignored-exa"}})
    assert not any(call[0] == "set-local-keys" for call in backend.core.calls)
    result = backend.settings()
    assert result["local_key_settings"] == {"OPENAI_BASE_URL": "https://local.example/v1", "OPENAI_MODEL": "local-model"}
    assert "Private Contact" not in str(result)
    assert "dummy-env" not in str(result)


def test_explicit_endpoint_and_model_edits_win_over_gemini_defaults(backend):
    backend.save_settings({"operation": "local-keys", "keys": {
        "GEMINI_API_KEY": "dummy-custom", "OPENAI_BASE_URL": "https://custom.example/v1", "OPENAI_MODEL": "custom-model",
    }})
    assert backend.core.keys == {
        "GEMINI_API_KEY": "dummy-custom", "OPENAI_BASE_URL": "https://custom.example/v1", "OPENAI_MODEL": "custom-model",
    }


@pytest.mark.parametrize(("name", "old_domain", "expected_domain"), [
    ("UOB", "uobglobal.com", "uob.com.sg"),
    ("United Overseas Bank Limited (UOB)", "uobglobal.com", "uob.com.sg"),
    ("UOB Global Capital", "uobglobal.com", "uobglobal.com"),
    ("DBS Bank Ltd", "dbs.com", "dbs.com"),
])
def test_rerun_pins_selected_entity_for_legacy_reports(backend, name, old_domain, expected_domain):
    trace = dict(backend.trace("r_demo"), input={"name": name, "domain": old_domain})
    target = backend.get("r_demo", trace=trace)["rerun_target"]
    assert target["domain"] == expected_domain
    if name in {"UOB Global Capital", "DBS Bank Ltd"}:
        assert target["name"] == name
