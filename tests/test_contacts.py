import json

import pytest

from agent import contact_research, run, sources
from agent.contacts import add_contact, contact_record, contact_summary, hierarchy, rank_contacts, set_included, verify_contact


def test_live_ranking_puts_sponsors_before_engineering_owners_and_other_contacts():
    rules = hierarchy(live=True)
    titles = [
        "Head of Platform Engineering", "Modernisation Programme Lead", "CTO",
        "Head, Group Strategy and Transformation", "Head of Enterprise Technologies",
        "Head of Applications Technology and Operations", "Group Chief Information Officer",
        "Chief Regulatory and Compliance Officer",
    ]
    contacts = [contact_record(f"Person {index}", title, "confirmed", "Official leadership page", config=rules)
                for index, title in enumerate(titles)]
    ranked = rank_contacts(contacts, rules, live=True, select_defaults=True)
    assert ranked[0]["centre"] == "executive_sponsor"
    ordered = [row["title"] for row in ranked]
    assert ordered.index("Group Chief Information Officer") < ordered.index("Head of Enterprise Technologies")
    assert ordered.index("Head of Enterprise Technologies") < ordered.index("Head, Group Strategy and Transformation")
    assert ranked[-1]["centre"] == "security_risk"


def test_live_gatekeepers_are_not_selected_and_reporting_requires_explicit_source():
    rules = hierarchy(live=True)
    sponsor = contact_record("Avery Sponsor", "Group CIO", "confirmed", "Official leadership page", config=rules)
    owner = contact_record("Avery Owner", "Head of Engineering", "confirmed", "Official leadership page", config=rules)
    manager = contact_record("Avery Manager", "SVP Engineering", "confirmed", "Official leadership page", config=rules)
    gatekeeper = contact_record("Avery Risk", "CISO", "confirmed", "Official leadership page", config=rules)
    manager["reporting_evidence"] = {"target": "Head of Engineering", "url": "https://example.com/appointment"}
    rank_contacts([gatekeeper, manager, sponsor, owner], rules, live=True, select_defaults=True)
    assert owner["reports_to"] is None and owner["possible_reports_to"] == sponsor["id"]
    assert manager["reports_to"] == owner["id"]
    assert not gatekeeper["include_in_plan"]
    independent = contact_record("Avery Independent", "Chapter Lead", "predicted", "Profile title", config=rules)
    ranked = rank_contacts([independent, gatekeeper], rules, live=True)
    summary = contact_summary({"contacts": ranked, "group_contact_priority": True})
    assert summary["next_level_contacts"] == [independent["id"]]
    assert independent["reports_to"] is None


def test_risk_chief_is_a_potential_sponsor_and_revenue_chief_is_not():
    rules = hierarchy(live=True)
    role = contact_record("Avery Risk", "Group Chief Risk Officer", "confirmed", "Official biography", config=rules)
    summary = contact_summary({"contacts": [role], "group_contact_priority": True})
    assert summary["buying_centres"]["Executive sponsor"][0]["potential_sponsor"]
    assert contact_research.title_role("Chief Revenue Officer", rules) is None


def test_event_date_accepts_iso_timestamp():
    assert contact_research.event_date("Appointed 2026-03-01T09:00") == "2026-03-01"
    assert contact_research.event_date("Appointed 2026-03-01T09:00, began 2026-04-01T08:30Z") is None


def test_targeted_contact_searches_and_verified_employer_aliases(fixture_page_transport, tmp_path, monkeypatch):
    roster = "https://www.dbs.com/about-us/our-leadership/group-management-committee.page"
    trace = {"input": {"name": "DBS", "domain": "dbs.com"}, "sources": [],
             "company_identity": {"legal_name": "DBS Bank Ltd", "legal_name_url": roster}}

    queries = []

    def search(_, query, **options):
        domains = [] if query in {'"DBS" Key AI & Digital Leaders', '"DBS" AI officer'} else ["dbs.com"]
        assert options == {"count": 4, "include_domains": domains}
        queries.append(query)
        return {"status": "ok", "results": [{"url": roster}]}

    def request(url, **kwargs):
        if url.endswith("/robots.txt"):
            return 404, {}, b""
        if url == roster:
            return 200, {"Content-Type": "text/html"}, b"<p>Eugene Huang</p><p>Chief Information Officer</p>"
        return 404, {}, b""

    monkeypatch.setattr(sources.ResearchSearch, "search", search)
    monkeypatch.setenv("TAVILY_API_KEY", "test-only")
    monkeypatch.setattr(sources.ResearchSearch, "people", lambda *args: {"status": "empty"})
    monkeypatch.setattr(sources, "request", request)
    pages, _ = contact_research.collect_sources(trace, sources.Snapshots(False, tmp_path), sources.Spend(1))
    assert queries.pop(0) == '"DBS" Key AI & Digital Leaders'
    assert queries.pop(0) == '"DBS" AI officer'
    assert "Chief Risk Officer" in queries.pop(0)
    assert contact_research.title_role("Group Chief Risk Officer", hierarchy(live=True))["centre"] == "executive_sponsor"
    assert len(queries) == 3
    assert "developer productivity" in queries[0]
    assert "Chief Information Officer" in queries[1] and "Group Strategy and Transformation" in queries[1]
    assert "Engineering Director" in queries[2] and "Platform Engineering" in queries[2]
    assert pages[roster][1] == "Eugene Huang Chief Information Officer"
    keys = contact_research.contact_employer_keys(trace, pages)
    for employer, accepted in [("DBS Bank", True), ("DBS Bank Ltd", True), ("DBS Bank Indonesia", False)]:
        hit = {"title": f"Eugene Huang - Chief Information Officer at {employer}",
               "url": "https://www.linkedin.com/in/example"}
        assert bool(contact_research.metadata_contact(hit, keys, {}, hierarchy(live=True))) == accepted


def test_reporting_clues_require_the_target_vacancy_employer():
    unrelated = "https://jobs.example/jobs/otherco"
    target = "https://jobs.example/jobs/acme"
    pages = {
        unrelated: ({"type": "exa_contents"}, "2026-11-20 — Otherco is hiring. We work with Acme. Role reports to Head of Platform Engineering."),
        target: ({"type": "exa_contents"}, "2026-11-10 — Acme is hiring. Role reports to Head of Platform Engineering."),
    }
    assert contact_research.reporting_clues(pages, contact_research.hierarchy(), "acme.example", "Acme") == {
        "platform_lead": ("Head of Platform Engineering", target, "2026-11-10"),
    }


@pytest.mark.parametrize("suffix", [" Footer copyright 2026-11-01", " Navigation breadcrumb" * 18 + " Copyright 2026-11-01"])
def test_unrelated_page_date_does_not_confirm_role(monkeypatch, suffix):
    url = "https://acme.example/leadership"
    monkeypatch.setattr(contact_research, "model_json", lambda *a, **kw: {"contacts": [
        {"source_url": url, "name": "Amelia Test", "title": "Chief Information Officer"},
    ]})
    text = "Amelia Test, Chief Information Officer." + suffix
    rows = contact_research.document_contacts(
        {url: ({"type": "leadership"}, text)}, "acme.example", {"acme"}, None, None, "test",
        contact_research.hierarchy(),
    )
    assert rows[0]["role_status"] == "predicted"
    assert "event date not published" in rows[0]["reason"]


def test_rep_can_include_verify_and_add_contacts_without_enrichment(warm_sequence):
    run_id, trace = warm_sequence()
    set_included(trace, "c_james", False)
    assert set_included(trace, "c_james", True)["include_in_plan"]
    assert verify_contact(trace, "c_james")["role_status"] == "rep-confirmed"
    added = add_contact(trace, "Fictional Example", "Head of Developer Productivity")
    with pytest.raises(ValueError):
        add_contact(trace, "Private person@example.test", "Security Lead")
    with pytest.raises(ValueError):
        add_contact(trace, "Private Number", "Security Lead +65 8123 4567")
    assert added["role_status"] == "predicted"
    assert added["reports_to"] == "c_james"
    run.save_trace(trace)
    restored = run.load_trace(run_id)
    assert contact_summary(restored)["missing_roles"] == ["Security / risk lead"]
    assert next(row for row in restored["contacts"] if row["id"] == "c_james")["include_in_plan"]


def test_live_source_paths_then_offline_replay_use_only_people_title_and_url(fixture_page_transport, tmp_path, monkeypatch):
    leader = "https://acme.example/leadership"
    job = "https://acme.example/jobs/platform"
    annual = "https://acme.example/annual-report"
    filing = "https://www.sec.gov/Archives/acme-filing.htm"
    talk = "https://events.example/acme"
    profile = "https://www.linkedin.com/in/fixture-profile"
    documents = {
        leader: "2026-11-01 — Amelia Test, Chief Information Officer.",
        job: "2026-11-15 — Staff Platform Engineer reports to Head of Platform Engineering.",
        annual: "2026-10-01 — Sofia Test, Head of Developer Productivity.",
        filing: "2026-10-05 — Robin Test, Chief Information Security Officer of Acme.",
        talk: "2026-09-05 — Taylor Test, Core Modernisation Lead at Acme.",
    }
    extracted = [
        {"source_url": leader, "name": "Amelia Test", "title": "Chief Information Officer"},
        {"source_url": annual, "name": "Sofia Test", "title": "Head of Developer Productivity"},
        {"source_url": filing, "name": "Robin Test", "title": "Chief Information Security Officer"},
        {"source_url": talk, "name": "Taylor Test", "title": "Core Modernisation Lead"},
        {"source_url": job, "name": "Invented Test", "title": "Head of Platform Engineering"},
    ]

    def reply(data):
        return 200, {}, json.dumps(data).encode()

    def request(url, *, headers=None, payload=None, public_only=False):
        assert url != profile
        if url.endswith("robots.txt"):
            return 404, {}, b""
        if url in documents:
            return 200, {"Content-Type": "text/plain"}, documents[url].encode()
        if url == "https://api.exa.ai/search":
            if payload.get("category") == "people":
                assert "contents" not in payload
                return reply({"results": [
                    {"title": "Pat Test - Head of Platform Engineering at Acme | LinkedIn",
                     "url": profile, "text": "Do not keep or extract this profile text"},
                    {"title": "Wrong Test - CIO at A Different Account", "url": "https://people.example/wrong"},
                ]})
            return reply({"results": [{"url": url} for url in (job, annual, filing, talk, profile)]})
        if url == "https://api.exa.ai/contents":
            assert payload["urls"][0] in (filing, talk)
            return reply({"results": [{"url": payload["urls"][0], "text": documents[payload["urls"][0]]}]})
        assert url == "https://openrouter.ai/api/v1/chat/completions"
        assert payload["temperature"] == 0
        assert "Do not keep" not in payload["messages"][1]["content"]
        return reply({
            "choices": [{"message": {"content": json.dumps({"contacts": extracted})}}],
            "usage": {"prompt_tokens": 500, "completion_tokens": 200},
        })

    monkeypatch.setenv("EXA_API_KEY", "test-only")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-only")
    monkeypatch.setattr(sources, "request", request)
    monkeypatch.setattr(sources.time, "sleep", lambda _: None)

    def research(mode):
        trace = {
            "input": {"domain": "acme.example", "name": "Acme"}, "mode": mode, "sources": [],
            "versions": {"model": "gpt-4o-mini"}, "totals": {"cost_usd": 0, "tokens_in": 0, "tokens_out": 0},
        }
        contact_research.research_contacts(trace, {"max_spend": 5}, root=tmp_path)
        return trace

    live = research("live")
    people_source = next(row for row in live["sources"] if row["type"] == "exa_people")
    cached_hits = json.loads((tmp_path / people_source["snapshot"]).read_text())["results"]
    assert all(set(hit) == {"title", "url"} for hit in cached_hits)
    roles = {row["name"]: row for row in live["contacts"]}
    assert set(roles) == {"Amelia Test", "Sofia Test", "Robin Test", "Taylor Test", "Pat Test"}
    assert all(row["role_status"] == "confirmed" for name, row in roles.items() if name != "Pat Test")
    assert roles["Pat Test"]["role_status"] == "predicted"
    assert roles["Pat Test"]["profile_url"] == profile
    assert job in roles["Pat Test"]["reason"] and "2026-11-15" in roles["Pat Test"]["reason"]
    assert roles["Pat Test"]["reports_to"] is None
    assert roles["Pat Test"]["possible_reports_to"] == roles["Amelia Test"]["id"]
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline contacted the network"))
    assert research("offline")["contacts"] == live["contacts"]


def test_indexed_people_retains_public_profile_excerpts_without_requesting_pages(tmp_path, monkeypatch):
    def request(url, *, headers, payload):
        assert url == "https://api.tavily.com/search"
        assert payload["include_domains"] == ["linkedin.com"] and not payload["include_raw_content"]
        return {"data": {"results": [
            {"title": "Lee Example", "url": "https://www.linkedin.com/in/lee-example",
             "content": "Chief of Staff - Technology at Acme (2022 to present)"},
            {"title": "Company update", "url": "https://www.linkedin.com/posts/example", "content": "Other"},
        ]}}

    monkeypatch.setenv("TAVILY_API_KEY", "test-only")
    monkeypatch.setattr(sources, "json_request", request)
    search = sources.ResearchSearch(sources.Snapshots(False, tmp_path), sources.Spend(1))
    assert search.indexed_people("Lee Example Acme")["results"] == [{
        "title": "Lee Example", "url": "https://www.linkedin.com/in/lee-example",
        "text": "Chief of Staff - Technology at Acme (2022 to present)",
    }]


@pytest.mark.parametrize("suffix", [" | LinkedIn", " - LinkedIn", " – LinkedIn", " — LinkedIn"])
def test_indexed_profile_publisher_suffix_preserves_employer(monkeypatch, suffix):
    from agent import report_people

    hit = {"title": "Dayle Stevens OAM - AI Executive, Telstra" + suffix,
           "url": "https://au.linkedin.com/in/daylestevens"}
    monkeypatch.setattr(sources.ResearchSearch, "indexed_people", lambda *args: {"results": [hit]})
    roles = report_people.indexed_current_roles(None, "Telstra", ["Dayle Stevens"])
    assert roles["dayle stevens"][0]["employer"] == "Telstra"
    assert "dayle stevens" not in report_people.indexed_current_roles(None, "Different Company", ["Dayle Stevens"])
    assert contact_research.metadata_contact(hit, {"telstra"}, {}, hierarchy(live=True))["name"] == "Dayle Stevens"


def test_indexed_current_job_survives_concurrent_board_seat(monkeypatch):
    from agent import report_people

    hit = {"title": "Avery Example - AI Executive, Acme - LinkedIn",
           "url": "https://www.linkedin.com/in/avery-example",
           "text": "Executive AI Strategy at Acme (2026 - present)\nNon Executive Director at Charity (2024 - present)"}
    monkeypatch.setattr(sources.ResearchSearch, "indexed_people", lambda *args: {"results": [hit]})
    roles = report_people.indexed_current_roles(None, "Acme", ["Avery Example"])
    candidate = {"name": "Avery Example", "title": "Executive AI Strategy"}
    assert report_people.matched_profile(candidate, roles, {"acme"}) == hit["url"]
    hit["text"] += "\nChief Technology Officer at Otherco (2026 - present)"
    roles = report_people.indexed_current_roles(None, "Acme", ["Avery Example"])
    assert report_people.matched_profile(candidate, roles, {"acme"}) is None
