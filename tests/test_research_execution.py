from threading import Event
from time import monotonic, sleep

from fastapi.testclient import TestClient

from agent import core, research_overview as report, run, sources
from agent.evidence import evidence_summary
from agent.feedback import research_run_status
from agent.research_execution import EXECUTION, ResearchExecution
from agent.web import create_app


def test_web_publishes_finished_sections_and_retries_only_the_gap(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    for step in ("company", "contacts", "evidence", "route"):
        monkeypatch.setattr(core, f"research_{step}", lambda *_: None)
    monkeypatch.setattr(report, "current_devin_product", lambda *_: [])
    monkeypatch.setattr(report, "report_model_key", lambda *_: None)
    ai_started = Event()
    finish_ai = Event()
    financial_started = Event()
    finish_financial = Event()
    calls = []
    source = {"claim": "Acme builds software for businesses.", "url": "https://acme.example/about"}

    def business(trace, *args, search, category=None, on_section=None):
        calls.append(category or "all")
        if category:
            assert category == "financial"
            return {"sections": {category: [source]}, "status": ""}
        assert ai_started.wait(4), "AI Overview must run alongside the Detailed Report"
        on_section("company", [source], [])
        financial_started.set()
        assert finish_financial.wait(4)
        return {"sections": {"company": [source], "industry": [source], "news": [source], "financial": []},
                "status": "Financial research could not finish."}

    def overview(trace, *_):
        ai_started.set()
        assert finish_ai.wait(4)
        trace["ai_overview"] = {"sections": {"intro": [source]}}

    monkeypatch.setattr(report, "business_report", business)
    monkeypatch.setattr(report, "research_ai_overview", overview)

    def await_job(client, ticket, predicate):
        deadline = monotonic() + 4
        while monotonic() < deadline:
            response = client.get(f"/api/research-jobs/{ticket}")
            assert response.status_code == 200, response.text
            job = response.json()
            if predicate(job):
                return job
            assert job["state"] == "running", job.get("error")
            sleep(0.01)
        raise AssertionError("Expected a research checkpoint before the deadline")

    with TestClient(create_app(), base_url="http://localhost") as client:
        response = client.post("/api/research-jobs", json={"company": "Acme", "domain": "acme.example"})
        assert response.status_code == 202
        ticket = response.json()["job_id"]
        try:
            assert financial_started.wait(4)
            early = await_job(client, ticket, lambda job: job["first_result"])
            assert early["state"] == "running"
            assert early["view"]["business_report"]["sections"] == {"company": [source]}
            assert early["view"]["trace"]["research_execution"]["sections"]["ai_overview"] == "running"
            response = client.get(f"/api/research-jobs/{ticket}?after={early['revision']}")
            assert "view" not in response.json()
            response = client.get(f"/api/research-jobs/{ticket}?final_only=true")
            assert response.json()["state"] == "running"
            assert "view" not in response.json()
            finish_financial.set()
            await_job(client, ticket, lambda job: job["view"]["business_report"].get("status"))
        finally:
            finish_ai.set()
            finish_financial.set()
        partial = await_job(client, ticket, lambda job: job["state"] == "complete")
        trace = partial["view"]["trace"]
        before = trace["research_execution"]
        assert research_run_status(trace)[0] == "partial"
        assert before["first_result_ms"] <= before["settled_ms"]
        assert "full_report_ms" not in before
        assert {"company", "evidence", "detailed_report", "ai_overview", "synthesis"} <= before["stages"].keys()

        new_ticket = client.post(f"/api/runs/{partial['run_id']}/retry-section/financial")
        assert new_ticket.status_code == 202
        completed = await_job(client, new_ticket.json()["job_id"], lambda job: job["state"] == "complete")
        refreshed = completed["view"]["trace"]
        assert calls == ["all", "financial"]
        assert refreshed["ai_overview"] == trace["ai_overview"]
        assert refreshed["business_report"]["sections"] == {key: [source] for key in report.BUSINESS_SECTIONS}
        assert refreshed["research_execution"]["first_result_ms"] == before["first_result_ms"]
        assert refreshed["research_execution"]["section_retries"][0]["result"] == "ready"
        assert research_run_status(refreshed)[0] == "success"


def test_extracted_markdown_is_reused_across_adapters_with_provenance(tmp_path, monkeypatch):
    url = "https://acme.example/about"
    monkeypatch.setattr(sources, "_live_keys", lambda *_: {"TAVILY_API_KEY": "test-only"})
    requests = []

    def request(endpoint, *, headers, payload):
        requests.append((endpoint, payload))
        return 200, {}, b'{"results":[{"url":"https://acme.example/about","raw_content":"# Acme [Bank](/bank)"}]}'

    monkeypatch.setattr(sources, "request", request)
    execution = ResearchExecution(None)
    token = EXECUTION.set(execution)
    try:
        with execution.stage("company"):
            first = sources.ResearchSite(sources.Snapshots(False, tmp_path)).fetch(url, "acme.example")
        with execution.stage("ai_overview"):
            second = sources.ResearchSearch(sources.Snapshots(False, tmp_path), sources.Spend(0)).extract_pages(
                [url], preserve_markdown=True,
            )
    finally:
        EXECUTION.reset(token)
    assert len(requests) == 1
    assert first["text"] == "Acme Bank"
    assert first["links"] == ["https://acme.example/bank"]
    assert second["results"][0]["text"] == "# Acme [Bank](/bank)"
    assert second["results"][0]["snapshot"] == first["snapshot"]
    metrics = execution.measurements()
    assert metrics["company"]["calls"] == {"Tavily": 1}
    assert metrics["ai_overview"]["reused_pages"] == 1


def test_model_outage_needs_saved_findings_to_count_as_usable():
    trace = {
        "pipeline_status": {"company": "OpenRouter request failed", "contacts": "deferred"},
        "research_model_unavailable": {"step": "company"},
    }
    assert research_run_status(trace)[0] == "failed"
    trace["business_report"] = {"sections": {"company": [{"claim": "Acme builds payment infrastructure."}]}}
    assert research_run_status(trace)[0] == "partial"
    trace["research_execution"] = {"state": "running"}
    assert research_run_status(trace)[0] == "unfinished"


def test_fintech_research_and_outreach_use_same_verified_peers(tmp_path, monkeypatch):
    from agent.crm import outreach_case_examples

    monkeypatch.setattr(run, "ROOT", tmp_path)
    _, trace = run.start_trace("Airwallex", domain="airwallex.com")
    trace["company_brief"] = {"details": {"industry": {"value": "Fintech", "url": "https://airwallex.com/about"}}}
    claim = "Build payment provider integrations for the engineering team."
    trace["report_summary"] = {"devin_use_case": {"task": claim}}
    research = evidence_summary(trace)
    outreach = outreach_case_examples(trace, claim)
    assert [row["name"] for row in research["lookalike_rows"]] == [row["name"] for row in outreach]
    assert research["lookalike"]["name"] == "EBANX"
    assert research["icp_strength"] == "strong"


def test_unsuccessful_section_retry_preserves_the_synthesis_and_skips_other_lanes(monkeypatch):
    def no_other_research(*args, **kwargs):
        raise AssertionError("A retry with no new findings must leave the previous summary alone")

    trace = {
        "mode": "live", "input": {"name": "Acme", "domain": "acme.example"}, "sources": [],
        "business_report": {"sections": {"financial": [], "company": [{"claim": "Acme builds software."}]}},
        "ai_overview": {"sections": {"intro": [{"claim": "Acme uses AI."}]}},
        "report_summary": {"why_now": [{"reason": "An existing supported reason."}]},
    }
    monkeypatch.setattr(report, "research_ai_overview", no_other_research)
    monkeypatch.setattr(report, "current_devin_product", no_other_research)
    monkeypatch.setattr(report, "report_model_key", no_other_research)
    monkeypatch.setattr(report, "business_report", lambda *args, category, **kwargs: {"sections": {category: []}})
    report.research_report_sections(trace, spend=sources.Spend(1), only="financial")
    assert trace["report_summary"] == {"why_now": [{"reason": "An existing supported reason."}]}
    assert trace["business_report"]["sections"]["company"] == [{"claim": "Acme builds software."}]


def test_grouped_extracts_reuse_pages_and_retry_missing_url(tmp_path, monkeypatch):
    search = sources.ResearchSearch(sources.Snapshots(False, tmp_path), sources.Spend(1))
    first, second, missing = [f"https://example.com/{path}" for path in ("about", "news", "careers")]
    calls = []

    def extract(endpoint, payload, **kwargs):
        urls = payload["urls"]
        calls.append(urls)
        return {"status": "ok", "snapshot": "tavily-extract/record.json", "fetched_at": "2026-12-01", "results": [
            {"url": url, "text": f"Source text for {url}"} for url in urls if url != missing or len(urls) == 1
        ]}

    monkeypatch.setattr(search, "_tavily", extract)
    token = EXECUTION.set(ResearchExecution(lambda *_: None))
    try:
        sources.prefetch_pages(search, [first, second, first, missing])
        for url in (first, second, missing):
            result = search.contents(url)
            assert result["results"][0]["text"] == f"Source text for {url}"
            assert result["snapshot"] == "tavily-extract/record.json"
            assert result["fetched_at"] == "2026-12-01"
    finally:
        EXECUTION.reset(token)
    assert calls == [[first, second, missing], [missing]]


def test_profile_discovery_overlaps_company_research_once(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    from agent import company
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    news_started = Event()
    news_calls = []

    def news(trace, domain, search, *, parallel=False):
        news_started.set()
        news_calls.append(domain)
        assert company_started.wait(2)
        return [], []

    monkeypatch.setattr(company, "collect_recent_news", news)
    discovery_started, company_started = Event(), Event()
    searches = []

    def discover(account, search):
        searches.append(account["domain"])
        discovery_started.set()
        assert company_started.wait(2)
        return {"status": "ok", "results": [{"url": "https://imagine.ai/research/acme"}]}

    def finish(trace, config, cap, drafts, execution):
        company_started.set()
        assert news_started.wait(2)
        assert company.company_news_results(trace, "acme.example", None) == ([], [])
        assert discovery_started.wait(2)
        report.locate_profile(trace, sources.Snapshots(False, tmp_path))
        return trace["run_id"], trace

    monkeypatch.setattr(report, "discover_profile", discover)
    monkeypatch.setattr(report, "prefetch_pages", lambda *_: None)
    monkeypatch.setattr(sources.ResearchSearch, "contents", lambda *args, **kwargs: {"results": [], "status": "empty"})
    monkeypatch.setattr(core, "_finish_run", finish)
    core.start_run("Acme", domain="acme.example")
    assert searches == news_calls == ["acme.example"]


def test_overview_call_timings_exclude_credentials_and_query(monkeypatch):
    execution = ResearchExecution(lambda *_: None)
    monkeypatch.setattr(sources, "request", lambda *args, **kwargs: (503, {}, b""))
    token = EXECUTION.set(execution)
    try:
        with execution.stage("ai_overview"):
            sources.json_request("https://api.tavily.com/search", headers={"Authorization": "secret"},
                                 payload={"query": "private"})
    finally:
        EXECUTION.reset(token)
    row, = execution.measurements()["ai_overview"]["call_timings"]
    assert set(row) == {"start_ms", "elapsed_ms", "provider", "purpose"}
    assert row["provider"] == "Tavily" and row["purpose"] == "search"


def test_company_ai_search_starts_before_company_finishes_and_is_reused(tmp_path, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(core, "early_profile_discovery", lambda *_: ("acme.example", {}))
    monkeypatch.setattr(core, "early_company_news", lambda *_: ("acme.example", ([], [])))
    monkeypatch.setattr(report, "locate_profile", lambda *a, **kw: None)
    monkeypatch.setattr(report, "fallback_overview", lambda _: {})
    monkeypatch.setattr(report, "enrich_people_and_jobs", lambda *a: None)
    started = Event()
    release = Event()
    calls = []

    def search(key, *, spend, domain, **kwargs):
        calls.append(domain)
        started.set()
        assert release.wait(2)
        spend.add({"cost_usd": 0.01})
        return {"sections": {}, "snapshot_metrics": [], "jobs": []}, ""

    monkeypatch.setattr(report, "search_overview", search)

    def finish(trace, config, cap, drafts, execution):
        assert started.wait(2)
        release.set()
        spend = sources.Spend(1)
        report.research_ai_overview(trace, None, {"OPENAI_API_KEY": "test-key"}, "test", SimpleNamespace(search=None), spend)
        core.charge_early_research(execution, spend)
        assert spend.cost == 0.01
        assert trace["ai_overview"]["provider"] == "OpenAI web search"
        return trace["run_id"], trace

    monkeypatch.setattr(core, "_finish_run", finish)
    core.start_run("Acme", domain="acme.example", max_spend=5)
    assert calls == ["acme.example"]


def test_detailed_retrieval_overlaps_contacts_and_charges_once(tmp_path, monkeypatch):
    from agent.model import FALLBACK

    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(core, "early_profile_discovery", lambda *_: ("acme.example", {}))
    monkeypatch.setattr(core, "early_company_news", lambda *_: ("acme.example", ([], [])))
    monkeypatch.setattr(core, "early_ai_research", lambda *_: None)
    for step in ("company", "evidence", "route"):
        monkeypatch.setattr(core, f"research_{step}", lambda *_: None)
    monkeypatch.setattr(report, "research_ai_overview", lambda *_: None)
    monkeypatch.setattr(report, "current_devin_product", lambda *_: [])
    monkeypatch.setattr(report, "summarize_account", lambda *_: {})
    monkeypatch.setattr(sources.ResearchSearch, "search", lambda *_, **__: {"results": []})
    monkeypatch.setattr(core, "prefetch_contact_sources", lambda *_: None)
    monkeypatch.setattr(core, "early_people_search", lambda *_: None)
    retrieval_started, contacts_started = Event(), Event()
    retrieved = []

    def retrieve(trace, keys, model):
        assert not trace.get("pipeline_status")
        retrieval_started.set()
        assert contacts_started.wait(2)
        FALLBACK.get().report_spend.add({"cost_usd": 0.04})
        retrieved.append(trace["input"]["domain"])
        return {"categories": {}}, ""

    def contacts(trace, config, cap):
        assert retrieval_started.wait(2)
        execution = EXECUTION.get()
        assert cap + sum(s.maximum for s in (execution.early_ai_spend, execution.early_detailed_spend,
                                             execution.early_people_spend)) == 5
        contacts_started.set()

    monkeypatch.setattr(report, "run_tavily", retrieve)
    monkeypatch.setattr(core, "research_contacts", contacts)
    _, trace = core.start_run("Acme", domain="acme.example", max_spend=5, generate_drafts=False)

    assert retrieved == ["acme.example"]
    assert trace["totals"]["cost_usd"] == 0.04
    assert "detailed_retrieval" in trace["research_execution"]["stages"]
