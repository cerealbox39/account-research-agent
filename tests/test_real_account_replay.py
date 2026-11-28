"""Offline byte-stable replay tests for the real-account UOB snapshot."""
import json

from agent import core, run, sources
from agent.config import load_yaml


def test_uob_real_account_replays_offline_byte_stable(tmp_path, monkeypatch):
    def fail_network(*args, **kwargs):
        raise AssertionError("Offline replay must not make network requests")

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.setattr(sources, "request", fail_network)
    monkeypatch.setattr(run, "ROOT", tmp_path)

    candidates = core.search_accounts("UOB", offline=True)
    assert any(c["domain"] == "uob.com.sg" for c in candidates)

    _, bare = core.start_run("UOB", offline=True)
    _, bare_repeat = core.start_run("UOB", offline=True)
    assert json.dumps({**bare, "run_id": "X"}, sort_keys=True) == json.dumps(
        {**bare_repeat, "run_id": "X"}, sort_keys=True,
    )
    assert bare["mode"] == "offline"
    assert bare["facts"]
    assert bare["contacts"]

    _, first = core.start_run("UOB", domain="uob.com.sg", offline=True)
    _, second = core.start_run("UOB", domain="uob.com.sg", offline=True)

    assert json.dumps({**first, "run_id": "X"}, sort_keys=True) == json.dumps({**second, "run_id": "X"}, sort_keys=True)
    assert first["mode"] == "offline"
    assert first["facts"]
    assert first["contacts"]
    assert core.contact_summary(first)["partner_evidence"] == first["partner_evidence"]
    assert {row["id"]: row["status"] for row in first["partner_evidence"]} == {
        row["id"]: "none" for row in load_yaml("config/partners.yml")["partners"]
    }
    source_urls = {src["id"]: src.get("url") for src in first["sources"]}
    assert any("uob.com.sg" in (url or "") for url in source_urls.values())
    for fact in first["facts"]:
        assert source_urls.get(fact["source"])
        assert fact.get("event_date")
        assert fact["claim"] == sources.redact(fact["claim"])

    _, by_domain = core.start_run("uob.com.sg", offline=True)
    _, by_domain_repeat = core.start_run("uob.com.sg", offline=True)
    assert json.dumps({**by_domain, "run_id": "X"}, sort_keys=True) == json.dumps(
        {**by_domain_repeat, "run_id": "X"}, sort_keys=True,
    )
    assert by_domain["facts"]
    assert by_domain["contacts"]
    assert by_domain["partner_evidence"] == first["partner_evidence"]
