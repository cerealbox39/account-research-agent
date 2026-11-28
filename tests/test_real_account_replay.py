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
    assert bare["route"]["name"] == "brief_only"
    assert bare["drafts"]
    for draft in bare["drafts"]:
        assert draft["signal_strength"] == "weak"
        assert draft["signal_strength_label"] == "Light-touch opener"
        assert draft["outreach_angle"] == "company_news"
        assert draft["focus_signal"] is None
        assert draft["icp_branch"] == "light_touch_opener"
        assert draft["text"] == sources.redact(draft["text"])
        assert draft["subject"] == sources.redact(draft["subject"])

    first_id, first = core.start_run("UOB", domain="uob.com.sg", offline=True)
    _, second = core.start_run("UOB", domain="uob.com.sg", offline=True)

    assert json.dumps({**first, "run_id": "X"}, sort_keys=True) == json.dumps({**second, "run_id": "X"}, sort_keys=True)
    assert first["mode"] == "offline"
    assert first["facts"]
    assert first["contacts"]
    assert first["route"]["name"] == "brief_only"
    assert first["drafts"]
    for draft in first["drafts"]:
        assert draft["signal_strength"] == "weak"
        assert draft["signal_strength_label"] == "Light-touch opener"
        assert draft["outreach_angle"] == "company_news"
        assert draft["focus_signal"] is None
        assert draft["icp_branch"] == "light_touch_opener"
        assert draft["text"] == sources.redact(draft["text"])
        assert draft["subject"] == sources.redact(draft["subject"])
    checks = {row["id"]: row["result"] for row in core.run_checks(first_id)}
    assert checks["sourced_claims"] == "pass"
    assert checks["verified_numbers"] == "pass"
    assert "fail" not in checks.values()
    for row in first["inactive_evidence"]:
        assert "#" not in row["claim"]
        for noise in ("I’m interested", "I'm interested", "Application generator", "Get past ATS filters", "Generate application"):
            assert noise not in row["claim"]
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
    assert by_domain["drafts"]
    assert by_domain["partner_evidence"] == first["partner_evidence"]
