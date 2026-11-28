import json

import pytest

from agent import cli, contact_research, run, sources
from agent.contacts import add_contact, contact_summary, set_included, verify_contact


def test_event_date_accepts_iso_timestamp():
    assert contact_research.event_date("Appointed 2026-03-01T09:00") == "2026-03-01"
    assert contact_research.event_date("Appointed 2026-03-01T09:00, began 2026-04-01T08:30Z") is None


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


def test_meridian_graph_replays_the_named_fixture(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline contacted the network"))
    assert cli.main(["run", "Meridian Bank", "--offline"]) == 0
    output = capsys.readouterr().out
    run_id = output.splitlines()[0].split(": ", 1)[1]
    assert "fixture strength Likely (72)" in output
    assert "Reports to: Priya Natarajan (predicted from title hierarchy)" in output
    assert cli.main(["show", run_id, "--step", "contacts"]) == 0
    rows = {row["id"]: row for row in json.loads(capsys.readouterr().out)}
    assert {key: (row["role_status"], row["rank"], row["reports_to"], row["include_in_plan"])
            for key, row in rows.items()} == {
        "c_linh": ("confirmed", 1, "c_priya", True),
        "c_maya": ("rep-confirmed", 2, "c_james", True),
        "c_james": ("predicted", 3, "c_priya", False),
        "c_priya": ("confirmed", 4, None, False),
    }
    summary = contact_summary(run.load_trace(run_id))
    assert {row["id"] for row in summary["buying_centres"]["Connectors"]} == {"c_maya"}
    assert set(summary["direct_reports"]["c_priya"]) == {"c_linh", "c_james"}
    assert summary["missing_roles"] == [
        "Developer-productivity / platform-enablement lead", "Security / risk lead",
    ]


def test_missing_meridian_contacts_fails_loudly(tmp_path):
    trace = {"input": {"domain": "meridianbank.example"}, "mode": "offline"}
    with pytest.raises(sources.MissingSnapshot, match="Missing offline snapshot for contacts"):
        contact_research.research_contacts(trace, {"max_spend": 5}, root=tmp_path)


def test_rep_can_include_verify_and_add_contacts_without_enrichment(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, trace = run.start_trace("Meridian Bank", domain="meridianbank.example", offline=True)
    contact_research.research_contacts(trace, {"max_spend": 5})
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


def test_live_source_paths_then_offline_replay_use_only_people_title_and_url(tmp_path, monkeypatch):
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
            assert payload["urls"] == [talk]
            return reply({"results": [{"url": talk, "text": documents[talk]}]})
        assert url == "https://api.openai.com/v1/chat/completions"
        assert payload["temperature"] == 0
        assert "Do not keep" not in payload["messages"][1]["content"]
        return reply({
            "choices": [{"message": {"content": json.dumps({"contacts": extracted})}}],
            "usage": {"prompt_tokens": 500, "completion_tokens": 200},
        })

    monkeypatch.setenv("EXA_API_KEY", "test-only")
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    monkeypatch.setenv("SEC_USER_AGENT", "Fictional Test test@example.test")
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
    assert roles["Pat Test"]["reports_to"] == roles["Amelia Test"]["id"]
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline contacted the network"))
    assert research("offline")["contacts"] == live["contacts"]
