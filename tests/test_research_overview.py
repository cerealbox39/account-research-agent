import pytest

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


def test_ai_vendor_search_keeps_account_sources_and_excludes_unrelated_cases():
    from types import SimpleNamespace

    cloud = "https://cloud.google.com/customers/acme"
    connector = "https://www.acme.example/docs/ai-connector"
    irrelevant = "https://cloud.google.com/customers/unrelated"

    def search(query, *, count, text_chars, include_domains):
        assert '"Acme"' in query and "acme.example" in include_domains
        return {"results": [
            {"url": cloud, "title": "Acme case study", "text": "Acme uses Gemini for support triage."},
            {"url": connector, "text": "The developer connector integrates Claude with Acme's sandbox."},
            {"url": irrelevant, "text": "Another company uses Gemini for data processing."},
        ]}

    trace = {"input": {"domain": "acme.example"}, "sources": []}
    rows = report.find_ai_provider_evidence(trace, SimpleNamespace(search=search), "Acme")
    assert [row["url"] for row in rows] == [cloud, connector]
    assert [row["url"] for row in trace["sources"]] == [cloud, connector]


def test_report_summarizes_each_curated_tavily_category_with_free_openrouter(tmp_path, monkeypatch):
    claims = {
        "company": "Acme builds payments and invoicing software for retailers.",
        "industry": "Acme competes with Example Pay in the retail payments sector.",
        "financial": "Acme reported USD 50 million in income for FY2025.",
        "news": "Acme launched its payments app on October 30, 2026.",
    }
    url = "https://acme.example/results"
    weak = {"url": "https://sitesmm.com/acme", "text": "Unverified website directory entry.", "full_text": False}

    def collect(trace, keys, model):
        assert model == "openrouter/free"
        return {"categories": {
            section: [{"url": url, "text": claim, "full_text": True, "event_date": "2026-10-30"}, weak]
            for section, claim in claims.items()
        }}, ""

    def analyze(url, *, headers, payload):
        import json
        assert url == report.OPENROUTER_URL
        assert headers["Authorization"] == "Bearer router-test"
        assert payload["model"] == "openrouter/free"
        sections = json.loads(payload["messages"][1]["content"])["sections"]
        (section,) = sections
        (doc,) = sections[section]["evidence"]
        assert doc["url"] == "https://acme.example/results"
        assert report.SECTION_GUIDANCE[section] in payload["messages"][0]["content"]
        content = json.dumps({"sections": {section: [
            {"text": claims[section], "source": doc["id"], "quote": claims[section],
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
    for section, (row,) in result["sections"].items():
        assert (row["claim"], row["url"], row["event_date"]) == (claims[section], url, "2026-10-30")
    assert {source["url"] for source in trace["sources"]} == {url}


def test_edited_report_keeps_valid_lanes_and_original_citations():
    from datetime import date

    issuer = "https://acme.example/results"
    exchange = "https://links.sgx.com/results"
    news = "https://acme.example/news"
    quote = "Acme reported SGD 22.9 billion of total income in FY2025."
    facts = {
        "company": [{"url": issuer, "text": "Acme provides consumer and institutional banking in Singapore."}],
        "industry": [{"url": issuer, "text": quote}],
        "financial": [{"url": issuer, "text": quote}, {"url": exchange, "text": quote}],
        "news": [{"url": news, "text": "Acme launched its payments app on October 30, 2026.",
                  "event_date": "2026-10-30"}],
    }
    pools = {section: report.make_documents(rows, prefix=section, source_kind="Tavily extracted source")
             for section, rows in facts.items()}
    markdown = (
        "## Business and products\n- Acme provides consumer and institutional banking in Singapore. [1]\n"
        "## Market and competitors\n- Acme reported SGD 22.9 billion in total income for FY2025. [1]\n"
        "## Financials and funding\n"
        "- Acme reported SGD 22.9 billion in total income for FY2025. [1][2]\n"
        "- Acme reported SGD 999 billion in total income for FY2025. [1]\n"
        "- Acme reported total income of SGD 22.9 billion for FY2025. [99]\n"
        "## Recent news\n"
        "- Acme launched its payments app on October 30, 2026. [3]\n"
        "- Acme is a bank providing consumer and institutional banking. [3]\n"
    )
    result = report.cited_business_rows(markdown, {"1": issuer, "2": exchange, "3": news},
                                        pools, "acme.example", date(2026, 11, 30))
    assert set(result) == {"company", "financial", "news"}
    (financial,) = result["financial"]
    assert financial["url"] == issuer
    assert financial["citations"] == [exchange]
    assert result["news"][0]["event_date"] == "2026-10-30"
    assert len(result["news"]) == 1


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


def test_decision_makers_and_minus_ones_share_the_contact_roster():
    from datetime import date

    from agent.contact_report import contact_summary
    from agent.contacts import contact_record, hierarchy
    from agent.report_people import add_leaders

    site = "https://acme.example/engineering"
    cto = contact_record("Dana Test", "Chief Technology Officer", "confirmed", "Official roster.", site,
                         config=hierarchy(live=True))
    cto.update(rank=1, include_in_plan=True)
    trace = {"input": {"domain": "acme.example"}, "contacts": [cto], "ai_overview": {
        "snapshot_metrics": [{"label": "Who owns AI", "value": "Lee Example"}], "sections": {},
    }}
    add_leaders(trace, [
        {"name": "Lee Example", "title": "VP of Data and AI", "type": "leader", "url": site,
         "quote": "Lee Example is VP of Data and AI.", "linkedin": "https://www.linkedin.com/in/lee-example"},
        {"name": "Alex Example", "title": "Engineering Director", "type": "leader", "url": site,
         "quote": "Engineering Director Alex Example oversees the internal coding platform."},
        {"name": "Robin Example", "title": "AI Engineering Lead", "type": "report", "url": site,
         "quote": "Robin Example is AI Engineering Lead."},
    ], date(2026, 12, 1))
    rows = {row["name"]: row for row in trace["contacts"]}
    keys = trace["ai_overview"]["key_contact_ids"]
    assert {name for name, row in rows.items() if row["id"] in keys} == {"Dana Test", "Lee Example"}
    assert rows["Dana Test"]["include_in_plan"]
    assert rows["Lee Example"]["linkedin_url"] == "https://www.linkedin.com/in/lee-example"
    robin = rows["Robin Example"]
    assert set(trace["ai_overview"]["next_level_contact_ids"]) == {robin["id"], rows["Alex Example"]["id"]}
    assert robin["possible_reports_to"] == rows["Lee Example"]["id"]
    assert robin["reports_to"] is None
    assert robin["id"] in contact_summary(trace)["possible_reports"][rows["Lee Example"]["id"]]


def test_contact_enrichment_rejects_changed_titles_and_employers_and_includes_current_ciso(monkeypatch):
    from types import SimpleNamespace

    from agent import report_people
    from agent.contacts import contact_summary, contact_record, hierarchy

    company, official = "Acme", "https://acme.example/leadership"
    def row(name, title):
        return contact_record(name, title, "predicted", "Older role clue.", official, config=hierarchy(live=True))

    roster = [row("Sam Changed", "CTO"), row("Robin Former", "Engineering Director"),
              row("Jamie Executive", "CTO"), row("Alex Scoped", "Head of Engineering, Data and AI"),
              row("Lee Example", "Engineering Director")]
    trace = {"input": {"name": company, "domain": "acme.example"}, "contacts": roster, "sources": [], "ai_overview": {
        "leadership_people": [{"name": "Taylor Unchecked", "role": "Engineering Director", "url": official}],
    }}
    active = [
        ("Sam Changed", "COO", company), ("Robin Former", "Engineering Director", "Other Bank"),
        ("Jamie Executive", "Chief Technology Officer", company), ("Alex Scoped", "Head of Engineering, Data & AI", company),
        ("Riley Security", "Chief Information Security Officer", company),
        ("Lee Example", "Chief of Staff - Technology", company),
    ]
    profiles = []
    for name, title, employer in active:
        url = "https://www.linkedin.com/in/" + name.lower().replace(" ", "-")
        profiles.append(dict(name=name, title=title, employer=employer, url=url, snippet=f"{title} at {employer}"))
    ciso = dict(name="Riley Security", title="Chief Information Security Officer", type="leader",
                url=official, quote="Riley Security is Chief Information Security Officer.")
    official_only = dict(name="Morgan Official", title="Head of Platform Engineering", type="leader",
                         url=official, quote="Morgan Official is Head of Platform Engineering.")
    departed = dict(name="Casey Example", title="Head of Engineering", type="leader",
                    url=official, quote="Casey Example is Head of Engineering.")
    contradicted = dict(name="Sam Changed", title="CTO", type="leader", url=official, quote="Sam Changed is CTO.")
    monkeypatch.setattr(report_people, "web_search_request", lambda *a, **kw: ({}, ""))
    monkeypatch.setattr(report_people, "web_result", lambda *a: (
        {"results": [ciso, official_only, departed, contradicted], "profiles": profiles},
        {official, *(profile["url"] for profile in profiles)}))
    monkeypatch.setattr(report_people, "find_open_jobs", lambda *a: [])

    monkeypatch.setattr(report_people.ResearchSearch, "search", lambda self, query, **_: {"results": [{
        "title": "Casey Example (@casey)", "url": "https://x.com/casey",
        "text": "# Casey Example (@casey)\n\nex-Engineering @ Acme, now at Other Bank",
    }]})
    monkeypatch.setattr(report_people.ResearchSearch, "indexed_people", lambda *a: {"results": []})
    report_people.enrich_people_and_jobs(trace, SimpleNamespace(snapshots=None),
                                         {"OPENAI_API_KEY": "mock", "TAVILY_API_KEY": "mock"}, None, company)

    sponsor, company_sourced, head, deputy, gatekeeper = trace["contacts"]
    assert [row["name"] for row in trace["contacts"]] == [
        "Jamie Executive", "Morgan Official", "Alex Scoped", "Lee Example", "Riley Security",
    ]
    assert company_sourced["linkedin_check_inconclusive"] and not company_sourced.get("linkedin_role_checked")
    assert company_sourced["role_source"] == official
    assert all(row["role_status"] == "confirmed" and row["linkedin_role_checked"] for row in (sponsor, head, deputy, gatekeeper))
    assert head["reports_to"] is None and head["possible_reports_to"] == sponsor["id"]
    assert trace["ai_overview"]["key_contact_ids"] == [sponsor["id"], company_sourced["id"]]
    assert trace["ai_overview"]["next_level_contact_ids"] == [head["id"], deputy["id"]]
    assert deputy["title"] == "Chief of Staff - Technology"
    assert gatekeeper["centre"] == "security_risk"
    assert "Security / risk lead" not in contact_summary(trace)["missing_roles"]
    assert any(source["type"] == "former_contact_bio" and source["url"] == "https://x.com/casey"
               for source in trace["sources"])


@pytest.mark.parametrize("title", ["Chief Digital Officer", "Chief Information Officer", "CTO"])
def test_current_linkedin_technology_sponsor_title_replaces_older_role(monkeypatch, title):
    from types import SimpleNamespace
    from agent import report_people
    from agent.contacts import contact_record, hierarchy

    company = "Acme"
    profile = "https://www.linkedin.com/in/alex-example"
    person = contact_record("Alex Example", "Engineering Director", "predicted",
                            "Old role clue", "https://acme.example/team", config=hierarchy(live=True))
    trace = {"input": {"name": company, "domain": "acme.example"}, "contacts": [person],
             "ai_overview": {}, "sources": []}
    result = {"profiles": [{"name": person["name"], "title": title,
                            "employer": company, "url": profile, "snippet": f"{title} at Acme"}]}
    monkeypatch.setattr(report_people, "search_people_and_jobs", lambda *a: (result, {profile}, ""))
    monkeypatch.setattr(report_people, "find_open_jobs", lambda *a: [])
    report_people.enrich_people_and_jobs(trace, SimpleNamespace(snapshots=None), {"OPENAI_API_KEY": "mock"}, None, company)
    contact, = trace["contacts"]
    assert (contact["title"], contact["linkedin_url"]) == (title, profile)


def test_job_research_shows_only_live_individual_openings_with_engineering_work():
    from datetime import date
    from types import SimpleNamespace

    from agent.report_people import active_jobs

    root = "https://careers.acme.example/jobs"
    live, closed, unrelated = [f"{root}/{role}" for role in ("open-456", "old-123", "general-789")]
    quote = "Build migration tooling for the core banking platform"
    candidates = [
        {"url": root, "title": "View careers page"},
        {"url": live, "title": "Software Engineer", "quote": quote, "use_case": "Build core banking migration tooling."},
        {"url": closed, "title": "Cloud Migration Engineer"},
        {"url": unrelated, "title": "Fraud Analyst"},
    ]

    def extract(urls, **kwargs):
        assert urls == [live, closed, unrelated]
        return {"results": [
            {"url": live, "text": f"Software Engineer. {quote}. Apply now."},
            {"url": closed, "text": "Cloud Migration Engineer. Apply now. This role is filled."},
            {"url": unrelated, "text": "Fraud Analyst. Apply now. Investigate retail transactions."},
        ]}

    trace = {"input": {"domain": "acme.example"}, "sources": []}
    site = SimpleNamespace(search=SimpleNamespace(extract_pages=extract))
    jobs = active_jobs(trace, site, candidates, date(2026, 11, 30))
    assert [(job["url"], job["use_case"]) for job in jobs] == [(live, "Build core banking migration tooling.")]


def test_empty_job_report_checks_official_roles_and_matches_canonical_url():
    from datetime import date
    from types import SimpleNamespace

    from agent.report_people import find_open_jobs

    listing = "https://careers.acme.example/job/8858b315-3daf-4d13-b88b-e6a3ce4ec6bb/"
    canonical = listing + "software-engineer/"

    def search(query, *, count, include_domains):
        assert "migration" in query and "Acme" in query
        assert include_domains == ["acme.example"]
        return {"results": [{"url": listing, "title": "Software Engineer - Acme Careers"}]}

    def extract(urls, **kwargs):
        assert urls == [listing]
        return {"results": [{"url": canonical,
                             "text": "Software Engineer\nBuild developer tooling for cloud migrations. Apply now."}]}

    trace = {"input": {"domain": "acme.example"}, "sources": []}
    site = SimpleNamespace(search=SimpleNamespace(search=search, extract_pages=extract))
    root = {"url": "https://careers.acme.example/jobs", "title": "View careers page"}
    assert find_open_jobs(trace, site, [root], date(2026, 12, 1), "Acme") == [
        {"url": canonical, "title": "Software Engineer", "event_date": None, "use_case": ""},
    ]


def test_summary_compares_both_reports_to_current_devin_and_uses_their_citations(monkeypatch):
    from agent import report_synthesis as summary

    news = "https://acme.example/news"
    quote = "Acme began a migration from .NET to Java on November 10, 2026."
    trace = {
        "input": {"name": "Acme", "domain": "acme.example"}, "research_date": "2026-11-30",
        "business_report": {"sections": {"news": [{"claim": quote, "url": news, "event_date": "2026-11-10"}]}},
        "ai_overview": {"sections": {"deploy": [{"claim": "Acme runs an internal software platform.", "url": "https://acme.example/platform"}]}},
    }
    product = [{"label": "Devin release notes", "url": "https://docs.devin.ai/release-notes/2026", "excerpt": "Devin runs tests."}]
    monkeypatch.setattr(summary, "sourced_industry", lambda trace: {"value": "Banking"})

    def model(snapshots, spend, key, prompt, inputs):
        assert [row["section"] for row in inputs["account_evidence"]] == ["detailed-news", "overview-deploy"]
        assert inputs["publisher_hosts"] == ["acme.example"]
        case = next(row for row in inputs["customer_cases"] if row["name"] == "Itaú")
        return {
            "publisher_names": {"acme.example": "Acme", "unrelated.example": "Unexpected"},
            "pain_points": [{"id": 1, "inference": "Platform changes could add delivery pressure."}],
            "why_now": [{"id": 0, "reason": "The migration is already underway."}],
            "pilot": {"id": 0, "task": "Port one .NET component to Java and add regression tests.",
                      "example_id": case["id"], "capability_id": 0},
        }

    monkeypatch.setattr(summary, "openai_json", model)
    result = summary.summarize_account(trace, None, "test-key", None, product)
    assert result["publisher_names"] == {"acme.example": "Acme"}
    assert result["pain_points"][0]["claim"].startswith("Inferred:")
    assert result["why_now"][0]["url"] == news
    assert result["devin_use_case"]["example"]["name"] == "Itaú"
    assert result["devin_use_case"]["capability"]["url"] == product[0]["url"]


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
                          "context": "June 30, 2026"}
    assert (metrics[1]["label"], metrics[1]["value"]) == ("Technology spend", "Not published")
    assert (metrics[2]["value"], metrics[2]["badge"]) == ("Not disclosed", "")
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


def test_live_profile_uses_only_tavily_search_and_extract(tmp_path, monkeypatch):
    from agent import sources

    url = "https://imagine.ai/research/dbs"
    markdown = """# DBS Bank

DBS is a Singapore bank.

## Snapshot

**Employees**
39,892 FTE
Jun 30, 2026

**Technology spend**
SGD 1.36B
2025 computerisation expenses

**AI/ML headcount**
Not disclosed (est.)

**Who owns AI**
Tan Su Shan, CEO

**Platform**
DBS-GPT

**Models**
US and Chinese models

**Reach**
70%+ of employees

**Use cases**
430+

## How they deploy

DBS builds its platforms in-house.
"""
    calls = []
    monkeypatch.setenv("TAVILY_API_KEY", "test-only")
    monkeypatch.setenv("EXA_API_KEY", "backup-test-only")

    def request(endpoint, *, headers, payload):
        assert headers["Authorization"] == "Bearer test-only"
        calls.append(endpoint)
        if endpoint.endswith("/search"):
            assert payload["include_domains"] == ["imagine.ai"]
            return {"data": {"results": [{"url": url, "title": "DBS Bank"}]}}
        assert payload["urls"] == [url]
        return {"data": {"results": [{"url": url, "raw_content": markdown}]}}

    monkeypatch.setattr(sources, "json_request", request)
    trace = {"input": {"name": "DBS", "domain": "dbs.com"}, "sources": []}
    profile = report.locate_profile(trace, Snapshots(False, tmp_path))
    metrics = report.snapshot_metrics(profile)
    assert len(metrics) == 8
    assert metrics[0]["value"] == "39,892 FTE"
    assert metrics[2]["value"] == "Not disclosed"
    assert metrics[2]["badge"] == ""
    assert metrics[-1]["value"] == "430+"
    assert report.profile_excerpts(profile)["deploy"][0]["claim"] == "DBS builds its platforms in-house."
    assert calls == ["https://api.tavily.com/search", "https://api.tavily.com/extract"]
    assert trace["sources"][0]["type"] == "tavily_imagine_search"


def test_exa_is_used_only_after_tavily_has_no_results(tmp_path, monkeypatch):
    from agent import sources

    monkeypatch.setenv("TAVILY_API_KEY", "test-only")
    monkeypatch.setenv("EXA_API_KEY", "backup-test-only")
    monkeypatch.setenv("SERPAPI_API_KEY", "unused-key")
    monkeypatch.setenv("ACCOUNT_SEARCH_PROVIDER", "serpapi")
    calls = []

    def request(endpoint, **kwargs):
        calls.append(endpoint)
        if endpoint == "https://api.tavily.com/search":
            return {"data": {"results": []}}
        assert endpoint == "https://api.exa.ai/search"
        return {"data": {"results": [{"url": "https://dbs.com", "title": "DBS"}]}}

    monkeypatch.setattr(sources, "json_request", request)
    provider = sources.ResearchSearch(Snapshots(False, tmp_path), sources.Spend(1))
    assert provider.search("DBS")["results"][0]["url"] == "https://dbs.com"
    assert calls == ["https://api.tavily.com/search", "https://api.exa.ai/search"]
    monkeypatch.delenv("EXA_API_KEY")
    monkeypatch.setattr(sources, "_live_keys", lambda *names: {name: None if name == "EXA_API_KEY" else "test-only"
                                                              for name in names})
    assert provider.search("DBS")["results"] == []
    assert calls[-1] == "https://api.tavily.com/search"


def test_markdown_outline_preserves_hierarchy_original_links_and_inference():
    url = "https://imagine.ai/research/acme"
    profile = report.parse_profile("""
# Acme
## AI Org Map
### Reporting lines

- **Chief Executive Officer** — [Sam Test](https://www.linkedin.com/in/sam-test/)
  - **Group Technology** — [Rae Test](https://www.linkedin.com/in/rae-test/)
    Applications and infrastructure.
  - **Group Chief Operating Officer** — Finn Test
    - **Transformation & Data** — [Kim Test](https://www.linkedin.com/in/kim-test/)
      Placement inferred from the COO's remit.

### Executive sponsors
- [Sam Test](https://www.linkedin.com/in/sam-test/) — Leads AI strategy.
### Data, transformation and analytics
- [Kim Test](https://www.linkedin.com/in/kim-test/) — Runs the data organisation.

## Sources
- [Official annual report](https://acme.example/annual)
""", url)
    root, = profile["reporting_lines"]
    assert root["person"] == "Sam Test"
    assert root["children"][0]["person"] == "Rae Test"
    data = root["children"][1]["children"][0]
    assert data["role"] == "Transformation & Data"
    assert data["inferred"]
    assert data["url"] == "https://www.linkedin.com/in/kim-test/"
    assert [row["title"] for row in profile["org_groups"]] == ["Executive sponsors", "Data, transformation and analytics"]
    assert profile["original_sources"] == [{"label": "Official annual report", "url": "https://acme.example/annual"}]


def test_short_report_excerpt_keeps_complete_prose():
    sentence = "The technology team owns a shared data platform."
    assert report.short_excerpt(sentence + " " + ("More details follow in another sentence. " * 12), 65) == sentence
    assert report.short_excerpt("This is a long complete sentence without an early stop.", 20).endswith("stop.")


def test_html_outline_preserves_reporting_children_roles_and_reference_links():
    page = """
      <main><section id="org">
        <div><h3>Reporting lines</h3><ul><li><div><p>CEO</p><p>Sam Test</p></div>
          <ul><li><div><p>Group Technology</p><p><a href="https://www.linkedin.com/in/rae-test/">Rae Test</a>, CIO</p>
            <p>Oversees applications and infrastructure.</p></div></li></ul>
        </li></ul></div>
        <div data-slot="card">
          <div data-slot="card-title">Group Technology</div>
          <div data-slot="card-content"><ul><li><span>Rae Test</span><p>Chief Information Officer</p></li></ul></div>
        </div>
      </section><section id="leadership">
        <div data-slot="card"><h4>Sam Test</h4><p>Chief Executive Officer</p><p>Sets the AI strategy.</p></div>
      </section><section id="sources"><a href="https://acme.example/annual">Official annual report</a></section></main>
    """
    data = report.parse_profile(page, "https://imagine.ai/research/acme")
    child, = data["reporting_lines"][0]["children"]
    assert child["person"] == "Rae Test, CIO"
    assert child["url"] == "https://www.linkedin.com/in/rae-test/"
    assert child["detail"] == "Oversees applications and infrastructure."
    assert data["org_groups"][0]["people"][0]["detail"] == "Chief Information Officer"
    assert data["leadership_people"][0]["role"] == "Chief Executive Officer"
    assert data["original_sources"][0]["url"] == "https://acme.example/annual"


@pytest.mark.parametrize("reply", [{"reason": "HTTP 429"}, {
    "data": {"choices": [{"message": {"content": '{"cut":'}, "finish_reason": "stop"}],
             "usage": {"prompt_tokens": 5, "completion_tokens": 5}},
}])
def test_gemini_backup_is_reused_for_report_after_openrouter_failure(tmp_path, monkeypatch, reply):
    from agent import model, sources

    monkeypatch.setenv("GEMINI_API_KEY", "backup-test-only")
    monkeypatch.setenv("OPENROUTER_API_KEY", "router-test-only")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.test/v1")
    calls = []

    def request(url, *, headers, payload):
        calls.append((url, payload["model"]))
        if url == model.OPENROUTER_URL:
            assert headers["Authorization"] == "Bearer router-test-only"
            return reply
        assert url == model.GEMINI_FALLBACK_URL
        assert headers["Authorization"] == "Bearer backup-test-only"
        return {"data": {"choices": [{"message": {"content": '{"ok":true}'}}],
                         "usage": {"prompt_tokens": 5, "completion_tokens": 5}}}

    monkeypatch.setattr(model, "json_request", request)
    monkeypatch.setattr(report, "json_request", request)
    snapshots = sources.Snapshots(False, tmp_path)

    with model.model_fallback_scope():
        state = model.FALLBACK.get()
        state.report_spend = sources.Spend(1)
        assert model.model_json(snapshots, sources.Spend(1), model.free_model(), "first", {}) == {"ok": True}
        assert report.free_json(snapshots, "router-test-only", model.free_model(), "report", {}) == {"ok": True}
        assert state.used and state.report_spend.cost > 0

    router_attempts = 2 if "data" in reply else 1
    assert calls == [(model.OPENROUTER_URL, "openrouter/free")] * router_attempts + [
        (model.GEMINI_FALLBACK_URL, model.GEMINI_FALLBACK_MODEL),
    ] * 2
    assert not model.using_gemini_fallback()


def test_ex_employee_profile_blocks_official_fallback():
    from agent.report_people import current_profiles, matched_profile, name_key
    url = "https://www.linkedin.com/in/example"
    person = {"name": "Ishan Agrawal", "title": "AI", "employer": "Airwallex", "url": url}
    for snippet in ("ex-AI at Airwallex", "Past experience: AI at Airwallex",
                    "AI at Airwallex 2021–2024"):
        matches = current_profiles([{**person, "snippet": snippet}], {url: None})
        assert name_key(person["name"]) in matches
        assert not matched_profile(person, matches, {"airwallex"})


@pytest.mark.parametrize("risk_sponsor_found", [False, True])
def test_missing_technology_lead_recovers_leader_from_cited_company_article(monkeypatch, risk_sponsor_found):
    from types import SimpleNamespace

    from agent import contact_research, report_people
    from agent.sources import Spend

    blog = "https://careers.acme.example/blog/engineering-teams"
    other = "https://another.example/blog/engineering-teams"
    trace = {
        "input": {"name": "Acme", "domain": "acme.example"}, "contacts": [], "sources": [],
        "research_date": "2026-12-01", "versions": {"model": "model"},
        "ai_overview": {"sections": {"leadership": [
            {"url": blog, "claim": "Maya Chen leads platform engineering.", "event_date": "2026-10-01"},
            {"url": other, "claim": "Pat Lee leads engineering.", "event_date": "2026-10-01"},
        ]}},
    }
    fetched = []

    def fetch(url, domain):
        fetched.append(url)
        return {"status": "ok", "url": url, "text": "Acme Head of Platform Engineering Maya Chen leads the team."}

    def extract(snapshots, spend, model, prompt, inputs):
        assert "Head of Enterprise Technologies" in prompt
        return {"contacts": [
            {"name": "Maya Chen", "title": "Head of Platform Engineering", "source_url": blog},
            {"name": "Pat Lee", "title": "Head of Platform Engineering", "source_url": blog},
        ]}

    monkeypatch.setattr(contact_research, "model_json", extract)
    if risk_sponsor_found:
        sponsor = {"name": "Kai Chief", "title": "Chief Risk Officer", "url": "https://acme.example/leadership",
                   "type": "leader", "quote": "Kai Chief is Chief Risk Officer."}
        monkeypatch.setattr(report_people, "search_people_and_jobs",
                            lambda *a: ({"results": [sponsor]}, {sponsor["url"]}, ""))
    else:
        monkeypatch.setattr(report_people, "web_search_request", lambda *a, **kw: ({}, "Request failed or timed out"))
    monkeypatch.setattr(report_people, "check_reported_departures", lambda *a: set())
    monkeypatch.setattr(report_people, "find_open_jobs", lambda *a: [])
    monkeypatch.setattr(report_people, "indexed_current_roles", lambda *a: {})
    site = SimpleNamespace(fetch=fetch, search=None, snapshots=None)

    report_people.enrich_people_and_jobs(trace, site, {"TAVILY_API_KEY": "mock", "OPENAI_API_KEY": "mock"}, Spend(1), "Acme")

    assert fetched == [blog]
    contact = next(row for row in trace["contacts"] if row["name"] == "Maya Chen")
    assert contact["name"] == "Maya Chen" and contact["role_source"] == blog
    assert contact["linkedin_check_inconclusive"]
    if risk_sponsor_found:
        assert any(row["name"] == "Kai Chief" for row in trace["contacts"])
    else:
        assert trace["ai_overview"]["contact_verification_error"] == "Request failed or timed out"

def test_indexed_roles_require_a_named_personal_profile_and_current_experience(monkeypatch):
    from agent import report_people

    url = "https://www.linkedin.com/in/lee-example"
    results = [
        {"title": "Lee Example - Acme", "url": url, "text":
            "## Experience\n- Chief of Staff - Technology at Acme (Dec 2021 to present)\n"
            "- Engineering Director at Acme (2019 to 2021)"},
        {"title": "Lee Other - Acme", "url": url, "text": "CTO at Acme (2020 to present)"},
    ]
    monkeypatch.setattr(report_people.ResearchSearch, "indexed_people", lambda *a: {"results": results})
    assert report_people.indexed_current_roles(None, "Acme", ["Lee Example"]) == {
        "lee example": [{"title": "Chief of Staff - Technology", "employer": "Acme", "url": url, "past": False}]}


def test_prior_names_are_scoped_to_confirmed_roles_at_same_account(monkeypatch):
    from agent import report_people, run

    def record(domain, name):
        return ({"run_id": name, "mode": "live", "domain": domain},
                {"contacts": [{"name": name, "role_status": "confirmed", "centre": "engineering_platform",
                               "role_source": f"https://{domain}/leadership"}]})

    records = [record("other.example", "Other Person"), record("acme.example", "Lee Example")]
    monkeypatch.setattr(run, "iter_run_records", lambda: iter(records))
    trace = {"run_id": "new", "input": {"domain": "acme.example"}}
    assert report_people.prior_contact_names(trace, []) == ["Lee Example"]
    assert report_people.prior_contact_names(trace, [{"name": "Lee Example"}]) == []


def test_indexed_profile_accepts_named_current_headline(monkeypatch):
    from agent import report_people

    url = "https://sg.linkedin.com/in/lee-example"
    hits = [{"title": "Lee Example – Head of Platform at Acme | LinkedIn", "url": url, "text": ""}]
    monkeypatch.setattr(report_people.ResearchSearch, "indexed_people", lambda *args: {"results": hits})
    profiles = report_people.indexed_current_roles(None, "Acme", ["Lee Example"])
    assert report_people.matched_profile({"name": "Lee Example", "title": "Head of Platform"}, profiles,
                                         {"acme"}) == "https://www.linkedin.com/in/lee-example"


def test_reporting_card_lint_rejects_dbs_prose_and_metrics_before_publication():
    from agent.imagine_leadership import lint_profile_outline

    valid = {"person": "Soh Kian Tiong", "role": "Risk Management"}
    metric = {"person": "Employees given the agentic credit memo tool", "role": "1,500 managers"}
    narrative = {"name": "DBS publishes its committee. Sameer Gupta", "role": "Group Human Resources"}
    linked = {"name": "Eugene Huang", "detail": "See https://example.org for details"}
    outline = {"reporting_lines": [{"person": "Derrick Goh", "role": "Group COO", "children": [
        {**metric, "children": [valid]}]}], "leadership_people": [narrative, valid],
        "org_groups": [{"people": [linked, valid]}]}
    outline = lint_profile_outline(outline)
    assert [row["person"] for row in outline["reporting_lines"]] == ["Derrick Goh", "Soh Kian Tiong"]
    assert not outline["reporting_lines"][0]["children"]
    assert outline["leadership_people"] == outline["org_groups"][0]["people"] == [valid]

@pytest.mark.parametrize("company", ["DBS", "Example Bank"])
@pytest.mark.parametrize("html", [True, False])
def test_imagine_person_rule_applies_at_import_and_to_cached_contact_seeds(company, html):
    from agent.report_people import leadership_seeds

    if html:
        source = f'<main><h1>{company}</h1><section id="org"><h3>Reporting lines</h3><ul>' + (
            '<li><div><p>Operations</p><p>Employees given the tool</p></div></li>'
            '<li><div><p>Head of Data</p><p>Rae Tan</p></div></li></ul></section></main>')
    else:
        source = f"# {company}\n## AI Org Map\n### Reporting lines\n- Operations — Employees given the tool\n- Head of Data — Rae Tan"
    profile = report.parse_profile(source, "https://imagine.ai/research/example")
    assert [row["person"] for row in profile["reporting_lines"]] == ["Rae Tan"]
    profile["leadership_people"].append({"name": "Employees given the tool", "role": "Operations"})
    assert [row["name"] for row in leadership_seeds(profile)] == ["Rae Tan"]


def test_reported_contacts_available_for_drafts_on_saved_run(tmp_path, monkeypatch):
    import json
    from agent import run
    from agent.contacts import contact_summary
    from agent.report_people import include_reported_contacts

    monkeypatch.setattr(run, "ROOT", tmp_path)
    path = run.trace_path("saved")
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"mode": "live", "contacts": [], "ai_overview": {
        "imagine_url": "https://imagine.ai/research/example",
        "excluded_profile_names": ["former employee"],
        "reporting_lines": [{"person": "Eugene Huang, Group CIO", "role": "Technology"},
                            {"person": "Rae Tan", "role": "Regional Operations"},
                            {"person": "Former Employee", "role": "CTO"}]}}))
    trace = run.load_trace("saved")
    include_reported_contacts(trace)
    groups = contact_summary(trace)["buying_centres"]
    people = [row for rows in groups.values() for row in rows]
    assert sorted(row["name"] for row in people) == ["Eugene Huang", "Rae Tan"]
    assert all(row["role_status"] == "predicted" and not row["include_in_plan"] for row in people)


def test_account_roster_survives_misses_title_changes_and_departures(monkeypatch):
    from copy import deepcopy
    from agent import report_people, run

    domain = "acme.example"
    link = "https://www.linkedin.com/in/lee-example"
    contact = {"id": "c_lee", "name": "Lee Example", "title": "Engineering Director", "centre": "engineering_platform",
               "role_status": "confirmed", "rank": 1, "linkedin_url": link, "role_source": link}
    prior = {"contacts": [contact], "research_date": "2026-11-30", "research_execution": {"state": "complete"}}
    records = [({"run_id": "first", "domain": domain, "mode": "live"}, prior)]
    monkeypatch.setattr(run, "iter_run_records", lambda: iter(records))
    empty = {"run_id": "new", "mode": "live", "input": {"domain": domain}, "contacts": []}
    profile = {"url": link, "title": "Chief Technology Officer", "employer": "Acme", "past": False}

    missed = deepcopy(empty)
    report_people.reconcile_contact_history(missed)
    assert missed["contacts"][0]["id"] == "c_lee"
    assert missed["contacts"][0]["last_seen_role_date"] == "2026-11-30"

    changed = deepcopy(empty)
    report_people.reconcile_contact_history(changed, {"lee example": [profile]}, {"acme"})
    assert changed["contacts"][0]["id"] == "c_lee"
    assert changed["contacts"][0]["title"] == "Chief Technology Officer"

    left = deepcopy(empty)
    report_people.reconcile_contact_history(left, {"lee example": [{**profile, "employer": "Other"}]}, {"acme"})
    assert left["contacts"] == []
    records.insert(0, ({"run_id": "departure", "domain": domain, "mode": "live"},
                       {**left, "research_execution": {"state": "complete"}}))
    later = deepcopy(empty)
    report_people.reconcile_contact_history(later)
    assert later["contacts"] == []


def test_legacy_departure_uses_only_the_matched_public_bio(monkeypatch):
    from agent import report_people

    url = "https://x.com/former_employee"
    monkeypatch.setattr(report_people.Snapshots, "read_source", lambda *_: {"results": [
        {"url": url, "title": "Lee Example (@former_employee)"},
        {"url": "https://x.com/other", "title": "Alex Example (@other)"},
    ]})
    assert report_people.legacy_departure_names({"sources": [
        {"type": "former_contact_bio", "url": url, "snapshot": "example"},
    ]}) == {"lee example"}


def test_official_ai_fallback_keeps_company_evidence_out_of_internal_use_cases():
    from types import SimpleNamespace
    from agent.research_overview import official_ai_findings
    url = "https://help.figma.com/features"
    claim = "Figma sends data from this AI feature to its model provider for processing."
    search = SimpleNamespace(search=lambda *a, **kw: {"results": [
        {"url": path, "text": claim} for path in (url, "https://figma.com/community/plugin", "https://other.com/page")
    ]})
    trace = {"input": {"domain": "figma.com"}, "sources": []}
    rows = official_ai_findings(trace, search, "Figma")
    assert [(r["url"], r["claim"]) for r in rows] == [(url, claim)]
    assert trace["sources"][0]["url"] == url


def test_ai_retry_recovers_without_rebuilding_contacts_or_summary(monkeypatch):
    from agent import research_overview as report

    row = {"url": "https://figma.com/ai", "claim": "Figma documents its AI features."}
    saved = {"sections": {"deploy": [row], "org": [{"claim": "Saved organisation detail."}]}, "status": "Timed out"}
    trace = {"mode": "live", "input": {"name": "Figma", "domain": "figma.com"}, "ai_overview": saved}
    monkeypatch.setattr(report, "_live_keys", lambda *names: {"TAVILY_API_KEY": "test"})
    monkeypatch.setattr(report, "live_model", lambda keys: "test")
    monkeypatch.setattr(report, "official_ai_findings", lambda *args: [row])
    report.research_report_sections(trace, spend=report.Spend(1), only="ai_overview")
    assert report.section_state(trace, "ai_overview") == "ready"
    assert saved["sections"]["deploy"] == [row]
    assert saved["sections"]["org"] == [{"claim": "Saved organisation detail."}]
