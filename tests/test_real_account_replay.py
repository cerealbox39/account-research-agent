"""Offline byte-stable replay tests for the real-account Grab snapshot."""
import json

from agent import core, run, sources


def test_grab_real_account_replays_offline_byte_stable(tmp_path, monkeypatch):
    def fail_network(*args, **kwargs):
        raise AssertionError("Offline replay must not make network requests")

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.setattr(sources, "request", fail_network)
    monkeypatch.setattr(run, "ROOT", tmp_path)

    candidates = core.search_accounts("Grab", offline=True)
    assert candidates and candidates[0]["domain"] == "grab.com"

    _, first = core.start_run("Grab", offline=True)
    _, second = core.start_run("Grab", offline=True)

    assert json.dumps({**first, "run_id": "X"}, sort_keys=True) == json.dumps({**second, "run_id": "X"}, sort_keys=True)
    assert first["mode"] == "offline"
    assert first["facts"]
    assert first["contacts"]
    source_urls = {src["id"]: src.get("url") for src in first["sources"]}
    assert any("grab.com" in (url or "") for url in source_urls.values())
    for fact in first["facts"]:
        assert source_urls.get(fact["source"])
        assert fact.get("event_date")
        assert fact["claim"] == sources.redact(fact["claim"])

    _, by_domain = core.start_run("grab.com", offline=True)
    _, by_domain_repeat = core.start_run("grab.com", offline=True)
    assert json.dumps({**by_domain, "run_id": "X"}, sort_keys=True) == json.dumps(
        {**by_domain_repeat, "run_id": "X"}, sort_keys=True,
    )
    assert by_domain["facts"]
    assert by_domain["contacts"]
