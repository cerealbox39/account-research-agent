import json
import gzip
from functools import partial

import pytest
from fastapi.testclient import TestClient

from agent import company, core, forbes, run, sources
from agent.web import create_app


PROFILE = "https://www.forbes.com/companies/singtel/"
FILING = "https://filings.example/singtel/report.pdf"
QUOTE = "Singtel announced a billing platform migration on 2026-10-01."


def test_forbes_extracts_only_labeled_stats_from_a_matched_company(tmp_path, monkeypatch):
    fields = ["Telecommunications Services, Cable Supplier", "1879", "Singapore", "Singapore", "Kuan Moon Yuen", "21,000"]
    profile = '<script type="application/ld+json">{"@type":"Organization","url":{"link":"http://www.singtel.com"}}</script>' + "".join(
        f'<dt class="profile-stats__title">{label}</dt><dd class="profile-stats__text"><span>{value}</span></dd>'
        for label, value in zip(forbes.FIELDS, fields)
    )

    def request(url, **kwargs):
        assert kwargs["public_only"]
        if url.endswith("/robots.txt"):
            return 200, {"Content-Encoding": "gzip"}, gzip.compress(b"User-agent: *\nDisallow: /private/\n")
        assert url == PROFILE or url == "https://www.forbes.com/companies/wrong/"
        return 200, {"Content-Type": "text/html"}, profile.encode()

    monkeypatch.setattr(sources, "request", request)
    monkeypatch.setattr(sources.time, "sleep", lambda _: None)
    snapshots = sources.Snapshots(False, tmp_path)
    rows, stats = forbes.collect_profile("SingTel", "singtel.com", snapshots)
    assert rows[0][1]["status"] == "ok"
    assert [entry["value"] for entry in stats.values()] == [*fields[:-1], 21000]
    assert all(entry["url"] == PROFILE for entry in stats.values())
    trace = {"facts": [], "sources": [], "deal_size": {"band": "unknown"}, "forbes_profile": stats}
    assert company.company_summary(trace)["account_details"]["ceo"]["value"] == fields[4]
    rows, stats = forbes.collect_profile("Wrong", "wrong.com", snapshots)
    assert rows[0][1]["status"] == "skipped"
    assert stats == {}


@pytest.mark.parametrize("upload", [False, True])
def test_live_added_source_reaches_extraction_and_preserves_old_run(tmp_path, monkeypatch, upload):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(core, "Snapshots", partial(sources.Snapshots, root=tmp_path))
    monkeypatch.setattr(core, "research_company", partial(company.research_company, root=tmp_path))
    monkeypatch.setattr(core, "pdf_text", lambda _pdf: QUOTE)
    for stage in ("research_contacts", "research_evidence", "research_route", "research_drafts", "research_report_sections"):
        monkeypatch.setattr(core, stage, lambda *args, **kwargs: None)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setattr(sources.time, "sleep", lambda _: None)

    def request(url, *, headers=None, payload=None, public_only=False):
        assert url in {"https://api.tavily.com/search", "https://api.tavily.com/extract", "https://api.exa.ai/search"}
        if payload.get("urls") == [FILING]:
            assert not upload
            return 200, {}, json.dumps({"results": [{"url": FILING, "raw_content": QUOTE}]}).encode()
        return 200, {}, b'{"results": []}'

    def extract(_snapshots, _spend, _model, _prompt, inputs):
        assert {page["url"]: page["text"] for page in inputs["pages"]} == {FILING: QUOTE}
        return {"facts": [{"section": "pressure", "source_url": FILING, "quote": QUOTE, "event_date": "2026-10-01"}]}

    monkeypatch.setattr(sources, "request", request)
    monkeypatch.setattr(company, "model_json", extract)
    old_run, old = run.start_trace("Singtel", domain="singtel.com")
    with TestClient(create_app(), base_url="http://localhost") as client:
        response = client.post(f"/api/runs/{old_run}/research-source", params={"url": FILING},
                               content=b"%PDF-test" if upload else None,
                               headers={"Content-Type": "application/pdf"} if upload else None)
    assert response.status_code == 200, response.text
    trace = response.json()["trace"]
    assert trace["run_id"] != old_run
    source = next(row for row in trace["sources"] if row["type"] == "manual_source")
    assert source["url"] == FILING and source["status"] == "ok"
    assert any(fact["source"] == source["id"] and fact["quote"] == QUOTE for fact in trace["facts"])
    assert run.load_trace(old_run) == old
