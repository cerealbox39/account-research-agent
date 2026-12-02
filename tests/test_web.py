"""HTTP boundary checks, independent of research keys and external services."""
import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from agent.web import create_app, serve


class Backend:
    operations = {"send", "select-contacts"}

    def __init__(self):
        self.calls = []

    def search(self, query):
        self.calls.append(("search", query))
        return [{"name": "UOB", "domain": "uob.com.sg"}]

    def get(self, run_id):
        if run_id == "missing":
            raise FileNotFoundError()
        return {"run_id": run_id, "checks": [{"id": "claims", "result": "fail"}]}

    def start(self, company, **kwargs):
        self.calls.append(("start", company, kwargs))
        return self.get("r_demo")

    trace = get

    def action(self, run_id, operation, data):
        self.calls.append((operation, run_id, data))
        if operation == "send":
            raise ValueError("Claim lacks a source; send blocked")
        return self.get(run_id)

    def export(self, run_id, format):
        return "contact,channel\nLinh Tran,email\n" if format == "csv" else "# UOB\n"

    def settings(self):
        return {"send_mode": "dry_run"}


@pytest.fixture
def client():
    return TestClient(create_app(Backend()), base_url="http://localhost")


def test_app_background_is_served_as_jpeg(client):
    response = client.get("/static/cracker-background.jpg")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content.startswith(b"\xff\xd8\xff")


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.20", "other-host.example"])
def test_server_cannot_expose_unauthenticated_workspace(host, monkeypatch):
    calls = []
    monkeypatch.setitem(sys.modules, "uvicorn", SimpleNamespace(run=lambda *a, **kw: calls.append(kw)))
    with pytest.raises(ValueError, match="localhost"):
        serve(host=host, offline=True)
    assert not calls


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_loopback_server_still_starts(host, monkeypatch):
    calls = []
    monkeypatch.setitem(sys.modules, "uvicorn", SimpleNamespace(run=lambda *a, **kw: calls.append(kw)))
    serve(host=host, port=8173, offline=True)
    assert calls[0]["host"] == host and calls[0]["port"] == 8173


def test_blank_input_does_not_start_a_run(client):
    assert client.post("/api/runs", json={"company": "  "}).status_code == 400
    assert not client.app.state.backend.calls


def test_search_does_not_start_research(client):
    response = client.post("/api/companies", json={"q": "UOB"})
    assert response.status_code == 200
    assert client.app.state.backend.calls == [("search", "UOB")]


def test_cross_site_navigation_cannot_spend_search_quota(client):
    assert client.get("/api/companies?q=UOB").status_code == 405
    assert not client.app.state.backend.calls


def test_cross_origin_search_cannot_spend_search_quota(client):
    response = client.post("/api/companies", json={"q": "UOB"},
                           headers={"origin": "https://another-site.example"})
    assert response.status_code == 403
    assert not client.app.state.backend.calls


def test_picking_candidate_preserves_domain_and_view(client):
    response = client.post("/api/runs", json={
        "company": " UOB ", "domain": "uob.com.sg", "view": "sdr",
    })
    assert response.json()["run_id"] == "r_demo"
    assert client.app.state.backend.calls == [
        ("start", "UOB", {"domain": "uob.com.sg", "view": "sdr"}),
    ]


def test_core_send_failure_cannot_be_bypassed_with_client_payload(client):
    response = client.post("/api/runs/r_demo/send", json={"data": {
        "checks": [{"result": "pass"}], "approved": True,
    }})
    assert response.status_code == 400
    assert "blocked" in response.json()["detail"]


def test_unlisted_operations_are_not_dispatched(client):
    response = client.post("/api/runs/r_demo/delete_everything", json={"data": {}})
    assert response.status_code == 404
    assert not client.app.state.backend.calls


def test_cross_origin_write_does_not_reach_core(client):
    response = client.post("/api/runs", json={"company": "UOB"},
                           headers={"origin": "https://another-site.example"})
    assert response.status_code == 403
    assert not client.app.state.backend.calls


def test_same_origin_write_is_accepted(client):
    assert client.post("/api/runs", json={"company": "UOB"},
                       headers={"origin": "http://localhost"}).status_code == 200


def test_foreign_hostname_cannot_rebind_to_local_agent(client):
    response = client.post("/api/runs", json={"company": "UOB"},
                           headers={"host": "another-site.example", "origin": "http://another-site.example"})
    assert response.status_code == 400
    assert not client.app.state.backend.calls


def test_run_ids_cannot_escape_run_directory(client):
    assert client.get("/api/runs/..%5Csecrets").status_code == 400
    assert client.get("/api/runs/.hidden").status_code == 400
    assert client.get("/api/runs/missing").status_code == 404


def test_trace_and_exports_are_downloadable_and_not_cached(client):
    trace = client.get("/api/runs/r_demo/trace")
    assert trace.headers["cache-control"] == "no-store"
    assert 'filename="r_demo-trace.json"' in trace.headers["content-disposition"]
    assert trace.json()["checks"][0]["result"] == "fail"
    export = client.get("/api/runs/r_demo/export?format=csv")
    assert export.headers["content-type"].startswith("text/csv")
    assert "Linh Tran" in export.text
    assert client.get("/api/runs/r_demo/export?format=exe").status_code == 422


@pytest.mark.parametrize("environment_provider_settings", [False, True])
def test_provider_setup_uses_local_tavily_and_openrouter_and_never_returns_credentials(tmp_path, monkeypatch, environment_provider_settings):
    from agent import _keys, core, model, sources
    from agent.web_core import CoreBackend

    for name in ("TAVILY_API_KEY", "OPENROUTER_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "EXA_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    if environment_provider_settings:
        monkeypatch.setenv("OPENAI_BASE_URL", "https://environment.example/v1")
        monkeypatch.setenv("OPENAI_MODEL", "gpt-4o-mini")
    (tmp_path / "config").mkdir()
    monkeypatch.setattr(_keys, "ROOT", tmp_path)
    validation_calls = []

    def validation_request(url, *, headers, payload=None):
        validation_calls.append(url)
        return {"status": "ok", "reason": "JSON response", "data": {}}

    monkeypatch.setattr(core, "json_request", validation_request)
    client = TestClient(create_app(CoreBackend(offline=True)), base_url="http://localhost")
    response = client.post("/api/settings", json={"data": {"operation": "local-keys", "keys": {
        "OPENROUTER_API_KEY": "dummy-router-key", "TAVILY_API_KEY": "dummy-tavily-key",
    }}})
    assert response.status_code == 200
    assert validation_calls == ["https://openrouter.ai/api/v1/key", "https://api.tavily.com/usage"]
    assert response.headers["cache-control"] == "no-store"
    assert "dummy-" not in response.text
    settings = client.get("/api/settings")
    assert settings.status_code == 200
    assert "dummy-" not in settings.text
    assert settings.json()["key_status"]["OPENROUTER_API_KEY"] == {"present": True, "source": "local", "local": True}

    calls = []

    def request(url, *, headers, payload):
        calls.append((url, headers["Authorization"], payload["model"]))
        return {"data": {"choices": [{"message": {"content": "{}"}}],
                         "usage": {"prompt_tokens": 1, "completion_tokens": 1}}}

    monkeypatch.setattr(model, "json_request", request)
    snapshots = sources.Snapshots(False, tmp_path)
    model.model_json(snapshots, sources.Spend(1), model.configured_model(None, offline=False), "prompt", {})
    assert calls == [("https://openrouter.ai/api/v1/chat/completions",
                      "Bearer dummy-router-key", "openrouter/free")]
    blocked = client.post("/api/settings", json={"data": {"operation": "local-keys", "keys": {
        "OPENROUTER_API_KEY": "dummy-never-saved",
    }}}, headers={"origin": "https://foreign.example"})
    assert blocked.status_code == 403
    assert "dummy-never-saved" not in (tmp_path / "config" / "local-keys.yml").read_text()


@pytest.mark.parametrize("provider,keys,url,reason", [
    ("Gemini", {"GEMINI_API_KEY": "dummy-rejected-gemini"},
     "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "HTTP 400"),
    ("Exa", {"EXA_API_KEY": "dummy-rejected-exa"}, "https://api.exa.ai/search", "HTTP 401"),
])
def test_rejected_provider_key_is_not_saved_and_never_echoed(tmp_path, monkeypatch, provider, keys, url, reason):
    from agent import _keys, core
    from agent.web_core import CoreBackend

    for name in ("GEMINI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "EXA_API_KEY", "SEC_USER_AGENT"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / "config").mkdir()
    monkeypatch.setattr(_keys, "ROOT", tmp_path)

    def validation_request(seen_url, *, headers, payload):
        assert seen_url == url
        return {"status": "blocked", "reason": reason}

    monkeypatch.setattr(core, "json_request", validation_request)
    client = TestClient(create_app(CoreBackend(offline=True)), base_url="http://localhost")
    response = client.post("/api/settings", json={"data": {"operation": "local-keys", "keys": keys}})
    assert response.status_code == 400
    assert response.json()["detail"] == f"{provider} rejected this API key. Check that you pasted the whole key."
    assert "dummy-rejected" not in response.text
    assert not (tmp_path / "config" / "local-keys.yml").exists()


def test_unreachable_provider_is_not_saved_and_reports_connection(tmp_path, monkeypatch):
    from agent import _keys, core
    from agent.web_core import CoreBackend

    for name in ("GEMINI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "EXA_API_KEY", "SEC_USER_AGENT"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / "config").mkdir()
    monkeypatch.setattr(_keys, "ROOT", tmp_path)
    monkeypatch.setattr(core, "json_request",
                        lambda url, *, headers, payload: {"status": "blocked", "reason": "Request failed or timed out"})
    client = TestClient(create_app(CoreBackend(offline=True)), base_url="http://localhost")
    response = client.post("/api/settings", json={"data": {"operation": "local-keys", "keys": {
        "GEMINI_API_KEY": "dummy-unreachable-gemini",
    }}})
    assert response.status_code == 400
    assert response.json()["detail"] == "Could not reach Gemini to check the key. Check your connection and try again."
    assert not (tmp_path / "config" / "local-keys.yml").exists()


def test_quota_or_provider_errors_still_pass_key_validation(tmp_path, monkeypatch):
    from agent import _keys, core
    from agent.web_core import CoreBackend

    for name in ("GEMINI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "EXA_API_KEY", "SEC_USER_AGENT"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / "config").mkdir()
    monkeypatch.setattr(_keys, "ROOT", tmp_path)
    monkeypatch.setattr(core, "json_request",
                        lambda url, *, headers, payload: {"status": "blocked", "reason": "HTTP 503"})
    client = TestClient(create_app(CoreBackend(offline=True)), base_url="http://localhost")
    response = client.post("/api/settings", json={"data": {"operation": "local-keys", "keys": {
        "GEMINI_API_KEY": "dummy-quota-gemini",
    }}})
    assert response.status_code == 200
    assert "dummy-quota-gemini" in (tmp_path / "config" / "local-keys.yml").read_text()


def test_corrupt_local_key_file_keeps_offline_bootstrap_and_search_usable(tmp_path, monkeypatch):
    from agent import _keys
    from agent.web_core import CoreBackend

    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "local-keys.yml").write_text("GEMINI_API_KEY: [dummy-private-value")
    monkeypatch.setattr(_keys, "ROOT", tmp_path)
    client = TestClient(create_app(CoreBackend(offline=True)), base_url="http://localhost")
    response = client.get("/api/settings")
    assert response.status_code == 200
    assert response.json()["provider_error"] == "Saved provider settings could not be read."
    assert "key_status" not in response.json()
    assert "dummy-private-value" not in response.text
    search = client.post("/api/companies", json={"q": "UOB"})
    assert search.status_code == 200
    assert search.json()[0]["name"] == "UOB"


@pytest.mark.parametrize("options,error", [
    ({"OPENAI_BASE_URL": "http://user:dummy-url-secret@localhost/v1#fragment"},
     "OPENAI_BASE_URL must be an absolute HTTPS URL without credentials or a fragment"),
    ({"OPENAI_MODEL": "unknown-dummy-model"},
     "OPENAI_MODEL must be one of: gpt-4o-mini, openai/gpt-4o-mini, gemini-3.1-flash-lite"),
])
def test_provider_validation_surfaces_core_error_without_partial_save(tmp_path, monkeypatch, options, error):
    from agent import _keys
    from agent.web_core import CoreBackend

    for name in ("GEMINI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "EXA_API_KEY", "SEC_USER_AGENT"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / "config").mkdir()
    path = tmp_path / "config" / "local-keys.yml"
    original = "GEMINI_API_KEY: dummy-existing-key\n"
    path.write_text(original)
    monkeypatch.setattr(_keys, "ROOT", tmp_path)
    client = TestClient(create_app(CoreBackend(offline=True)), base_url="http://localhost")
    response = client.post("/api/settings", json={"data": {"operation": "local-keys", "keys": {
        "GEMINI_API_KEY": "dummy-rejected-key", **options,
    }}})
    assert response.status_code == 400
    assert response.json()["detail"] == error
    assert "dummy-" not in response.text
    assert path.read_text() == original


def test_install_gmail_desktop_client(tmp_path, monkeypatch):
    import asyncio
    import json
    import httpx
    from agent import gmail
    from agent.web import create_app

    monkeypatch.setattr(gmail, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(gmail, "_read_token", lambda *_: None)
    monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)

    async def check():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()), base_url="http://localhost") as client:
            url = "/api/connections/gmail/client"
            assert (await client.post(url, json={"web": {}})).status_code == 400
            doc = {"installed": {"client_id": "test.apps.googleusercontent.com", "client_secret": "test-secret"}}
            response = await client.post(url, json=doc)
            assert response.json() == {"configured": True, "connected": False}
            path = gmail.credentials_path()
            assert path.stat().st_mode & 0o777 == 0o600
            assert json.loads(path.read_text())["installed"]["client_id"] == doc["installed"]["client_id"]
            assert (await client.post(url, json=doc)).status_code == 400
    asyncio.run(check())
