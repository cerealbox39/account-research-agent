import json
import os
import stat

import pytest
import yaml

from agent import _keys, company, core, model, run, sources

NAMES = ("OPENAI_API_KEY", "GEMINI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "EXA_API_KEY", "SERPAPI_API_KEY",
         "TAVILY_API_KEY", "OPENROUTER_API_KEY")


@pytest.fixture
def local_file(tmp_path, monkeypatch):
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)
    path = tmp_path / "config" / "local-keys.yml"
    path.parent.mkdir()
    monkeypatch.setattr(_keys, "ROOT", tmp_path)
    return path


def test_local_keys_save_partial_updates_and_return_status_only(local_file, monkeypatch):
    assert core.key_status() == {name: {"present": False, "source": "missing", "local": False} for name in NAMES}
    assert not local_file.exists()
    assert core.set_local_keys(GEMINI_API_KEY="fake-local-openai") is None
    assert core.set_local_keys(EXA_API_KEY="fake-local-exa", OPENAI_MODEL="gpt-4o-mini") is None
    assert core.set_local_keys(TAVILY_API_KEY="fake-local-tavily", OPENROUTER_API_KEY="fake-local-openrouter") is None
    assert yaml.safe_load(local_file.read_text()) == {
        "GEMINI_API_KEY": "fake-local-openai", "EXA_API_KEY": "fake-local-exa", "OPENAI_MODEL": "gpt-4o-mini",
        "TAVILY_API_KEY": "fake-local-tavily", "OPENROUTER_API_KEY": "fake-local-openrouter",
    }
    if os.name == "posix":
        assert stat.S_IMODE(local_file.stat().st_mode) == 0o600
    monkeypatch.setenv("GEMINI_API_KEY", "fake-environment-openai")
    monkeypatch.setenv("EXA_API_KEY", "")
    status = core.key_status()
    assert status == {
        "OPENAI_API_KEY": {"present": False, "source": "missing", "local": False},
        "GEMINI_API_KEY": {"present": True, "source": "env", "local": True},
        "OPENAI_BASE_URL": {"present": False, "source": "missing", "local": False},
        "OPENAI_MODEL": {"present": True, "source": "local", "local": True},
        "EXA_API_KEY": {"present": True, "source": "local", "local": True},
        "SERPAPI_API_KEY": {"present": False, "source": "missing", "local": False},
        "TAVILY_API_KEY": {"present": True, "source": "local", "local": True},
        "OPENROUTER_API_KEY": {"present": True, "source": "local", "local": True},
    }
    assert "fake-" not in json.dumps(status)


def test_saved_serpapi_key_powers_live_search_without_echoing_the_key(local_file, monkeypatch):
    monkeypatch.setenv("ACCOUNT_SEARCH_PROVIDER", "serpapi")
    secret = "fake-local-serpapi"
    calls = []

    def request(url):
        calls.append(url)
        return {"status": "ok", "data": {"organic_results": [
            {"link": "https://example.com/", "title": "Example"},
        ]}}

    monkeypatch.setattr(core, "json_request", request)
    monkeypatch.setattr(sources, "json_request", request)
    core.validate_provider_keys({"SERPAPI_API_KEY": secret})
    core.set_local_keys(SERPAPI_API_KEY=secret)
    client = sources.Exa(sources.Snapshots(False, local_file.parent.parent), sources.Spend(1))
    result = client.search("Example")
    assert result["provider"] == "serpapi"
    assert all(secret in url for url in calls)
    assert secret not in json.dumps(result)
    assert secret not in json.dumps(core.key_status())
    assert secret not in json.dumps(core.local_key_settings())


def test_local_key_settings_prefill_only_saved_url_and_model(local_file, monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "https://env.example/v1")
    monkeypatch.setenv("OPENAI_MODEL", "openai/gpt-4o-mini")
    assert core.local_key_settings() == {"OPENAI_BASE_URL": None, "OPENAI_MODEL": None}
    assert core.key_status()["OPENAI_MODEL"] == {"present": True, "source": "env", "local": False}

    core.set_local_keys(OPENAI_BASE_URL="https://local.example/v1", OPENAI_MODEL="gemini-3.1-flash-lite",
                        GEMINI_API_KEY="fake-local-openai", EXA_API_KEY="fake-local-exa")
    status = core.key_status()
    assert status["OPENAI_BASE_URL"] == status["OPENAI_MODEL"] == {"present": True, "source": "env", "local": True}
    assert core.local_key_settings() == {
        "OPENAI_BASE_URL": "https://local.example/v1", "OPENAI_MODEL": "gemini-3.1-flash-lite",
    }

    core.set_local_keys(OPENAI_MODEL="")
    assert core.local_key_settings()["OPENAI_MODEL"] is None
    assert core.key_status()["OPENAI_MODEL"] == {"present": True, "source": "env", "local": False}


def test_live_provider_clients_use_local_settings_with_environment_override(local_file, monkeypatch):
    core.set_local_keys(
        OPENROUTER_API_KEY="fake-local-openai", OPENAI_BASE_URL="https://models.example/v1",
        OPENAI_MODEL="openai/gpt-4o-mini", EXA_API_KEY="fake-local-exa",
    )
    monkeypatch.setenv("EXA_API_KEY", "fake-environment-exa")
    snapshots = sources.Snapshots(False, local_file.parent.parent)
    spend = sources.Spend(1)

    def exa_request(url, *, headers, payload):
        assert url == "https://api.exa.ai/search"
        assert headers["x-api-key"] == "fake-environment-exa"
        return {"data": {"results": []}}

    def model_request(url, *, headers, payload):
        assert url == "https://openrouter.ai/api/v1/chat/completions"
        assert headers["Authorization"] == "Bearer fake-local-openai"
        assert payload["model"] == "openrouter/free"
        return {"data": {"choices": [{"message": {"content": "{}"}}],
                         "usage": {"prompt_tokens": 1, "completion_tokens": 1}}}

    monkeypatch.setattr(sources, "json_request", exa_request)
    monkeypatch.setattr(model, "json_request", model_request)
    assert sources.Exa(snapshots, spend).search("Example Company")["status"] == "empty"
    assert model.model_json(snapshots, spend, model.configured_model(None, offline=False), "prompt", {}) == {}


@pytest.mark.parametrize("use_env_key", [True, False])
def test_openrouter_uses_environment_key_before_local(local_file, monkeypatch, use_env_key):
    core.set_local_keys(
        OPENROUTER_API_KEY="fake-local-key", OPENAI_BASE_URL="https://local.example/v1",
        OPENAI_MODEL="openai/gpt-4o-mini",
    )
    if use_env_key:
        monkeypatch.setenv("OPENROUTER_API_KEY", "fake-env-key")
        expected = ("https://openrouter.ai/api/v1/chat/completions", "Bearer fake-env-key", "openrouter/free")
    else:
        monkeypatch.setenv("OPENAI_BASE_URL", "https://env.example/v1")
        monkeypatch.setenv("OPENAI_MODEL", "gemini-3.1-flash-lite")
        expected = ("https://openrouter.ai/api/v1/chat/completions", "Bearer fake-local-key", "openrouter/free")

    def request(url, *, headers, payload):
        assert (url, headers["Authorization"], payload["model"]) == expected
        return {"data": {"choices": [{"message": {"content": "{}"}}],
                         "usage": {"prompt_tokens": 1, "completion_tokens": 1}}}

    monkeypatch.setattr(model, "json_request", request)
    snapshots = sources.Snapshots(False, local_file.parent.parent)
    assert model.model_json(snapshots, sources.Spend(1), model.configured_model(None, offline=False), "prompt", {}) == {}


@pytest.mark.parametrize("with_bad_store", [False, True])
def test_offline_replay_never_reads_keys(local_file, monkeypatch, tmp_path, with_bad_store):
    if with_bad_store:
        local_file.write_text("GEMINI_API_KEY: [invalid")
        monkeypatch.setenv("OPENAI_MODEL", "ignored-invalid-model")
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *args, **kwargs: pytest.fail("Offline made a network request"))
    _, trace = core.start_run("UOB", offline=True)
    assert trace["mode"] == "offline"
    assert trace["pipeline_status"]["drafts"] == "complete"


@pytest.mark.parametrize("keys,missing", [({}, "TAVILY_API_KEY, OPENROUTER_API_KEY"),
                                          ({"TAVILY_API_KEY": "fake-tavily"}, "OPENROUTER_API_KEY"),
                                          ({"OPENROUTER_API_KEY": "fake-router"}, "TAVILY_API_KEY")])
def test_live_research_error_lists_only_missing_required_keys(local_file, keys, missing):
    core.set_local_keys(**keys)
    with pytest.raises(sources.ResearchError) as error:
        company.research_company({"mode": "live"}, {"max_spend": 1})
    assert str(error.value) == (f"Missing keys for live mode: {missing}. "
                                "Set them in config/local-keys.yml or as environment variables.")


def test_invalid_settings_errors_do_not_echo_contents(local_file):
    with pytest.raises(ValueError, match="supported local key names") as error:
        core.set_local_keys(UNKNOWN="fake-unrecognized-value")
    assert "fake-unrecognized-value" not in str(error.value)
    local_file.write_text("GEMINI_API_KEY: [fake-malformed-value")
    with pytest.raises(ValueError, match="Cannot read config/local-keys.yml") as error:
        core.key_status()
    assert "fake-malformed-value" not in str(error.value)


@pytest.mark.parametrize("base_url", [
    "http://models.example/v1", "http://localhost:8000/v1", "http://127.0.0.1:8000/v1",
    "models.example/v1", "https://models.example:bad/v1", "https://user:fake-token@models.example/v1",
    "https://models.example/v1#fragment",
])
def test_invalid_local_base_url_does_not_create_store(local_file, base_url):
    with pytest.raises(ValueError) as error:
        core.set_local_keys(OPENAI_BASE_URL=base_url, GEMINI_API_KEY="fake-openai")
    assert str(error.value) == "OPENAI_BASE_URL must be an absolute HTTPS URL without credentials or a fragment"
    assert not local_file.exists()


@pytest.mark.parametrize("invalid_key, invalid_value, message", [
    ("OPENAI_BASE_URL", "http://model.example/v1",
     "OPENAI_BASE_URL must be an absolute HTTPS URL without credentials or a fragment"),
    ("OPENAI_MODEL", "fake-unsupported-model",
     "OPENAI_MODEL must be one of: gpt-4o-mini, openai/gpt-4o-mini, gpt-6.1-terra, gemini-3.1-flash-lite"),
])
def test_invalid_openai_override_leaves_existing_store_unchanged(local_file, invalid_key, invalid_value, message):
    core.set_local_keys(EXA_API_KEY="fake-saved-exa", OPENAI_MODEL="gemini-3.1-flash-lite")
    before = local_file.read_bytes()
    with pytest.raises(ValueError) as error:
        core.set_local_keys(EXA_API_KEY="fake-updated-exa", **{invalid_key: invalid_value})
    assert str(error.value) == message
    assert local_file.read_bytes() == before


def test_optional_openai_overrides_accept_valid_values_and_can_be_cleared(local_file):
    base_url = "https://models.example/v1/?api-version=1"
    core.set_local_keys(OPENAI_BASE_URL=base_url, OPENAI_MODEL="gpt-4o-mini")
    assert core.local_key_settings() == {"OPENAI_BASE_URL": base_url, "OPENAI_MODEL": "gpt-4o-mini"}

    core.set_local_keys(OPENAI_BASE_URL="", OPENAI_MODEL="")
    assert core.local_key_settings() == {"OPENAI_BASE_URL": None, "OPENAI_MODEL": None}
