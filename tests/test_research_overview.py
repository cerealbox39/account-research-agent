from agent import research_overview as report
from agent.sources import Snapshots


def test_imagine_signals_keep_their_own_date_and_citation():
    parser = report.ImagineParser("https://imagine.ai/research/acme")
    parser.feed("""
        <main><h1>Acme Bank</h1><p>Acme processes payments across the region.</p>
          <a href="https://acme.example/">Acme</a>
          <section id="signals"><ol>
            <li><p>Oct 30, 2026</p><p>Acme began replacing its transaction ledger.</p>
                <a href="https://acme.example/ledger">Acme</a></li>
            <li><p>Oct 11, 2026</p><p>Acme opened a branch.</p>
                <a href="https://acme.example/branch">Acme</a></li>
          </ol></section>
        </main>
    """)
    metadata = parser.metadata()
    assert metadata["profile_title"] == "Acme Bank"
    assert metadata["profile_sections"]["intro"] == "Acme processes payments across the region."
    assert metadata["profile_signals"][0] == {
        "text": "Oct 30, 2026 Acme began replacing its transaction ledger. Acme",
        "links": ["https://acme.example/ledger"],
    }
    assert metadata["profile_signals"][1]["links"] == ["https://acme.example/branch"]


def test_report_summarizes_each_curated_tavily_category_with_free_openrouter(tmp_path, monkeypatch):
    quote = "Acme shared the operating results on Oct 30, 2026."
    good = {"url": "https://acme.example/results", "text": quote, "full_text": True}
    weak = {"url": "https://other.example/summary", "text": "Unverified snippet", "full_text": False}

    def collect(trace, keys, model):
        assert model == "openrouter/free"
        return {section: [good, weak] for section in report.BUSINESS_SECTIONS}, ""

    def analyze(url, *, headers, payload):
        import json
        assert url == report.OPENROUTER_URL
        assert headers["Authorization"] == "Bearer router-test"
        assert payload["model"] == "openrouter/free"
        sections = json.loads(payload["messages"][1]["content"])["sections"]
        (section,) = sections
        (doc,) = sections[section]["evidence"]
        assert doc["url"] == good["url"]
        content = json.dumps({"sections": {section: [
            {"text": "Acme published results.", "source": doc["id"], "quote": quote,
             "event_date": "2026-10-30"},
            {"text": "Acme opened a branch.", "source": doc["id"], "quote": "This quote cannot be verified."},
        ]}})
        return {"data": {"choices": [{"message": {"content": content}, "finish_reason": "stop"}]}}

    monkeypatch.setattr(report, "run_tavily", collect)
    monkeypatch.setattr(report, "json_request", analyze)
    trace = {"input": {"name": "Acme", "domain": "acme.example"}, "sources": []}
    result = report.business_report(trace, Snapshots(False, tmp_path),
                                    {"TAVILY_API_KEY": "tavily-test", "OPENROUTER_API_KEY": "router-test"},
                                    "openrouter/free")
    assert list(result["sections"]) == list(report.BUSINESS_SECTIONS)
    for (row,) in result["sections"].values():
        assert (row["claim"], row["url"], row["event_date"]) == ("Acme published results.", good["url"], "2026-10-30")
    assert {source["url"] for source in trace["sources"]} == {good["url"]}


def test_summary_keeps_weak_and_secondary_signals_but_rejects_them_as_devin_tasks(tmp_path, monkeypatch):
    trace = {"input": {"name": "Acme"}, "research_date": "2026-11-30"}
    secondary = {"claim": "Acme opened a branch.", "event_date": "2026-10-30",
                 "url": "https://imagine.ai/research/acme", "source_kind": "Imagine.ai profile"}
    weak = {"claim": "Acme may upgrade its systems.", "event_date": "2026-10-31",
            "url": "https://acme.example/news", "devin_relevance": "weak"}
    rejected = {**weak, "devin_relevance": "no"}
    stale = {**weak, "event_date": "2020-08-17"}
    for index in (0, 1):
        def analyze(snapshots, key, model, prompt, inputs):
            assert [signal["claim"] for signal in inputs["signals"]] == [secondary["claim"], weak["claim"]]
            return {"why_now": [{"id": 0, "reason": "Opened a branch."}, {"id": 0, "reason": "Duplicate."}],
                    "devin_use_case": {"id": index, "task": "Replace the ledger.", "rating": "yes"}}

        monkeypatch.setattr(report, "free_json", analyze)
        result = report.summary_signals(trace, Snapshots(False, tmp_path), "key", "openrouter/free",
                                        {"signals": [secondary]}, {"signals": [weak, rejected, stale]})
        assert len(result["why_now"]) == 1
        assert result["why_now"][0]["url"] == secondary["url"]
        assert result["devin_use_case"] is None


def test_snapshot_preserves_value_context_and_badge_without_model():
    url = "https://imagine.ai/research/acme"
    parser = report.ImagineParser(url)
    parser.feed("""
        <main><h1>Acme</h1><p>Acme builds payments software.</p>
          <section id="snapshot"><dl>
            <div><dt>Employees</dt><dd>3,800 FTE</dd><dd>June 30, 2026</dd></div>
            <div><dt>Technology budget</dt><dd>Not published</dd></div>
            <div><dt>AI/ML headcount</dt><dd>Not disclosed<span data-slot="badge">est.</span></dd>
                <dd>About 10 historical analytics staff.</dd></div>
          </dl></section>
          <section id="leadership"><h4>Kim Acme</h4><p>Chief Information Officer</p></section>
          <section id="questions"><ul><li>What models does Acme use?</li></ul></section>
        </main>
    """)
    profile = {"url": url, **parser.metadata()}
    metrics = report.snapshot_metrics(profile)
    assert metrics[0] == {"label": "Employees", "value": "3,800 FTE", "badge": "",
                          "context": "June 30, 2026", "url": url + "#snapshot"}
    assert (metrics[1]["label"], metrics[1]["value"]) == ("Technology spend", "Not published")
    assert (metrics[2]["value"], metrics[2]["badge"]) == ("Not disclosed", "est.")
    excerpts = report.profile_excerpts(profile)
    assert excerpts["intro"][0]["claim"] == "Acme builds payments software."
    assert excerpts["leadership"][0]["claim"] == "Kim Acme — Chief Information Officer"
    assert excerpts["questions"][0]["url"] == url + "#questions"


def test_tavily_planner_uses_focused_fallback_when_provider_fails():
    import asyncio
    from agent.tavily_worker import resilient_planner

    async def failed(state, prompt):
        yield {"type": "query_generating"}
        raise RuntimeError("upstream limited")

    async def collect():
        state = {"company": "Acme Bank", "company_url": "https://acme.example"}
        return [event async for event in resilient_planner(failed, "financial")(state, "")]

    result = asyncio.run(collect())
    assert result[-1]["type"] == "queries_complete"
    assert result[-1]["count"] == 2
    assert 'site:acme.example' in result[-1]["queries"][0]
    assert 'revenue' in result[-1]["queries"][0]
