"""Tests for sourced company.annual_revenue and company.why_now triggers (unit, offline, API, mocked live)."""
from datetime import date, timedelta
import json

from fastapi.testclient import TestClient
import pytest

from agent import approval, company, core, exports, run, sources, web
from agent.config import load_run_config
from agent.report_facts import annual_revenue, extract_annual_revenue, extract_why_now, why_now
from agent.web_core import CoreBackend


def _sources(url, kind="ir", source_id="s_1"):
    return [{"id": source_id, "type": kind, "url": url, "status": "ok"}]


@pytest.mark.parametrize("origin", ["saved", "fact"])
def test_why_now_drops_unnamed_partnership_before_selecting_triggers(origin):
    orphan = (
        "The partnership aims to modernise how banking services are designed, delivered, and scaled across UOB’s key "
        "markets, leveraging AI, data analytics, intelligent automation, cloud, APIs and modern architecture."
    )
    named = "UOB partnered with FPT to modernise banking platforms using AI."
    url = "https://uob.com.sg/news"
    day = "2026-05-29"
    trace = {
        "input": {"name": "UOB", "domain": "uob.com.sg"},
        "research_date": "2026-11-29",
        "deal_size": {"band": "small"},
        "sources": _sources(url),
        "facts": [],
        "why_now": [{"trigger": "ai_investment", "claim": named, "url": url, "event_date": day}],
    }
    if origin == "saved":
        trace["why_now"].append({"trigger": "ai_investment", "claim": orphan, "url": url, "event_date": day})
    else:
        trace["facts"].append({"id": "f_hook_a", "source": "s_1", "claim": orphan, "event_date": day})
    assert [row["claim"] for row in why_now(trace)] == [named]
    assert [row["claim"] for row in company.company_summary(trace)["why_now"]] == [named]


def test_extract_why_now_keeps_named_partner_when_source_repeats_trigger():
    url = "https://uob.com.sg/news"
    day = "2026-05-29"
    orphan = "The partnership aims to modernise how banking services are designed using AI across UOB’s markets."
    named = "UOB and FPT announced a partnership to invest in AI and modernise banking services."
    rows = extract_why_now(
        {url: ("s_1", f"{orphan} {named}")},
        _sources(url, "newsroom"),
        publication_dates={url: day},
        reference=date(2026, 11, 29),
        company_name="UOB",
        domain="uob.com.sg",
    )
    assert [(row["trigger"], row["claim"]) for row in rows] == [("ai_investment", named)]


def test_why_now_text_drops_photo_position_notes_but_keeps_the_sourced_claim():
    url = "https://uob.com.sg/news"
    raw = ("Ms Gillian Chua, Head of Strategic Alliances, UOB (seated right) and Mr David Nguyen, CEO of FPT Asia Pacific, "
           "FPT Corporation (seated left) signed an MoU on 29 May 2026 to advance AI, technology transformation and financial innovation.")
    rows = extract_why_now(
        {url: ("s_1", raw)},
        _sources(url, "newsroom"),
        reference=date(2026, 11, 29),
        company_name="UOB",
        domain="uob.com.sg",
    )
    assert [(row["text"], row["claim"]) for row in rows] == [(
        "Ms Gillian Chua, Head of Strategic Alliances, UOB and Mr David Nguyen, CEO of FPT Asia Pacific, "
        "FPT Corporation signed an MoU on 29 May 2026 to advance AI, technology transformation and financial innovation.",
        raw,
    )]


def test_extract_annual_revenue_reported_estimated_and_undated():
    ref = date(2026, 11, 28)
    url = "https://acme.example/investor-relations/fy25"
    pages = {
        url: ("s_1", "2026-02-15 — Acme Corp reported annual revenue of US$450 million for FY2025."),
    }
    rev = extract_annual_revenue(pages, _sources(url), reference=ref)
    assert rev == {
        "value": 450_000_000,
        "display": "US$450 million",
        "currency": "USD",
        "period": "FY2025",
        "claim": "Acme Corp reported annual revenue of US$450 million for FY2025.",
        "url": url,
        "event_date": "2026-02-15",
        "recency": "current",
        "estimated": False,
    }

    est_url = "https://analyst.example/acme-profile"
    est_pages = {
        est_url: ("s_2", "Analysts estimate Acme's annual revenue at approximately €120 million for FY2025."),
    }
    est = extract_annual_revenue(est_pages, _sources(est_url, "exa_contents", "s_2"), reference=ref)
    assert est is not None
    assert est["value"] == 120_000_000
    assert est["currency"] == "EUR"
    assert est["period"] == "FY2025"
    assert est["estimated"] is True
    assert est["event_date"] is None
    assert est["recency"] == "undated"

    # Reported dated figure wins over estimated undated figure
    combined = {**pages, **est_pages}
    combined_sources = _sources(url, "ir", "s_1") + _sources(est_url, "exa_contents", "s_2")
    picked = extract_annual_revenue(combined, combined_sources, reference=ref)
    assert picked["url"] == url
    assert picked["estimated"] is False


@pytest.mark.parametrize("text", [
    "2026-08-07 — Acme reported 2Q26 revenue of $120 million.",
    "2026-08-07 — First quarter revenue reached $85 million.",
    "2026-08-07 — Half-year 1H26 revenue rose to S$6.8 billion.",
    "2026-08-07 — Monthly recurring revenue (MRR) hit $2 million.",
    "2026-02-24 — UOB Group reported an operating profit of S$7.7 billion for FY25.",
    "2026-02-24 — Net profit for FY25 moderated 23% to S$4.7 billion.",
    "2026-02-24 — Net interest income fell 3% year on year to S$9.4 billion.",
    "2026-02-24 — High-net-worth AUM reached S$201 billion in FY25.",
    "2026-05-01 — Acme raised $60 million in Series B funding.",
    "2026-05-01 — Acme used revenue to fund its $50 million expansion.",
    "2026-05-01 — Acme reported annual revenue of 500 million for FY2025.",
    "2027-01-15 — Acme reported annual revenue of $900 million for FY2026.",
])
def test_extract_annual_revenue_rejects_quarterly_non_revenue_currencyless_and_future(text):
    url = "https://acme.example/newsroom/update"
    rev = extract_annual_revenue(
        {url: ("s_1", text)}, _sources(url, "newsroom"), reference=date(2026, 11, 28),
    )
    assert rev is None


def test_extract_annual_revenue_picks_annual_revenue_over_earlier_profit_or_quarterly():
    ref = date(2026, 11, 28)
    url = "https://acme.example/ir/results"
    profit_first = {
        url: ("s_1", "2026-02-24 — Acme reported net profit of S$4.7 billion while FY25 total annual income reached S$14.3 billion."),
    }
    rev = extract_annual_revenue(profit_first, _sources(url), reference=ref)
    assert rev is not None and rev["value"] == 14_300_000_000 and rev["display"] == "S$14.3 billion"

    quarterly_first = {
        url: ("s_1", "2026-02-15 — Acme reported Q4 revenue of $30 million, bringing full-year FY25 revenue to $120 million."),
    }
    rev2 = extract_annual_revenue(quarterly_first, _sources(url), reference=ref)
    assert rev2 is not None and rev2["value"] == 120_000_000 and rev2["display"] == "$120 million"

    trailing_fy = {
        url: ("s_1", "2026-02-15 — Q4 momentum lifted total revenue to $120 million for FY25."),
    }
    rev3 = extract_annual_revenue(trailing_fy, _sources(url), reference=ref)
    assert rev3 is not None and rev3["value"] == 120_000_000 and rev3["period"] == "FY25"

    q4_for_fy = {
        url: ("s_1", "2026-02-15 — Acme reported Q4 revenue of $25 million for FY25, with full-year FY25 revenue of $120 million."),
    }
    rev4 = extract_annual_revenue(q4_for_fy, _sources(url), reference=ref)
    assert rev4 is not None and rev4["value"] == 120_000_000 and rev4["display"] == "$120 million"


def test_annual_revenue_older_trace_fallback_and_missing_returns_none():
    empty_trace = {"research_date": "2026-11-28", "sources": [], "facts": []}
    assert annual_revenue(empty_trace) is None

    legacy_trace = {
        "research_date": "2026-11-28",
        "sources": _sources("https://acme.example/about", "company_site"),
        "facts": [{
            "id": "f_build_1234567890ab",
            "claim": "Acme reported annual recurring revenue (ARR) of $85 million in 2024.",
            "source": "s_1",
            "event_date": "2025-01-10",
        }],
    }
    rev = annual_revenue(legacy_trace)
    assert rev is None


def test_extract_why_now_covers_all_five_trigger_types_and_excludes_undated_or_negated():
    ref = date(2026, 11, 28)
    pages = {
        "https://acme.example/news/outage": (
            "s_1",
            "2026-10-05 — Acme faced a six-hour outage in its legacy settlement service. "
            "2026-10-06 — The backup cluster recorded zero downtime.",
        ),
        "https://acme.example/news/ai": (
            "s_2",
            "Singapore, 12 November 2026 – Acme announced a $25 million AI investment to modernise core engineering workflows.",
        ),
        "https://acme.example/news/funding": (
            "s_3",
            "2026-11-01 — Acme raised $80 million in Series C funding to scale platform delivery.",
        ),
        "https://acme.example/news/cto": (
            "s_4",
            "2026-09-18 — Acme appointed Maya Lin as Chief Technology Officer.",
        ),
        "https://acme.example/careers/cobol": (
            "s_5",
            "2026-11-10 — Engineering is hiring COBOL and Java 8 specialists for the core migration.",
        ),
        "https://acme.example/undated": (
            "s_6",
            "Acme raised $10 million in seed round funding.",
        ),
    }
    sources_list = [
        {"id": f"s_{i}", "type": "newsroom", "url": url, "status": "ok"}
        for i, url in enumerate(pages, 1)
    ]
    rows = extract_why_now(pages, sources_list, reference=ref)
    by_trigger = {row["trigger"]: row for row in rows}
    assert set(by_trigger) == {
        "outage_incident", "ai_investment", "funding_round", "leadership_change", "legacy_migration_hiring",
    }
    assert by_trigger["outage_incident"]["event_date"] == "2026-10-05"
    assert by_trigger["outage_incident"]["text"] == "Acme faced a six-hour outage in its legacy settlement service."
    assert by_trigger["ai_investment"]["event_date"] == "2026-11-12"
    assert by_trigger["ai_investment"]["text"].startswith("Acme announced a $25 million AI investment")
    assert by_trigger["funding_round"]["event_date"] == "2026-11-01"
    assert by_trigger["leadership_change"]["event_date"] == "2026-09-18"
    assert by_trigger["legacy_migration_hiring"]["event_date"] == "2026-11-10"
    assert all(row["url"] != "https://acme.example/undated" for row in rows)
    assert all("zero downtime" not in row["text"].lower() for row in rows)


def test_multi_company_articles_exclude_other_companies_revenue_and_triggers():
    ref = date(2026, 11, 28)
    article_url = "https://news.example/fintech-roundup"
    pages = {
        article_url: (
            "s_1",
            "2026-10-10 — Partner Corp reported annual revenue of $2.5 billion for FY2025. "
            "Partner Corp appointed Jane Doe as Chief Technology Officer. "
            "Acme Corp reported annual revenue of $450 million for FY2025. "
            "Acme Corp raised $50 million in Series B funding.",
        ),
    }
    rev = extract_annual_revenue(
        pages, _sources(article_url, "exa_contents"), reference=ref, company_name="Acme Corp", domain="acme.example",
    )
    assert rev is not None and rev["value"] == 450_000_000
    rows = extract_why_now(
        pages, _sources(article_url, "exa_contents"), reference=ref, company_name="Acme Corp", domain="acme.example",
    )
    assert [row["trigger"] for row in rows] == ["funding_round"]
    assert "Partner Corp" not in rows[0]["text"]

    # Impersonal first-party status/outage notices on the company's own site are retained,
    # while named partner statements on the same newsroom page are still excluded.
    status_url = "https://acme.example/status/incident-42"
    own_pages = {
        status_url: (
            "s_2",
            "2026-10-15 — Core payment settlement experienced a three-hour outage due to legacy batch locks. "
            "Partner Corp experienced a separate outage and disclosed annual revenue of $2.5 billion for FY2025.",
        ),
    }
    own_rows = extract_why_now(
        own_pages, _sources(status_url, "newsroom", "s_2"), reference=ref, company_name="Acme Corp", domain="acme.example",
    )
    assert [row["trigger"] for row in own_rows] == ["outage_incident"]
    assert "Partner Corp" not in own_rows[0]["text"]
    assert extract_annual_revenue(
        own_pages, _sources(status_url, "newsroom", "s_2"), reference=ref, company_name="Acme Corp", domain="acme.example",
    ) is None


def test_uob_exposes_annual_revenue_and_why_now_via_api_and_exports(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline replay accessed the network"))
    client = TestClient(web.create_app(CoreBackend(offline=True)), base_url="http://localhost")

    expected_uob = {
        "uob.com.sg": (
            13_808_000_000,
            "FY2025",
            None,
            "https://www.uobgroup.com/investor-relations/assets/pdfs/investor/financial/2026/corp-factsheet-3q-2026.pdf",
            {"ai_investment", "legacy_migration_hiring"},
        ),
        "uobgroup.com": (
            14_300_000_000,
            "FY25",
            "2026-02-24",
            "https://www.uobgroup.com/uobgroup/newsroom/news-releases/2026/uobgroup-fy25-financial-results.page",
            {"ai_investment"},
        ),
    }
    for domain, (expected_val, expected_period, expected_date, expected_url, expected_triggers) in expected_uob.items():
        response = client.post("/api/runs", json={"company": "UOB", "domain": domain})
        assert response.status_code == 200, response.text
        trace = response.json()["trace"]
        u_view = client.get(f"/api/runs/{trace['run_id']}").json()
        u_rev = u_view["company"]["annual_revenue"]
        assert u_rev is not None
        assert u_rev["value"] == expected_val
        assert u_rev["currency"] == "SGD"
        assert u_rev["period"] == expected_period
        assert u_rev["event_date"] == expected_date
        assert u_rev["estimated"] is False
        assert u_rev["url"] == expected_url
        triggers = {row["trigger"] for row in u_view["company"]["why_now"] if row["event_date"]}
        assert expected_triggers <= triggers
        md = exports.render_export(trace, "md")
        assert "## Annual revenue" in md and u_rev["display"] in md
        assert "## Why now" in md
        if domain == "uob.com.sg":
            draft = next(row for row in trace["drafts"] if row["touch"] == 1)
            with pytest.raises(ValueError, match="number not present in a supplied source"):
                core.edit_draft(
                    trace["run_id"], draft["contact"], draft["channel"], draft["touch"],
                    text=draft["text"] + "\n\nCongrats on reaching $99 billion in annual revenue.",
                )


def test_live_company_research_extracts_annual_revenue_and_why_now_with_mocked_providers(tmp_path, monkeypatch):
    domain = "novapay.example"
    base = f"https://{domain}"
    recent_day = (date.today() - timedelta(days=10)).isoformat()
    news_url = f"{base}/newsroom"
    ir_url = f"{base}/investor-relations"

    monkeypatch.delenv("EXA_API_KEY", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-only")
    monkeypatch.setenv("TAVILY_API_KEY", "test-only")
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources.time, "sleep", lambda _: None)

    def article(url):
        if url == ir_url:
            body = f"{recent_day} — NovaPay reported annual revenue of $310 million for FY2025."
            return 200, {"Content-Type": "text/plain"}, body.encode()
        if url == news_url:
            body = (
                f"{recent_day} — NovaPay announced a $15 million AI investment to automate payment settlement testing. "
                f"NovaPay appointed Jordan Lee as Chief Technology Officer."
            )
            return 200, {"Content-Type": "text/plain"}, body.encode()
        if url == f"{base}/":
            return 200, {"Content-Type": "text/plain"}, b"NovaPay builds payment infrastructure."
        return None

    def request(url, *, headers=None, payload=None, public_only=False):
        if url == "https://api.tavily.com/search":
            return 200, {}, b'{"results": []}'
        if url == "https://api.tavily.com/extract":
            target = payload["urls"][0]
            page = article(target)
            rows = [{"url": target, "raw_content": page[2].decode()}] if page else []
            return 200, {}, json.dumps({"results": rows}).encode()
        if url == "https://openrouter.ai/api/v1/chat/completions":
            return 200, {}, json.dumps({
                "choices": [{"message": {"content": json.dumps({"facts": []})}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20},
            }).encode()
        pytest.fail(f"Unexpected research provider: {url}")

    monkeypatch.setattr(sources, "request", request)
    _, trace = run.start_trace("NovaPay", domain=domain, offline=False)
    company.research_company(trace, load_run_config(), root=tmp_path)
    summary = company.company_summary(trace)
    assert summary["annual_revenue"] == {
        "value": 310_000_000,
        "display": "$310 million",
        "currency": "USD",
        "period": "FY2025",
        "claim": "NovaPay reported annual revenue of $310 million for FY2025.",
        "url": ir_url,
        "event_date": recent_day,
        "recency": "current",
        "estimated": False,
    }
    triggers = {row["trigger"]: row for row in summary["why_now"]}
    assert set(triggers) == {"ai_investment", "leadership_change"}
    assert triggers["ai_investment"]["url"] == news_url
    assert triggers["ai_investment"]["event_date"] == recent_day
    assert triggers["leadership_change"]["event_date"] == recent_day


def test_connectors_can_be_selected_as_outreach_targets(tmp_path, monkeypatch, warm_sequence):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline replay accessed the network"))
    client = TestClient(web.create_app(CoreBackend(offline=True)), base_url="http://localhost")
    run_id, _ = warm_sequence()
    created = client.get(f"/api/runs/{run_id}").json()
    connector = next(row for row in created["contacts"]["buying_centres"]["Connectors"] if row["centre"] == "connector")
    assert connector["linked_intro"] is not None
    assert connector["linked_intro"]["target_contact_id"] == "c_linh"
    assert connector["linked_intro"]["target_name"] == "Linh Tran"
    assert connector["linked_intro"]["draft_id"] == created["next_steps"][connector["id"]]

    # Toggling include_in_plan on a connector succeeds and persists
    res = client.post(
        f"/api/runs/{run_id}/select-contact",
        json={"data": {"contact_id": connector["id"], "included": False}},
    )
    assert res.status_code == 200 and res.json()["include_in_plan"] is False
    res = client.post(
        f"/api/runs/{run_id}/select-contact",
        json={"data": {"contact_id": connector["id"], "included": True}},
    )
    assert res.status_code == 200 and res.json()["include_in_plan"] is True

    updated = client.get(f"/api/runs/{run_id}").json()
    selected_ids = {row["id"] for row in updated["trace"]["contacts"] if row["include_in_plan"]}
    assert connector["id"] in selected_ids
    # Connectors resolve their linked intro draft in select_steps and do not block bulk approval checks.
    steps = core.load_sequence(run_id)
    drafts, known_contacts, _ = approval.select_steps(updated["trace"], steps, [connector["id"]], None)
    assert connector["id"] in known_contacts
    assert [d["id"] for d in drafts] == [connector["linked_intro"]["draft_id"]]
    bulk_checks = core.run_checks(run_id, contact_ids=[connector["id"], "c_linh"])
    assert next(c["result"] for c in bulk_checks if c["id"] == "sequence") == "pass"


def test_completed_financial_section_repairs_empty_bank_revenue():
    url = "https://www.dbs.com/results"
    row = {"url": url, "claim": "DBS reported total income of S$22.3 billion and net profit of S$11.4 billion for fiscal year 2024."}
    trace = {"annual_revenue": None, "facts": [], "sources": [], "input": {"name": "DBS", "domain": "dbs.com"},
             "business_report": {"sections": {"financial": [row]}}}
    revenue = annual_revenue(trace)
    assert (revenue["value"], revenue["currency"], revenue["period"]) == (22_300_000_000, "SGD", "FY2024")
    row["claim"] = "DBS reported total income of S$2.3 billion for the first quarter of fiscal year 2024."
    assert annual_revenue(trace) is None
