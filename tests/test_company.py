import json
import shutil
from http.client import HTTPConnection
from urllib.parse import urlsplit

import pytest

from agent import cli, company, model, sources
from agent.config import ROOT


@pytest.mark.parametrize("operation", ["company-http", "model"])
def test_missing_source_or_model_snapshot_is_an_error(monkeypatch, tmp_path, capsys, operation):
    from agent import run

    shutil.copytree(ROOT / "tests/fixtures/offline-replay", tmp_path / "snapshots")
    shutil.rmtree(tmp_path / "snapshots" / operation)
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(company, "Snapshots", lambda offline: sources.Snapshots(offline, tmp_path))
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Unexpected network request"))
    assert cli.main(["run", "uob.com.sg", "--offline"]) == 1
    assert f"Missing offline snapshot for {operation}:" in capsys.readouterr().err


def test_first_party_is_read_before_discovery_and_linkedin_is_not_fetched(fixture_page_transport, tmp_path, monkeypatch):
    called = []

    def request(url, *, headers=None, payload=None, public_only=False):
        called.append((url, payload))
        if url.endswith("robots.txt"):
            return 200, {}, b"User-agent: *\nDisallow: /*private*\n"
        if url == "https://api.exa.ai/search":
            return 200, {}, json.dumps({"results": [
                {"url": "https://www.linkedin.com/company/acme"},
                {"url": "https://acme.example/newsroom/private-report"},
                {"url": "https://third-party.example/news"},
            ], "costDollars": {"total": 0.006}}).encode()
        if url == "https://api.exa.ai/contents":
            return 200, {}, b'{"results": [{"url": "https://third-party.example/news", "text": "News"}]}'
        return 200, {}, b"<p>Company</p>"

    monkeypatch.setenv("EXA_API_KEY", "test-only")
    monkeypatch.setattr(sources, "request", request)
    monkeypatch.setattr(sources.time, "sleep", lambda _: None)
    snapshots = sources.Snapshots(False, tmp_path)
    spend = sources.Spend(1.0)
    rows, pages, publication_dates, detail_facts = company.collect_company_sources("acme.example", snapshots, sources.Exa(snapshots, spend), None)
    urls = [url for url, _ in called]
    assert urls[:4] == ["https://acme.example/robots.txt", "https://acme.example/newsroom",
                        "https://acme.example/investor-relations", "https://acme.example/"]
    assert urls[4:] == ["https://api.exa.ai/search", "https://api.exa.ai/search", "https://api.exa.ai/contents"]
    assert called[5][1]["includeDomains"] == [
        "acme.example", "reuters.com", "techcrunch.com", "techinasia.com", "businesstimes.com.sg",
    ]
    assert called[-1][1]["urls"] == ["https://third-party.example/news"]
    assert called[-1][1]["livecrawl"] == "never"
    assert any(row["status"] == "blocked" and "robots.txt" in row["reason"] for row in rows)
    assert "https://third-party.example/news" in pages
    assert not publication_dates
    assert detail_facts == []
    assert spend.cost == pytest.approx(0.013)


def test_sec_filings_are_fetched_through_exa_and_recorded_as_edgar(tmp_path, monkeypatch):
    called = []

    def request(url, *, headers=None, payload=None, public_only=False):
        called.append((url, payload))
        if url.endswith("robots.txt"):
            return 200, {}, b"User-agent: *\n"
        if url == "https://api.exa.ai/search":
            return 200, {}, json.dumps({"results": [
                {"url": "https://www.sec.gov/Archives/edgar/data/0000000/sample-10k.htm"},
            ], "costDollars": {"total": 0.006}}).encode()
        if url == "https://api.exa.ai/contents":
            return 200, {}, json.dumps({"results": [
                {"url": "https://www.sec.gov/Archives/edgar/data/0000000/sample-10k.htm",
                 "text": "Annual report filing text", "publishedDate": "2026-02-01"},
            ], "costDollars": {"total": 0.001}}).encode()
        return 200, {}, b"<p>Company</p>"

    monkeypatch.setenv("EXA_API_KEY", "test-only")
    monkeypatch.setattr(sources, "request", request)
    monkeypatch.setattr(sources.time, "sleep", lambda _: None)
    snapshots = sources.Snapshots(False, tmp_path)
    spend = sources.Spend(1.0)
    rows, pages, publication_dates, detail_facts = company.collect_company_sources("acme.example", snapshots, sources.Exa(snapshots, spend), None)
    filing = next(row for row in rows if row.get("url", "").startswith("https://www.sec.gov/"))
    assert filing["type"] == "edgar"
    assert filing["status"] == "ok"
    assert "https://www.sec.gov/Archives/edgar/data/0000000/sample-10k.htm" in pages
    # no direct sec.gov fetch: every network call is first-party or the Exa API
    assert all("sec.gov" not in url or "api.exa.ai" in url for url, _ in called)
    assert publication_dates["https://www.sec.gov/Archives/edgar/data/0000000/sample-10k.htm"] == "2026-02-01"


def test_model_requests_temperature_zero_and_caches_redacted_inputs(tmp_path, monkeypatch):
    requests = []

    def request(url, *, headers, payload):
        assert url == model.OPENROUTER_URL
        requests.append(payload)
        return {"data": {
            "choices": [{"message": {"content": '{"facts": [{"quote": "Private +65 8123 4567"}]}'}}],
            "usage": {"prompt_tokens": 50, "completion_tokens": 20},
        }}

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-only")
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.setattr(model, "json_request", request)
    snapshots = sources.Snapshots(False, tmp_path)
    args = (model.DEFAULT_MODEL, "fixed prompt", {"text": "2026-11-28 email person@example.test"})
    spend = sources.Spend(1.0)
    assert model.model_json(snapshots, spend, *args) == {"facts": [{"quote": "Private [redacted]"}]}
    assert spend.tokens_in == 50 and spend.tokens_out == 20
    assert requests[0]["temperature"] == 0
    assert requests[0]["response_format"] == {"type": "json_object"}
    assert "2026-11-28" in requests[0]["messages"][1]["content"]
    assert "person@example.test" not in requests[0]["messages"][1]["content"]
    assert model.model_json(snapshots, sources.Spend(0), *args)
    monkeypatch.setenv("OPENAI_BASE_URL", "https://models.example/inference")
    monkeypatch.delenv("OPENROUTER_API_KEY")
    replay_spend = sources.Spend(0)
    assert model.model_json(sources.Snapshots(True, tmp_path), replay_spend, *args)
    assert (replay_spend.tokens_in, replay_spend.tokens_out, replay_spend.cost) == (0, 0, 0)
    assert len(requests) == 1
    assert "8123" not in next((tmp_path / "snapshots" / "model").glob("*.json")).read_text()


@pytest.mark.parametrize("model_id", ["openrouter/free", "example/test-model:free"])
def test_live_research_uses_openrouter_and_free_model(tmp_path, monkeypatch, model_id):
    monkeypatch.setenv("TAVILY_API_KEY", "test-only")
    monkeypatch.setenv("OPENROUTER_API_KEY", "provider-token")
    monkeypatch.setenv("ACCOUNT_REPORT_OPENROUTER_MODEL", model_id)
    monkeypatch.setenv("GEMINI_API_KEY", "unused-old-token")
    monkeypatch.setattr(company, "account_domain", lambda *args: ("acme.example", None))
    monkeypatch.setattr(company, "collect_company_sources", lambda *args, **kwargs: (
        [], {"https://acme.example/about": ("s1", "Example company")}, {}, [],
    ))
    monkeypatch.setattr(company, "collect_recent_news", lambda *args: ([], []))
    monkeypatch.setattr(company, "enrich_missing_company_fields", lambda *args: None)

    def request(url, *, headers, payload):
        assert url == model.OPENROUTER_URL
        assert headers["Authorization"] == "Bearer provider-token"
        assert payload["model"] == model_id
        assert payload["temperature"] == 0
        assert payload["response_format"] == {"type": "json_schema", "json_schema": model.FACTS_SCHEMA}
        return {"data": {
            "choices": [{"message": {"content": '{"facts": []}'}}],
            "usage": {"prompt_tokens": 500, "completion_tokens": 100},
        }}

    monkeypatch.setattr(model, "json_request", request)
    trace = {"mode": "live", "input": {"name": "Acme"}, "versions": {}}
    company.research_company(trace, {"model": "gpt-4o-mini", "max_spend": 1}, root=tmp_path)
    assert trace["versions"]["model"] == model_id
    assert trace["totals"] == {"tokens_in": 500, "tokens_out": 100, "cost_usd": 0}


@pytest.mark.parametrize("model_id", ["provider/paid", "invalid", "gemini-3.1-flash-lite"])
def test_live_model_rejects_paid_override_before_sending_data(tmp_path, monkeypatch, model_id):
    monkeypatch.setenv("ACCOUNT_REPORT_OPENROUTER_MODEL", model_id)
    monkeypatch.setattr(model, "json_request", lambda *a, **kw: pytest.fail("Unexpected model request"))
    with pytest.raises(sources.ResearchError, match="ending in :free"):
        model.model_json(sources.Snapshots(False, tmp_path), sources.Spend(1), model.DEFAULT_MODEL, "prompt", {})


def test_model_json_schema_and_offline_non_default_model_replay(tmp_path, monkeypatch):
    schema = {
        "name": "contacts_response",
        "schema": {
            "type": "object",
            "properties": {"contacts": {"type": "array", "items": {"type": "object"}}},
            "required": ["contacts"],
        },
    }
    captured = []

    def request(url, *, headers, payload):
        captured.append(payload)
        return {"data": {
            "choices": [{"message": {"content": '{"contacts": []}'}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 20, "completion_tokens": 5},
        }}

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-only")
    monkeypatch.setattr(model, "json_request", request)
    args = ("fixed prompt", {"account": "example.com"})
    live_out = model.model_json(
        sources.Snapshots(False, tmp_path), sources.Spend(1), "gemini-3.1-flash-lite", *args, schema=schema,
    )
    assert live_out == {"contacts": []}
    assert captured[0]["response_format"] == {"type": "json_schema", "json_schema": schema}

    monkeypatch.delenv("OPENROUTER_API_KEY")
    offline_out = model.model_json(
        sources.Snapshots(True, tmp_path), sources.Spend(1), model.DEFAULT_MODEL, *args, schema=schema,
    )
    assert offline_out == {"contacts": []}
    assert len(captured) == 1
    with pytest.raises(sources.MissingSnapshot):
        model.model_json(sources.Snapshots(True, tmp_path), sources.Spend(1), model.DEFAULT_MODEL, "uncached", {})


@pytest.mark.parametrize(("failures", "attempts", "succeeds"), [
    (["HTTP 503"], 2, True),
    (["Request failed or timed out"], 2, True),
    (["HTTP 503", "HTTP 503"], 2, False),
    (["HTTP 401"], 1, False),
    (["HTTP 429"], 1, False),
])
def test_model_retries_transient_server_failure_only_once(tmp_path, monkeypatch, failures, attempts, succeeds):
    replies = iter([{"reason": reason} for reason in failures] + [{"data": {
        "choices": [{"message": {"content": "{}"}}],
        "usage": {"prompt_tokens": 40, "completion_tokens": 10},
    }}])
    requests = []

    def request(url, *, headers, payload):
        requests.append(payload)
        return next(replies)

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-only")
    monkeypatch.setattr(model, "json_request", request)
    monkeypatch.setattr(model.time, "sleep", lambda _: None)
    snapshots = sources.Snapshots(False, tmp_path)
    spend = sources.Spend(1)
    args = ("gemini-3.1-flash-lite", "draft prompt", {"slots": []})
    if succeeds:
        assert model.model_json(snapshots, spend, *args) == {}
        assert spend.tokens_in == 40 and spend.tokens_out == 10
        assert len(list((tmp_path / "snapshots" / "model").glob("*.json"))) == 1
    else:
        with pytest.raises(sources.ResearchError, match=failures[-1]):
            model.model_json(snapshots, spend, *args)
        assert not list((tmp_path / "snapshots" / "model").glob("*.json"))
    assert requests == [requests[0]] * attempts


def test_unsourced_or_misquoted_facts_are_dropped(monkeypatch):
    url = "https://company.example/ir"
    supported = {"section": "pressure", "source_url": url, "event_date": "2026-09-03",
                 "quote": "The core migration began."}
    monkeypatch.setattr(company, "model_json", lambda *args: {"facts": [
        supported, supported, {**supported, "event_date": None},
        {**supported, "event_date": "2025-09-03"}, {**supported, "source_url": "https://wrong.example/ir"},
        {**supported, "quote": "The migration saved millions."},
    ]})
    facts = company.extract_company_facts(
        "company.example", {url: ("s1", "3 September 2026 — The core migration began.")},
        None, None, model.DEFAULT_MODEL,
    )
    assert len(facts) == 1 and facts[0]["source"] == "s1"
    assert facts[0]["claim"] == supported["quote"]


@pytest.mark.parametrize(("quote", "text", "expected"), [
    ("Acme finished its migration on 2024-06-08.", "Acme finished its migration on 2024-06-08.", ["2024-06-08"]),
    ("Acme finished its migration.", "Jun. 8, 2024 — Acme finished its migration.", ["2024-06-08"]),
    ("Acme migrated between 2024-04-05 and 2024-06-08.",
     "Acme migrated between 2024-04-05 and 2024-06-08.", []),
    ("In 2021 Acme finished its migration.", "In 2021 Acme finished its migration.", []),
])
def test_publication_date_cannot_override_explicit_event_dates(monkeypatch, quote, text, expected):
    url = "https://acme.example/ir"
    publication_date = "2026-11-20"
    monkeypatch.setattr(company, "model_json", lambda *args: {"facts": [{
        "section": "pressure", "source_url": url, "event_date": publication_date, "quote": quote,
    }]})
    facts = company.extract_company_facts(
        "acme.example", {url: ("s1", text)}, None, None, model.DEFAULT_MODEL,
        publication_dates={url: publication_date},
    )
    assert [fact["event_date"] for fact in facts] == expected


def test_account_details_require_dated_quotes_that_support_the_value(monkeypatch):
    url = "https://company.example/about"
    day = "2026-09-03"
    hq = {"section": "hq", "source_url": url, "event_date": day,
          "quote": "The company is headquartered in London.", "value": "London"}
    funding = {**hq, "section": "funding", "quote": "The company raised a Series B round.", "value": "Series B"}
    count = {**hq, "section": "employees", "quote": "The company has 1,200 employees.", "value": 1200}
    text = ("2026-09-03 — The company is headquartered in London. The company raised a Series B round. "
            "The company has 1,200 employees. It serves customers in Singapore.")
    monkeypatch.setattr(company, "model_json", lambda *args: {"facts": [
        hq, funding, count, {**hq, "quote": "It serves customers in Singapore.", "value": "Singapore"},
        {**hq, "value": "Paris"}, {**funding, "value": "Series C"}, {**funding, "event_date": None},
        {**funding, "source_url": "https://unfetched.example/"}, {**count, "value": 12000},
        {**count, "value": "1200"}, {**count, "quote": "The company has 1,200 software engineers."},
    ]})
    facts = company.extract_company_facts("company.example", {url: ("s1", text)}, None, None, model.DEFAULT_MODEL)
    assert {row["value"] for row in facts} == {"London", "Series B", 1200}
    assert len(facts) == 3
    trace = {"facts": facts, "sources": [{"id": "s1", "url": url}], "deal_size": {"band": "unknown"}}
    details = company.company_summary(trace)["account_details"]
    assert details["industry"] is None
    for key, expected in (("hq_location", hq), ("funding_stage", funding), ("employee_count", count)):
        assert details[key] == {"value": expected["value"], "claim": expected["quote"], "url": url, "event_date": day}


@pytest.mark.parametrize(("section", "value", "quote", "expected"), [
    ("employees", 400, "The retail division has 400 employees.", None),
    ("employees", 400, "The company has 400 employees in the retail division.", None),
    ("employees", 400, "The company has 400 full-time employees.", None),
    ("employees", 400, "The company has 1,200 employees. The retail division has 400 employees.", None),
    ("employees", 1200, "The company has 1,200 employees. The retail division has 400 employees.", 1200),
    ("employees", 1200, "ExampleCo has 1,200 employees.", 1200),
    ("hq", "Singapore", "We serve customers in Singapore and are headquartered in London.", None),
    ("hq", "London", "We serve customers in Singapore and are headquartered in London.", "London"),
    ("hq", "Singapore", "Our global headquarters are in London. Our regional headquarters are in Singapore.", None),
    ("hq", "Singapore", "Our retail division is headquartered in Singapore.", None),
    ("hq", "London", "Our global headquarters are in London. Our regional headquarters are in Singapore.", "London"),
])
def test_company_details_tie_values_to_the_company_wide_claim(section, value, quote, expected):
    assert company.account_detail_value(section, value, quote, account_name="ExampleCo") == expected


@pytest.mark.parametrize("separator", [" ", "\u00a0", "\u202f"])
def test_company_headcount_accepts_space_grouped_thousands(separator):
    quote = f"The company has 14{separator}200 employees."
    assert company.account_detail_value("employees", 14200, quote) == 14200
    assert company.account_detail_value("employees", 14, quote) is None


@pytest.mark.parametrize(("quote", "expected"), [
    ("We employ 8,500 people worldwide.", 8500),
    ("The company employs 8,500 people.", 8500),
    ("We employ 8,500 people in the retail division.", None),
    ("The retail division employs 8,500 people worldwide.", None),
])
def test_company_headcount_accepts_company_wide_employ_statements(quote, expected):
    assert company.account_detail_value("employees", 8500, quote) == expected


@pytest.mark.parametrize(("quote", "expected"), [
    ("As of December 31, 2025, we had 1,200 employees.", 1200),
    ("As of 2025-12-31, ExampleCo had 1,200 employees worldwide.", 1200),
    ("As of 31 December 2025, our retail division had 1,200 employees.", None),
    ("As of December 31, 2025, we had 1,200 employees in London.", None),
])
def test_company_headcount_accepts_dated_company_totals(quote, expected):
    assert company.account_detail_value("employees", 1200, quote, account_name="ExampleCo") == expected


@pytest.mark.parametrize("period", ["31 December 2025", "December 31, 2025"])
def test_financial_statement_headcount_uses_the_reporting_period(period):
    text = (f"Audited Financial Results for the Financial Year Ended {period}\n"
            "Employees (number) 31,224 32,071 (3)")
    assert company.financial_statement_headcount(text) == {
        "value": 31224,
        "quote": "Employees (number) 31,224",
        "event_date": "2025-12-31",
    }


@pytest.mark.parametrize("text", [
    "Annual Report 2025\nEmployees (number) 31,224",
    "Audited Financial Results for the Financial Year Ended 31 December 2025\nAbout 6,000 junior employees received a payout.",
])
def test_financial_statement_headcount_rejects_undated_or_subset_counts(text):
    assert company.financial_statement_headcount(text) is None


def test_financial_statement_business_extracts_services_and_legal_name():
    text = ("United Overseas Bank Limited Head Office\n"
            "Condensed Financial Statements For the Financial Year ended 31 December 2025\n"
            "Customers have access to a diverse range of products and services, including deposits, insurance, card, "
            "wealth management, investment and loan products which are available across the Group’s global branch network. "
            "In 2025, profit before tax declined.")
    assert company.financial_statement_business(text) == {
        "services": "deposits, insurance, card, wealth management, investment and loan products",
        "quote": "Customers have access to a diverse range of products and services, including deposits, insurance, card, "
                 "wealth management, investment and loan products which are available across the Group’s global branch network.",
        "company_name": "United Overseas Bank",
        "legal_name": "United Overseas Bank Limited",
        "event_date": "2025-12-31",
    }


def test_live_candidate_page_does_not_overwrite_research_snapshot(tmp_path, monkeypatch):
    domain = "uob.com.sg"
    url = f"https://{domain}/"
    row = {"name": "UOB", "domain": domain, "url": url}
    snapshots = sources.Snapshots(False, tmp_path)
    recorded = snapshots.call("company-http", (url, domain), lambda: {
        "status": "ok", "text": "Recorded UOB research page.", "url": url,
    })
    path = tmp_path / recorded["snapshot"]
    original = path.read_bytes()
    monkeypatch.setattr(sources.CompanySite, "_fetch", lambda *_: {
        "status": "ok", "text": "Copyright © United Overseas Bank Limited (UOB).", "url": url,
    })
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Unexpected network request"))

    assert company.candidate_page_name(row, "UOB", sources.CompanySite(snapshots))["display_name"] == (
        "United Overseas Bank Limited (UOB)"
    )
    assert path.read_bytes() == original


def test_live_known_parent_and_subsidiary_use_distinct_accounts(monkeypatch):
    from agent import core
    from agent.account_names import selected_identity

    monkeypatch.setattr(sources.ResearchSearch, "search", lambda *a, **kw: pytest.fail("Unexpected lookup"))
    group, bank = core.search_accounts("dbs")
    assert group["display_name"] == "DBS Group Holdings Ltd (DBS)"
    assert bank["display_name"] == "DBS Bank Ltd"
    assert group["domain"] == bank["domain"]
    assert selected_identity(bank["name"], bank["domain"])["account_key"] == bank["account_key"]
    assert core.search_accounts("DBS Bank Limited") == [bank]
    assert core.search_accounts("https://www.dbs.com/") == [group]
    assert core.search_accounts("uob")[0]["display_name"] == "United Overseas Bank Limited (UOB)"


def test_search_reuses_locally_verified_company_name(tmp_path, monkeypatch):
    from agent import core, run
    from agent.account_names import remember_identity

    monkeypatch.setattr(run, "ROOT", tmp_path)
    url = "https://example.com/about"
    identity = {"legal_name": "Example Systems Limited", "display_name": "Example Systems Limited",
                "legal_name_url": url}
    remember_identity(tmp_path, "Example", "example.com", identity)
    remember_identity(tmp_path, "Example", "other.test", identity)
    for query in ("example", "Example Systems Limited", "example.com"):
        [row] = core.search_accounts(query)
        assert row["display_name"] == identity["display_name"]
        assert row["domain"] == "example.com"


@pytest.mark.parametrize(("path", "title"), [
    ("/global", "Airwallex Global Payments and Financial Platform"),
    ("/en-uk/who-we-are", "Who We Are | Airwallex"),
])
def test_company_search_keeps_branded_regional_and_about_pages(monkeypatch, path, title):
    from agent import core

    url = f"https://www.airwallex.com{path}"
    monkeypatch.setattr(sources.ResearchSearch, "search", lambda *args, **kwargs: {"results": [
        {"title": title, "url": url},
        {"title": "Airwallex Plaza", "url": "https://airwallexplaza.com/"},
    ]})
    monkeypatch.setattr(sources.ResearchSite, "fetch", lambda *args, **kwargs: {"status": "blocked"})
    assert core.search_accounts("Airwallex") == [{"name": "Airwallex", "domain": "airwallex.com", "url": url}]


def test_live_search_falls_back_to_cited_homepages_after_empty_tavily(monkeypatch):
    from agent import core

    url = "https://www.fictionalco.example/global"
    unverified = "https://fictionalco-plaza.example/"
    searches = []

    def empty_search(site, query, **kwargs):
        searches.append(query)
        return {"status": "empty", "provider": "tavily", "results": []}

    def cited_search(key, spend, **kwargs):
        assert key == "test-openai-key"
        assert kwargs["inputs"] == {"company": "FictionalCo"}
        assert kwargs["max_calls"] == 2 and len(searches) == 2
        return {"status": "completed", "output": [
            {"type": "web_search_call", "action": {"sources": [{"url": url}]}},
            {"type": "message", "content": [{"type": "output_text", "text": json.dumps({"homepages": [
                {"title": "FictionalCo", "url": unverified},
                {"title": "FictionalCo Global Software Platform", "url": url},
            ]})}]},
        ]}, ""

    monkeypatch.setattr(company, "_live_keys", lambda *names: {"OPENAI_API_KEY": "test-openai-key"})
    monkeypatch.setattr(company, "web_search_request", cited_search)
    monkeypatch.setattr(sources.ResearchSearch, "search", empty_search)
    monkeypatch.setattr(sources.ResearchSite, "fetch", lambda *args, **kwargs: {"status": "blocked"})
    assert core.search_accounts("FictionalCo") == [
        {"name": "FictionalCo", "domain": "fictionalco.example", "url": url},
    ]


def test_targeted_enrichment_searches_only_missing_fields(tmp_path, monkeypatch):
    from types import SimpleNamespace

    url = "https://acme.example/results"
    queries = []

    def search(query, **options):
        queries.append(query)
        assert options == {"count": 3}
        return {"status": "ok", "results": [{"url": url, "publishedDate": "2026-02-15"}]}

    monkeypatch.setattr(sources.ResearchSite, "fetch", lambda *args: {
        "status": "ok", "text": "Acme reported full-year FY2025 revenue of USD 120 million.",
    })
    trace = {
        "input": {"name": "Acme", "domain": "acme.example"},
        "sources": [], "facts": [], "research_date": "2026-11-30",
        "company_brief": {"text": "Acme sells software.", "details": {
            "employee_count": {"value": 80},
            "industry": {"value": "Software", "url": "https://acme.example/about"},
            "hq_location": {"value": "London"}, "funding_stage": {"value": "Public"},
        }},
    }
    company.enrich_missing_company_fields(
        trace, {}, {}, sources.Snapshots(False, tmp_path), SimpleNamespace(search=search), sources.Spend(1), "test",
    )
    assert len(queries) == 1 and "full-year total revenue" in queries[0]
    assert trace["annual_revenue"]["value"] == 120_000_000
    assert trace["annual_revenue"]["url"] == url


def test_missing_industry_uses_a_cited_company_profile(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from agent import run

    url = "https://acme.example/about"
    quote = "Acme operates in the commercial insurance industry."
    _, trace = run.start_trace("Acme", domain="acme.example")
    trace["company_brief"] = {"text": "Acme serves businesses.", "details": {"employee_count": {"value": 80}}}
    trace["annual_revenue"] = {"value": 120_000_000, "currency": "USD", "period": "FY2025",
                               "url": url, "claim": "Annual revenue was USD 120 million."}

    def search(query, **options):
        if "industry sector" in query:
            assert options["include_domains"] == ["acme.example"]
            return {"status": "ok", "results": [{"url": "https://other.example/about"}, {"url": url}]}
        return {"status": "ok", "results": []}

    def fetch(_site, requested, _domain):
        assert requested == url
        return {"status": "ok", "url": url, "text": quote}

    monkeypatch.setattr(sources.ResearchSite, "fetch", fetch)
    monkeypatch.setattr(company, "model_json", lambda *args: {"facts": [{
        "source_url": url, "section": "industry", "quote": quote, "value": "commercial insurance",
    }]})
    company.enrich_missing_company_fields(
        trace, {}, {}, sources.Snapshots(False, tmp_path), SimpleNamespace(search=search), sources.Spend(1), "test",
    )
    industry = company.sourced_industry(trace)
    assert industry == {"value": "commercial insurance", "claim": quote, "url": url, "event_date": None}
    assert company.company_summary(trace)["account_details"]["industry"] == industry


@pytest.mark.parametrize("title", [
    "UOB | Careers at United Overseas Bank Limited",
    "Careers at United Overseas Bank Limited (UOB)",
])
def test_live_candidate_rejects_prefixed_legal_name_in_title(fixture_page_transport, title, tmp_path, monkeypatch):
    url = "https://uob.com.sg/careers"
    exa = sources.Exa(sources.Snapshots(False, tmp_path), sources.Spend(1))
    monkeypatch.setattr(exa, "search", lambda *a, **kw: {"results": [{"title": title, "url": url}]})
    monkeypatch.setattr(sources.CompanySite, "_fetch", lambda *_: {
        "status": "ok", "text": "Copyright © United Overseas Bank Limited (UOB).", "url": url,
    })
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Unexpected network request"))

    rows, _ = company.search_company_candidates("UOB", exa)
    assert rows[0]["display_name"] == "United Overseas Bank Limited (UOB)"


@pytest.mark.parametrize("title", ["About DBS Bank Ltd (DBS)", "DBS (Discover DBS Bank Ltd)"])
def test_candidate_uses_result_text_over_title_with_words_before_brand(title, tmp_path, monkeypatch):
    url = "https://dbs.com/about"
    exa = sources.Exa(sources.Snapshots(False, tmp_path), sources.Spend(1))
    monkeypatch.setattr(exa, "search", lambda *a, **kw: {"results": [
        {"title": title, "url": url, "text": "DBS Bank Ltd (DBS) is headquartered in Singapore."},
    ]})
    monkeypatch.setattr(sources.CompanySite, "_fetch", lambda *_: pytest.fail("The result already contains the legal name"))
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Unexpected network request"))

    rows, _ = company.search_company_candidates("DBS", exa)
    assert rows[0]["display_name"] == "DBS Bank Ltd (DBS)"


@pytest.mark.parametrize("title", ["DBS (DBS Bank Ltd) | Home", "DBS Bank Ltd (DBS) | Home"])
def test_result_title_accepts_explicit_abbreviation_matching_alias(title):
    fields = company.sourced_legal_name(title, ("DBS", "dbs"), "https://dbs.com/", title=True)
    assert fields["display_name"] == "DBS Bank Ltd (DBS)"


def test_result_title_skips_unrelated_initials_and_considers_later_segment():
    title = "International Business Machines Corporation (IBM) | United Overseas Bank Limited (UOB)"
    fields = company.sourced_legal_name(title, ("UOB", "uob"), "https://uob.com.sg/", title=True)
    assert fields["display_name"] == "United Overseas Bank Limited (UOB)"


@pytest.mark.parametrize(("title", "domain", "expected"), [
    ("United Overseas Bank Limited", "uob.com.sg", "United Overseas Bank Limited (UOB)"),
    ("UOB Asset Management Ltd", "uobam.com.sg", "UOB Asset Management Ltd"),
])
def test_result_title_matches_domain_stem_without_explicit_abbreviation(title, domain, expected):
    fields = company.sourced_legal_name(title, ("Singapore banks", domain.split(".")[0]), f"https://{domain}/", title=True)
    assert fields["display_name"] == expected


@pytest.mark.parametrize("title", [
    "Careers at DBS Bank Ltd (DBS)",
    "Careers at Development Bank of Singapore Ltd (DBS)",
])
def test_title_requires_name_anchor_even_with_explicit_abbreviation(title):
    assert company.sourced_legal_name(title, ("DBS", "dbs"), "https://dbs.com/", title=True) == {}


@pytest.mark.parametrize("query", ["HSBC", "Hongkong and Shanghai Banking Corporation"])
def test_result_title_preserves_leading_article_in_legal_name(query):
    legal = "The Hongkong and Shanghai Banking Corporation Limited"
    fields = company.sourced_legal_name(f"{legal} (HSBC)", (query, "hsbc"), "https://hsbc.com/", title=True)
    assert fields["legal_name"] == legal
    assert fields["display_name"] == f"{legal} (HSBC)"


@pytest.mark.parametrize("title", [
    "UOB Asset Management Ltd",
    "UOB ASSET MANAGEMENT LTD",
    "uob asset management ltd",
])
def test_legal_title_matches_brand_domain_regardless_of_case(title):
    fields = company.sourced_legal_name(title, ("UOB", "uobam"), "https://uobam.com.sg/", title=True)
    assert fields["legal_name"] == title
    assert fields["display_name"] == title


def test_live_candidate_search_survives_a_non_ascii_page_url(tmp_path, monkeypatch):
    bad_url = "https://uob.com.sg/关于"
    good_url = "https://uobgroup.com/"
    exa = sources.Exa(sources.Snapshots(False, tmp_path), sources.Spend(1))
    monkeypatch.setattr(exa, "search", lambda *a, **kw: {"results": [
        {"title": "UOB", "url": bad_url},
        {"title": "UOB Group", "url": good_url},
    ]})

    def fetch(_, url, domain, **kwargs):
        HTTPConnection(domain).putrequest("GET", urlsplit(url).path)
        return {"status": "ok", "text": "Copyright © United Overseas Bank Limited (UOB)."}

    monkeypatch.setattr(sources.ResearchSite, "fetch", fetch)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Unexpected network request"))
    rows, _ = company.search_company_candidates("UOB", exa)
    assert rows[0] == {"name": "UOB", "domain": "uob.com.sg", "url": bad_url}
    assert rows[1]["display_name"] == "United Overseas Bank Limited (UOB)"


@pytest.mark.parametrize(("url", "text", "expected"), [
    ("https://www.ncb.example/about", "NCB (North Coast Bank Limited) serves Asia.", "North Coast Bank Limited (NCB)"),
    ("https://www.ncb.example/about", "NCB serves Asia. Its partner is Example Services LLC.", None),
    ("https://publisher.example/uob", "North Coast Bank Limited (NCB) serves Asia.", None),
])
def test_live_company_research_saves_only_matching_first_party_names(monkeypatch, tmp_path, url, text, expected):
    monkeypatch.setattr(company, "_required_live_keys", lambda *_: None)
    monkeypatch.setattr(company, "collect_company_sources", lambda *args, **kwargs: (
        [{"id": "s1", "url": url}], {url: ("s1", text)}, {}, [],
    ))
    monkeypatch.setattr(company, "extract_company_facts", lambda *a, **kw: [])
    monkeypatch.setattr(company, "collect_recent_news", lambda *_: ([], []))
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Unexpected network request"))
    trace = {"mode": "live", "input": {"name": "NCB", "domain": "ncb.example"}, "versions": {}}
    company.research_company(trace, {"model": "gpt-4o-mini", "max_spend": 1}, root=tmp_path)
    assert trace.get("company_identity", {}).get("display_name") == expected
    assert trace["input"]["name"] == "NCB"


def test_account_overview_requires_complete_sourced_components():
    trace = {
        "input": {"name": "UOB"},
        "facts": [
            {"id": "f_founded_a", "value": 1935, "source": "s_ar"},
            {"id": "f_services_b", "value": "deposits and loan products", "source": "s_pdf", "company_name": "United Overseas Bank"},
        ],
        "sources": [
            {"id": "s_ar", "url": "https://bank.example/annual-report"},
            {"id": "s_pdf", "url": "https://bank.example/financial-statements.pdf"},
        ],
    }
    details = {"employee_count": {"value": 31224, "url": "https://bank.example/financial-statements.pdf", "event_date": "2025-12-31"}}
    revenue = {"display": "S$13,808 million", "period": "FY2025", "url": "https://bank.example/factsheet.pdf", "event_date": None}
    overview = company.account_overview(trace, details, revenue)
    assert overview["text"] == (
        "United Overseas Bank (UOB) was founded in 1935 and offers banking products and services, including "
        "deposits and loan products. It has 31,224 employees and annual revenue of S$13,808 million for FY2025."
    )
    assert overview["sources"][0]["label"] == "Founded"
    assert company.account_overview(trace, {**details, "employee_count": None}, revenue) is None
    assert company.account_overview(trace, details, None) is None


@pytest.mark.parametrize("event_date", ["2026-05-29", "2025-05-29"])
def test_company_summary_drops_partnership_hooks_without_a_named_partner(event_date):
    orphan = (
        "The partnership aims to modernise how banking services are designed, delivered, and scaled across UOB’s key "
        "markets, leveraging AI, data analytics, intelligent automation, cloud, APIs and modern architecture."
    )
    named = "The partnership with FPT will help UOB modernise its banking platforms."
    source = {"id": "s_news", "url": "https://bank.example/news"}
    trace = {
        "input": {"name": "UOB", "domain": "bank.example"},
        "research_date": "2026-11-29",
        "deal_size": {"band": "small"},
        "sources": [source],
        "facts": [{"id": "f_hook_a", "source": source["id"], "event_date": event_date, "claim": orphan}],
    }
    empty = company.company_summary(trace)
    assert not empty["sections"]["Non-obvious hook"]
    assert not empty["sections"].get("Historical context")
    assert not empty["recent_news"]
    assert trace["facts"][0]["claim"] == orphan

    trace["facts"].append({
        "id": "f_hook_b", "source": source["id"], "event_date": "2026-05-29", "claim": named,
    })
    summary = company.company_summary(trace)
    assert [row["claim"] for row in summary["sections"]["Non-obvious hook"]] == [named]
    assert [row["claim"] for row in summary["recent_news"]] == [named]


@pytest.mark.parametrize("claim", [
    "The MoU, signed by UOB and FPT, will modernise banking.",
    "The MoU, signed by FPT and UOB, will modernise banking.",
    "The partnership between UOB and FPT will modernise banking.",
    "The partnership between FPT and UOB will modernise banking.",
])
def test_company_summary_keeps_hooks_that_name_the_parties(claim):
    url = "https://bank.example/news"
    trace = {
        "input": {"name": "UOB", "domain": "bank.example"},
        "research_date": "2026-11-29",
        "deal_size": {"band": "small"},
        "sources": [{"id": "s_news", "url": url}],
        "facts": [{"id": "f_hook_a", "source": "s_news", "event_date": "2026-05-29", "claim": claim}],
    }
    assert [row["claim"] for row in company.company_summary(trace)["sections"]["Non-obvious hook"]] == [claim]


def test_route_display_is_always_warm_partner_crm_or_cold():
    assert company.route_display({"paths": {}}, {}) == {"category": "cold", "label": "Cold outreach", "detail": ""}

    connector = {"paths": {"connectors": [{"name": "Devon Lim", "intro_gate": True}]}}
    assert company.route_display(connector, {}) == {
        "category": "warm_intro", "label": "Warm intro", "detail": "via Devon Lim",
    }

    partner = {"paths": {"partners": [{"name": "Cognizant", "status": "confirmed"},
                                      {"name": "Infosys", "status": "possible, unconfirmed"}]}}
    assert company.route_display(partner, {})["detail"] == "via Cognizant"

    gated_beats_crm = company.route_display(connector, {"relationships": [{"name": "Devon Lim", "status": "current_user"}]})
    assert gated_beats_crm["category"] == "warm_intro"

    relationships = {"relationships": [{"name": "Devon Lim", "status": "current_user"},
                                       {"name": "Fictional contact", "status": "replied"}]}
    assert company.route_display({"paths": {}}, relationships) == {
        "category": "crm_reengagement", "label": "CRM re-engagement", "detail": "Devon Lim · current user",
    }

    touches = {"prior_touches": [{"type": "Event"}, {"type": "Workshop"}]}
    assert company.route_display({"paths": {}}, touches)["detail"] == "2 prior touchpoints in CRM"

    ungated_connector = {"paths": {"connectors": [{"name": "Devon Lim", "intro_gate": False}]}}
    assert company.route_display(ungated_connector, {})["category"] == "cold"


def test_detail_document_links_prefers_latest_condensed_statement():
    base = "https://company.example/investor-relations/assets/pdfs/investor/financial"
    links = [
        f"{base}/2024/condensed-financial-statement-4q-2024-results.pdf",
        f"{base}/2025/condensed-financial-statements-4q-2025.pdf",
        "https://company.example/AR2025/css/uob-annual-report-2025.webflow.css",
        "https://other.example/investor-relations/assets/pdfs/investor/financial/2025/condensed-financial-statements-4q-2025.pdf",
    ]
    assert company.detail_document_links(links, "company.example")[:2] == [
        f"{base}/2025/condensed-financial-statements-4q-2025.pdf",
        f"{base}/2024/condensed-financial-statement-4q-2024-results.pdf",
    ]


def test_company_detail_sources_stay_out_of_downstream_model_pages(tmp_path):
    from agent.contact_research import digest_pages

    relative = "snapshots/company-http/detail.json"
    path = tmp_path / relative
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"text": "Employees (number) 31,224"}), encoding="utf-8")
    rows = [{"type": "company_detail", "url": "https://company.example/financials.pdf", "status": "ok", "snapshot": relative}]
    assert digest_pages(rows, sources.Snapshots(True, tmp_path)) == {}


@pytest.mark.parametrize(("quote", "expected"), [
    ("ExampleCo's headquarters are in London", "London"),
    ("ExampleCo’s global headquarters are located in London.", "London"),
    ("ExampleCo's retail division's headquarters are in London.", None),
    ("ExampleCo's regional headquarters are in London.", None),
    ("OtherCo's headquarters are in London.", None),
])
def test_company_hq_accepts_the_named_accounts_possessive(quote, expected):
    assert company.account_detail_value("hq", "London", quote, account_name="ExampleCo") == expected


def test_employee_count_uses_the_quoted_as_of_date_instead_of_publication(monkeypatch):
    url = "https://exampleco.com/about"
    newer = "As of 2026-01-31, we had 1,300 employees."
    older = "As of December 31, 2025, we had 1,200 employees."
    invalid = "As of February 30, 2026, we had 1,400 employees."
    report = "2026-03-01"
    monkeypatch.setattr(company, "model_json", lambda *args: {"facts": [
        {"section": "employees", "source_url": url, "event_date": event, "quote": quote, "value": value}
        for quote, value, event in ((older, 1200, report), (newer, 1300, "2026-01-31"), (invalid, 1400, report))
    ]})
    text = f"Published {report}. {older} {newer} {invalid}"
    facts = company.extract_company_facts("exampleco.com", {url: ("s1", text)}, None, None, model.DEFAULT_MODEL)
    assert {fact["value"]: fact["event_date"] for fact in facts} == {1200: "2025-12-31", 1300: "2026-01-31"}
    trace = {"facts": facts, "sources": [{"id": "s1", "url": url}], "deal_size": {"band": "unknown"}}
    assert company.company_summary(trace)["account_details"]["employee_count"] == {
        "value": 1300, "event_date": "2026-01-31", "claim": newer, "url": url,
    }


@pytest.mark.parametrize("written_date", ["December 31st, 2025", "31st Dec. 2025"])
def test_employee_count_as_of_date_accepts_ordinals(monkeypatch, written_date):
    url = "https://exampleco.com/about"
    quote = f"As of {written_date}, we had 1,200 employees."
    report = "2026-03-01"
    monkeypatch.setattr(company, "model_json", lambda *args: {"facts": [
        {"section": "employees", "source_url": url, "event_date": report, "quote": quote, "value": 1200},
    ]})
    facts = company.extract_company_facts(
        "exampleco.com", {url: ("s1", f"Published {report}. {quote}")}, None, None, model.DEFAULT_MODEL,
    )
    fact, = facts
    assert fact["event_date"] == "2025-12-31"


@pytest.mark.parametrize("written_date", ["Sept. 30, 2025", "30 Sept 2025", "Sep 30, 2025"])
def test_employee_count_as_of_date_accepts_september_abbreviations(monkeypatch, written_date):
    url = "https://exampleco.com/about"
    quote = f"As of {written_date}, we had 1,200 employees."
    report = "2026-03-01"
    monkeypatch.setattr(company, "model_json", lambda *args: {"facts": [
        {"section": "employees", "source_url": url, "event_date": report, "quote": quote, "value": 1200},
    ]})
    facts = company.extract_company_facts(
        "exampleco.com", {url: ("s1", f"Published {report}. {quote}")}, None, None, model.DEFAULT_MODEL,
    )
    fact, = facts
    assert fact["event_date"] == "2025-09-30"


@pytest.mark.parametrize(("raw", "source_host", "quote", "expected"), [
    ("exampleco.com", "exampleco.com", "ExampleCo has 1,200 employees.", 1200),
    ("Booking.com", "booking.com", "Booking.com has 1,200 employees.", 1200),
    ("Booking.com", "booking.com", "Booking has 1,200 employees.", 1200),
    ("Booking.com", "publisher.example", "Booking.com has 1,200 employees.", 1200),
    ("Booking.com", "booking.com", "Booking.com's retail division has 1,200 employees.", None),
    ("https://www.exampleco.com/", "exampleco.com", "ExampleCo has 1,200 employees.", 1200),
    ("exampleco.com", "exampleco.com", "ExampleCo Retail has 1,200 employees.", None),
    ("exampleco.com", "exampleco.com", "OtherCo has 1,200 employees.", None),
    ("exampleco.com", "publisher.example", "ExampleCo has 1,200 employees.", None),
])
def test_domain_only_company_research_matches_the_quoted_domain_stem(monkeypatch, raw, source_host, quote, expected):
    from agent import run

    url = f"https://{source_host}/about"
    day = "2025-12-31"
    _, trace = run.start_trace(raw, offline=True)
    monkeypatch.setattr(company, "collect_company_sources", lambda *args, **kwargs: (
        [{"id": "s1", "url": url}], {url: ("s1", f"{day}. {quote}")}, {}, [],
    ))
    monkeypatch.setattr(company, "model_json", lambda *args: {"facts": [
        {"section": "employees", "source_url": url, "event_date": day, "quote": quote, "value": 1200},
    ]})
    company.research_company(trace, {"max_spend": 1})
    detail = company.company_summary(trace)["account_details"]["employee_count"]
    assert detail == ({"value": expected, "claim": quote, "url": url, "event_date": day} if expected else None)
    assert trace["input"]["name"] == raw


def test_html_and_feeds_skip_malformed_absolute_links():
    base = "https://company.example/"
    parser = sources.PageParser(base)
    parser.feed('<a href="https://[broken">Bad</a><a href="https:///missing">Bad</a>'
                '<a href="https://company.example:notaport/path">Bad</a><a href="/news">News</a>')
    assert parser.links == {base + "news"}
    assert sources.feed_links(b"<root><loc>https://[broken</loc><loc>/news</loc></root>", base) == [base + "news"]


def test_evidence_date_matches_iso_timestamp():
    assert company.evidence_date("2026-03-01", "Published 2026-03-01T09:00+08:00")
    assert not company.evidence_date("2026-03-01", "Reference 2026-03-01Topic")


def test_redaction_covers_local_phone_formats_without_losing_dates_or_years():
    assert sources.redact("Call 555-1234 or 6123 4567; published 2026-03-01, years 2025-2026, 2027.") == (
        "Call [redacted] or [redacted]; published 2026-03-01, years 2025-2026, 2027."
    )


@pytest.mark.parametrize("first, second", [
    ("company.example", "www.company.example"), ("www.company.example", "company.example"),
])
def test_robots_follows_apex_www_redirect_and_enforces_policy(tmp_path, monkeypatch, first, second):
    site = sources.CompanySite(sources.Snapshots(False, tmp_path))
    requested = []

    def get(url):
        requested.append(url)
        if url == f"https://{first}/robots.txt":
            return 301, {"Location": f"https://{second}/robots.txt"}, b""
        if url == f"https://{second}/robots.txt":
            return 200, {}, b"User-agent: *\nDisallow: /private\n"
        return 200, {}, b"Company news"

    monkeypatch.setattr(site, "_get", get)
    assert site._fetch(f"https://{first}/private", "company.example")["status"] == "blocked"
    assert site._fetch(f"https://{first}/news", "company.example")["text"] == "Company news"
    assert requested == [f"https://{first}/robots.txt", f"https://{second}/robots.txt", f"https://{first}/news"]


def test_robots_wildcards_match_without_using_a_regex(monkeypatch):
    def unexpected_regex(*args, **kwargs):
        pytest.fail("Robots path matching must not use a regex")

    parser = sources.Robots()
    parser.parse(["User-agent: *", "Disallow: /reports/*draft*final$", "Allow: /reports/public/*draft*final$"])
    monkeypatch.setattr(sources.re, "match", unexpected_regex)
    assert not parser.can_fetch(sources.USER_AGENT, "https://company.example/reports/q1-draft-final")
    assert parser.can_fetch(sources.USER_AGENT, "https://company.example/reports/q1-draft-final.html")
    assert parser.can_fetch(sources.USER_AGENT, "https://company.example/reports/public/q1-draft-final")


def test_robots_percent_encoded_metacharacters_are_literal():
    parser = sources.Robots()
    parser.parse(["User-agent: *", "Disallow: /files/%2a.txt", "Disallow: /files/%24"])
    assert not parser.can_fetch(sources.USER_AGENT, "https://company.example/files/%2A.txt")
    assert not parser.can_fetch(sources.USER_AGENT, "https://company.example/files/%24.txt")
    assert parser.can_fetch(sources.USER_AGENT, "https://company.example/files/report.txt")
    assert parser.can_fetch(sources.USER_AGENT, "https://company.example/files/")


@pytest.mark.parametrize("content, finish", [('{"cut":', "length"), ("{}", "length"), ("[]", "stop")])
def test_bad_model_response_still_records_billed_usage(tmp_path, monkeypatch, content, finish):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-only")
    monkeypatch.setattr(model, "_live_keys", lambda *names: dict.fromkeys(names))
    monkeypatch.setattr(model, "json_request", lambda *args, **kwargs: {
        "data": {"choices": [{"message": {"content": content}, "finish_reason": finish}],
                 "usage": {"prompt_tokens": 500, "completion_tokens": 100}},
    })
    snapshots = sources.Snapshots(False, tmp_path)
    spend = sources.Spend(1.0)
    with pytest.raises(model.ModelUnavailable, match="complete JSON object"):
        model.model_json(snapshots, spend, model.DEFAULT_MODEL, "test prompt", {})
    assert (spend.tokens_in, spend.tokens_out, spend.cost) == (1000, 200, 0)
    assert not (tmp_path / "snapshots" / "model").exists()


def test_truncated_model_response_retries_once_with_more_output_tokens(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-only")
    budgets = []

    def request(url, *, headers, payload):
        budgets.append(payload["max_tokens"])
        finish, content = ("length", '{"facts":') if len(budgets) == 1 else ("stop", '{"facts":[]}')
        return {"data": {"choices": [{"message": {"content": content}, "finish_reason": finish}],
                         "usage": {"prompt_tokens": 500, "completion_tokens": 100}}}

    monkeypatch.setattr(model, "json_request", request)
    spend = sources.Spend(1)
    snapshots = sources.Snapshots(False, tmp_path)
    assert model.model_json(snapshots, spend, model.DEFAULT_MODEL, "test prompt", {}) == {"facts": []}
    assert budgets == [2400, 4800]
    assert (spend.tokens_in, spend.tokens_out) == (1000, 200)


def test_xhtml_is_parsed_as_html_not_feed(tmp_path, monkeypatch):
    site = sources.CompanySite(sources.Snapshots(False, tmp_path))
    monkeypatch.setattr(site, "_get", lambda url: (
        (404, {}, b"") if url.endswith("robots.txt") else
        (200, {"Content-Type": "application/xhtml+xml; charset=utf-8"},
         b'<html xmlns="http://www.w3.org/1999/xhtml"><p>Company update</p><a href="/news">News</a></html>')
    ))
    result = site.fetch("https://company.example/index.xml", "company.example")
    assert result["status"] == "ok"
    assert result["text"] == "Company update\n\nNews"
    assert result["links"] == ["https://company.example/news"]


@pytest.mark.parametrize("forbidden", ["10.1.2.3", "127.0.0.1", "169.254.1.2", "240.0.0.1", "::1", "::ffff:127.0.0.1"])
def test_company_site_blocks_non_public_dns_before_connecting(tmp_path, monkeypatch, forbidden):
    socket = sources.socket
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **kw: [
        (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("8.8.8.8", 443)),
        (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (forbidden, 443)),
    ])
    monkeypatch.setattr(socket, "socket", lambda *a: pytest.fail("A hostname with a forbidden answer was connected"))
    site = sources.CompanySite(sources.Snapshots(False, tmp_path))
    result = site.fetch("https://company.example/news", "company.example")
    assert result["status"] == "blocked" and "non-public" in result["reason"]


def test_company_site_pins_public_address_and_checks_redirect_destination(tmp_path, monkeypatch):
    from types import SimpleNamespace

    socket = sources.socket
    connected = []

    def resolve(name, port, *, type):
        address = "8.8.8.8" if name == "company.example" else "127.0.0.1"
        return [(socket.AF_INET, type, socket.IPPROTO_TCP, "", (address, port))]

    class Connection:
        def __init__(self, host, port, *, timeout):
            assert (host, port, timeout) == ("company.example", 443, 15)

        def request(self, method, path, *, headers):
            self.path = path
            self._create_connection(("company.example", 443), 15, None)

        def getresponse(self):
            if self.path == "/robots.txt":
                return SimpleNamespace(status=404, headers={}, read=lambda _: b"")
            return SimpleNamespace(status=302, headers={"Location": "https://www.company.example/news"}, read=lambda _: b"")

        def close(self):
            pass

    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    monkeypatch.setattr(socket, "socket", lambda *a: SimpleNamespace(settimeout=lambda _: None, connect=connected.append))
    monkeypatch.setattr(sources.http.client, "HTTPSConnection", Connection)
    monkeypatch.setattr(sources.time, "sleep", lambda _: None)
    site = sources.CompanySite(sources.Snapshots(False, tmp_path))
    result = site.fetch("https://company.example/news", "company.example")
    assert result["status"] == "blocked" and result["url"] == "https://www.company.example/news"
    assert connected == [("8.8.8.8", 443), ("8.8.8.8", 443)]


def test_parent_and_bank_history_and_tracking_stay_separate(tmp_path, monkeypatch):
    from agent import run, tracked_accounts
    from agent.account_names import selected_identity

    monkeypatch.setattr(run, "ROOT", tmp_path)
    for run_id, name in (("group", "DBS"), ("bank", "DBS Bank Ltd")):
        run.save_trace({"run_id": run_id, "input": {"name": name, "domain": "dbs.com"},
                        "company_identity": selected_identity(name, "dbs.com")})
        tracked_accounts.set_tracked(run_id, True)
    assert set(tracked_accounts.tracked_accounts()) == {"dbs.com", "dbs.com/dbs-bank"}
    assert {row.get("account_key", row["domain"]): row["company"] for row in run.list_runs()} == {
        "dbs.com": "DBS Group Holdings Ltd (DBS)", "dbs.com/dbs-bank": "DBS Bank Ltd",
    }


def test_saved_snapshot_reference_survives_fixture_move_and_local_refresh(tmp_path):
    key = sources.stable_key("example")
    relative = f"snapshots/model/{key}.json"
    fixture = tmp_path / "tests" / "fixtures" / "offline-replay" / "model" / f"{key}.json"
    fixture.parent.mkdir(parents=True)
    fixture.write_text('{"value": "bundled"}')
    replay = sources.Snapshots(True, tmp_path)
    recorded = replay.call("model", ["example"], lambda: pytest.fail("offline replay accessed a provider"))
    assert recorded["snapshot"] == relative
    assert replay.read_source(relative)["value"] == "bundled"
    assert not (tmp_path / "snapshots").exists()
    live = sources.Snapshots(False, tmp_path)
    assert live.call("model", ["example"], lambda: {"value": "local"}, reuse=True)["value"] == "local"
    assert replay.read_source(relative)["value"] == "local"
    assert json.loads(fixture.read_text())["value"] == "bundled"
