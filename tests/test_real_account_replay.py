"""Offline byte-stable replay tests for the real-account UOB snapshot."""
import json
from datetime import date, timedelta
from functools import partial

import pytest

from agent import cli, core, crm, drafts, run, sources
from agent.config import load_yaml
from agent.web_core import CoreBackend


@pytest.mark.parametrize(("unrelated_date", "split_migration", "paragraph_break", "spec_content", "domain_homepage"), [
    (False, False, False, False, None), (True, False, False, False, None), (True, True, False, False, None),
    (True, True, True, False, None), pytest.param(False, False, False, True, None, id="live-spec-content"),
    pytest.param(False, False, False, True, "/", id="domain-only-third-party-copilot"),
    pytest.param(False, False, False, True, "/about", id="domain-only-shared-redirect"),
])
def test_live_account_uses_publication_dates_and_replays_exact_model_cache(
    tmp_path, monkeypatch, capsys, unrelated_date, split_migration, paragraph_break, spec_content, domain_homepage,
):
    domain = "acme.example"
    base = f"https://{domain}"
    domain_only = domain_homepage is not None
    release, undated, stale = (f"{base}/newsroom/{slug}" for slug in ("billing", "rewrite", "ledger"))
    leader = f"{base}/leadership"
    recent_day = (date.today() - timedelta(days=7)).isoformat()
    stale_day = (date.today() - timedelta(days=400)).isoformat()
    release_quote = ("Acme announced a migration." if split_migration
                     else "Acme announced a migration of its billing platform.")
    release_context = release_quote + (" The work targets its billing platform." if split_migration else "")
    documents = {
        release: release_context + (f" Acme opened its first office on {stale_day}." if unrelated_date else ""),
        undated: "Acme announced a rewrite of its settlement pipeline.",
        stale: "Acme announced a migration of its ledger platform.",
        leader: f"{recent_day} — Alice Test, Chief Technology Officer.",
    }
    funding = f"{base}/newsroom/funding"
    tool = "https://news.example/engineering" if domain_only else f"{base}/newsroom/developer-tools"
    account_args = [domain] if domain_only else ["Acme", "--domain", domain]
    relationship = {"name": "Alice Test", "role": "Chief Technology Officer", "status": "replied", "owner": "Demo AE"}
    if spec_content:
        documents[leader] = f"{recent_day} — Acme appointed Alice Test as Chief Technology Officer."
        documents[funding] = f"{recent_day} — Acme raised a Series A funding round."
        documents[tool] = f"{recent_day} — Acme uses GitHub Copilot."
        (tmp_path / "data").mkdir()
        (tmp_path / "data/crm.local.yml").write_text(
            json.dumps({"accounts": {domain: {"relationships": [relationship]}}}), encoding="utf-8",
        )
        monkeypatch.setattr(crm, "ROOT", tmp_path)
    gemini = "gemini-3.1-flash-lite"
    endpoint = "https://generativelanguage.googleapis.com/v1beta/openai"
    monkeypatch.setenv("EXA_API_KEY", "test-only")
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    monkeypatch.setenv("OPENAI_BASE_URL", endpoint)
    monkeypatch.setenv("OPENAI_MODEL", gemini)
    monkeypatch.setattr(run, "ROOT", tmp_path)
    for stage in ("research_company", "research_contacts", "research_evidence", "research_route"):
        monkeypatch.setattr(core, stage, partial(getattr(core, stage), root=tmp_path))
    monkeypatch.setattr(drafts, "Snapshots", partial(sources.Snapshots, root=tmp_path))
    monkeypatch.setattr(sources.time, "sleep", lambda _: None)

    def reply(data):
        return 200, {}, json.dumps(data).encode()

    def request(url, *, headers=None, payload=None, public_only=False):
        if url.startswith("https://www.forbes.com/"):
            return 404, {}, b""
        if domain_homepage == "/about" and url in {f"{base}/newsroom", f"{base}/"}:
            return 301, {"Location": domain_homepage}, b""
        if domain_only and url == f"{base}{domain_homepage}":
            html = '<meta property="og:site_name" content="Acme"><p>Welcome to Acme.</p>'
            return 200, {"Content-Type": "text/html"}, html.encode()
        if url == release and paragraph_break:
            html = f"<p>Acme opened its first office on {stale_day}.</p><p>{release_context}</p>"
            return 200, {"Content-Type": "text/html"}, html.encode()
        if url in documents:
            return 200, {"Content-Type": "text/plain"}, documents[url].encode()
        if url.startswith(base):
            return 404, {}, b""
        if url == "https://api.exa.ai/search":
            if "company newsroom" in payload["query"]:
                return reply({"results": [
                    {"url": release, "publishedDate": recent_day + "T00:00:00.000Z"},
                    {"url": undated},
                    {"url": stale, "publishedDate": stale_day},
                ] + ([{"url": funding}] if spec_content else [])
                  + ([{"url": tool}] if spec_content and not domain_only else [])})
            if domain_only and "engineering conference talk" in payload["query"]:
                return reply({"results": [{"url": tool}]})
            return reply({"results": []})
        if domain_only and url == "https://api.exa.ai/contents":
            assert payload["urls"] == [tool]
            return reply({"results": [{"url": tool, "text": documents[tool]}]})
        assert url == f"{endpoint}/chat/completions"
        assert payload["model"] == gemini and payload["temperature"] == 0
        inputs = json.loads(payload["messages"][1]["content"])
        schema = payload["response_format"]["json_schema"]["name"]
        if schema == "company_facts":
            pages = {page["url"]: page for page in inputs["pages"]}
            assert pages[release]["published_date"] == recent_day and recent_day not in pages[release]["text"]
            assert pages[stale]["published_date"] == stale_day
            assert "published_date" not in pages[undated]
            result = {"facts": [
                {"section": "pressure", "source_url": page, "event_date": day,
                 "quote": release_quote if page == release else documents[page]}
                for page, day in ((release, recent_day), (undated, recent_day), (stale, stale_day))
            ]}
            if spec_content:
                result["facts"].append({"section": "funding", "source_url": funding, "event_date": recent_day,
                                        "quote": documents[funding], "value": "Series A"})
        elif schema == "contacts_response":
            result = {"contacts": [{"source_url": leader, "name": "Alice Test", "title": "Chief Technology Officer"}]}
        elif schema == "evidence_wording":
            result = {"cards": {
                card["signal"]: {"why_it_matters": "A named project gives the team a starting point.",
                                 "suggested_pilot": "Review one part of the migration."}
                for card in inputs["cards"]
            }}
        else:
            assert schema == "outreach_drafts"
            result = {"drafts": {
                slot["id"]: {"text": "{{fact}}\n\n{{offer}}" if slot["fact"] else "{{offer}}", "subject": ""}
                for slot in inputs["slots"]
            }}
        return reply({"choices": [{"message": {"content": json.dumps(result)}}],
                      "usage": {"prompt_tokens": 25, "completion_tokens": 10}})

    monkeypatch.setattr(sources, "request", request)
    if spec_content:
        assert cli.main(["run", *account_args]) == 0
        output = capsys.readouterr().out
        for snippet in ("new_tech_eng_leader", "funding —", "Funding round/stage: Series A",
                        "Alice Test — Chief Technology Officer; replied; owner: Demo AE",
                        "Devin position: complements", "AI coding tools detected: GitHub Copilot"):
            assert snippet in output
        live_id = core.list_runs()[0]["run_id"]
        view = CoreBackend().get(live_id)
        live = view["trace"]
        assert view["company"]["crm"] == {"label": "proprietary", "relationships": [
            {**relationship, "flags": [], "event_attendance": [], "trials": [], "product_usage": None,
             "rep_notes": [], "label": "Local CRM"},
        ], "prior_touches": []}
        assert view["company"]["account_details"]["funding_stage"]["value"] == "Series A"
        assert {card["signal"] for card in view["evidence"]["cards"]} == {"funding", "new_tech_eng_leader"}
        footprint = view["evidence"]["ai_footprint"]
        assert footprint["devin_position"] == "complements"
        assert footprint["tools"] == ["GitHub Copilot"]
        assert footprint["sources"] == [{"claim": documents[tool], "url": tool, "event_date": recent_day,
                                         "recency": "current"}]
    else:
        live_id, live = core.start_run("Acme", domain=domain)
    assert live["mode"] == "live"
    assert live["versions"]["model"] == gemini
    expected_facts = {
        release_quote: recent_day, documents[stale]: stale_day,
    }
    if spec_content:
        expected_facts[documents[funding]] = recent_day
    assert {fact["claim"]: fact["event_date"] for fact in live["facts"] if fact["extracted_by"] == "llm"} == expected_facts
    if not spec_content:
        assert [card["signal"] for card in live["evidence"]] == ["named_migration"]
        fact_ids = live["evidence"][0]["facts"]
        assert [(fact["claim"], fact["event_date"]) for fact in live["facts"] if fact["id"] in fact_ids] == [
            (release_context, recent_day),
        ]
    inactive = {(row["url"], row["recency"]) for row in live["inactive_evidence"]}
    assert inactive >= {(undated, "undated"), (stale, "stale")}
    assert not any(row["url"] == release and release_quote in row["claim"] for row in live["inactive_evidence"])
    assert live["drafts"] and all(draft["facts_used"] for draft in live["drafts"])
    assert {row["id"]: row["result"] for row in core.run_checks(live_id)}["domain_match"] == "pass"

    for var in ("EXA_API_KEY", "GEMINI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(sources, "request", lambda *args, **kwargs: pytest.fail("Offline replay used the network"))
    _, replay = core.start_run(domain if domain_only else "Acme", domain=None if domain_only else domain, offline=True)
    assert replay["mode"] == "offline"
    for field in ("versions", "facts", "evidence", "drafts", "rules_hash"):
        assert replay[field] == live[field]
    if spec_content:
        assert core.company_summary(replay)["crm"] == view["company"]["crm"]
        assert core.evidence_summary(replay)["ai_footprint"] == footprint
    assert all((tmp_path / "snapshots" / "model" / f"{draft['model_response_key'].removeprefix('sha256:')}.json").is_file()
               for draft in replay["drafts"])


def test_uob_real_account_replays_offline_byte_stable(tmp_path, monkeypatch):
    def fail_network(*args, **kwargs):
        raise AssertionError("Offline replay must not make network requests")

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.setattr(sources, "request", fail_network)
    monkeypatch.setattr(run, "ROOT", tmp_path)

    candidates = core.search_accounts("UOB", offline=True)
    assert [(row["name"], row["domain"]) for row in candidates] == [("UOB", "uob.com.sg"), ("UOB", "uobgroup.com")]

    _, bare = core.start_run("UOB", offline=True)
    _, bare_repeat = core.start_run("UOB", offline=True)
    assert json.dumps({**bare, "run_id": "X"}, sort_keys=True) == json.dumps(
        {**bare_repeat, "run_id": "X"}, sort_keys=True,
    )
    assert bare["mode"] == "offline"
    assert bare["input"]["domain"] == "uob.com.sg"
    assert bare["facts"]
    assert bare["contacts"]
    assert len(bare["contacts"]) == 4
    assert {row["name"] for row in bare["contacts"] if row["include_in_plan"]} == {
        "Federico Burgoni", "Lawrence Goh",
    }
    assert bare["route"]["name"] == "direct"
    assert bare["drafts"]
    bare_evidence = core.evidence_summary(bare)
    assert bare_evidence["drafts_enabled_by_default"] is True
    assert any(card["signal"] == "named_migration" for card in bare_evidence["cards"])
    for draft in bare["drafts"]:
        assert draft["signal_strength"] == "strong"
        assert draft["signal_strength_label"] == "Strong signal"
        assert draft["focus_signal"] == "e_named_migration"
        assert draft["text"] == sources.redact(draft["text"])
        assert draft["subject"] == sources.redact(draft["subject"])

    first_id, first = core.start_run("UOB", domain="uob.com.sg", offline=True)
    _, second = core.start_run("UOB", domain="uob.com.sg", offline=True)

    assert json.dumps({**first, "run_id": "X"}, sort_keys=True) == json.dumps({**second, "run_id": "X"}, sort_keys=True)
    assert first["mode"] == "offline"
    assert first["facts"]
    assert first["contacts"]
    assert first["route"]["name"] == "direct"
    assert first["drafts"]
    for draft in first["drafts"]:
        assert draft["signal_strength"] == "strong"
        assert draft["signal_strength_label"] == "Strong signal"
        assert draft["focus_signal"] == "e_named_migration"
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
    for trace in (bare, first):
        summary = core.company_summary(trace)
        details = summary["account_details"]
        for key, expected in (("industry", "banking"), ("hq_location", "Singapore")):
            assert details[key]["value"] == expected
            assert details[key]["event_date"] is None
            assert details[key]["url"] == "https://www.uobgroup.com/AR2025/index.html"
        assert details["employee_count"] == {
            "value": 31224,
            "claim": "Employees (number) 31,224",
            "url": "https://www.uob.com.sg/investor-relations/assets/pdfs/investor/financial/2025/condensed-financial-statements-4q-2025.pdf",
            "event_date": "2025-12-31",
        }
        assert summary["account_overview"] == {
            "text": "United Overseas Bank (UOB) was founded in 1935 and offers banking products and services, including "
                    "deposits, insurance, card, wealth management, investment, and loan products. It has 31,224 employees "
                    "and annual revenue of S$13,808 million for FY2025.",
            "founded_year": 1935,
            "services": "deposits, insurance, card, wealth management, investment, and loan products",
            "employees": 31224,
            "annual_revenue": "S$13,808 million",
            "period": "FY2025",
            "sources": [
                {"label": "Founded", "url": "https://www.uobgroup.com/AR2025/index.html", "event_date": None},
                {"label": "Services · Employees",
                 "url": "https://www.uob.com.sg/investor-relations/assets/pdfs/investor/financial/2025/condensed-financial-statements-4q-2025.pdf",
                 "event_date": "2025-12-31"},
                {"label": "Annual revenue",
                 "url": "https://www.uobgroup.com/investor-relations/assets/pdfs/investor/financial/2026/corp-factsheet-3q-2026.pdf",
                 "event_date": None},
            ],
        }
        assert any(row["name"] == "employees" and row["value"] == 31224 and row["label"] == "confirmed"
                   for row in trace["deal_size"]["inputs"])
        urls = {src["id"]: src.get("url") for src in trace["sources"]}
        assert any(fact["event_date"] == "2026-05-29"
                   and urls[fact["source"]].endswith("/uob-fpt-mou.page")
                   for fact in trace["facts"])
    for fact in first["facts"]:
        assert source_urls.get(fact["source"])
        assert fact.get("event_date") or fact["id"].startswith(("f_industry_", "f_hq_", "f_founded_"))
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

    _, group = core.start_run(candidates[1]["name"], domain=candidates[1]["domain"], offline=True)
    assert group["input"]["domain"] == "uobgroup.com"
    assert len(group["contacts"]) == 1
