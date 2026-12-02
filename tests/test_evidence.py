import base64
from datetime import date

import pytest

from agent import core, drafts, evidence, evidence_sources, run, sources
from agent.config import load_signals_config


def test_manifest_snapshot_stores_redacted_text_not_base64(tmp_path, monkeypatch):
    url = "https://api.github.com/repos/example/repo/contents/package.json"
    original = '{"author":"fixture@example.test","dependencies":{"sample":"1.0.0"}}'
    encoded = base64.b64encode(original.encode()).decode()
    monkeypatch.setattr(evidence_sources, "json_request", lambda *a, **kw: {
        "status": "ok", "reason": "JSON", "data": {"encoding": "base64", "sha": "sample", "content": encoded},
    })
    trace = {"sources": []}
    recorded = evidence_sources.read_api(trace, sources.Snapshots(False, tmp_path), "github", url)
    raw = (tmp_path / trace["sources"][0]["snapshot"]).read_text(encoding="utf-8")
    assert encoded not in raw and "fixture@example.test" not in raw
    assert "[redacted]" in recorded["text"]
    assert list(evidence_sources.pinned_versions("package.json", recorded["text"])) == [("npm", "sample", "1.0.0")]
    assert evidence_sources.read_api({"sources": []}, sources.Snapshots(True, tmp_path), "github", url) == recorded
    (tmp_path / trace["sources"][0]["snapshot"]).write_text('{"status":"ok","data":{"encoding":"base64","content":""}}',
                                                         encoding="utf-8")
    with pytest.raises(sources.MissingSnapshot, match="Missing redacted manifest"):
        evidence_sources.read_api({"sources": []}, sources.Snapshots(True, tmp_path), "github", url)


def test_offline_evidence_reference_matches_the_recorded_run():
    trace = {"input": {"domain": "example.test"}, "sources": [
        {"id": "s1", "type": "company_site", "fetched_at": "2026-10-10T09:00:00+00:00"},
    ]}
    assert evidence.evidence_reference(trace, False) == date(2026, 10, 10)
    trace["sources"][0]["fetched_at"] = "2026-11-28T09:00:00+00:00"
    assert evidence.evidence_reference(trace, True) == date(2026, 10, 10)
    assert evidence.evidence_reference({"input": trace["input"], "sources": [
        {"id": "s2", "type": "company_site", "fetched_at": "2026-10-09T09:00:00+00:00"},
    ]}, True) == date(2026, 10, 9)


@pytest.mark.parametrize(("text", "expected"), [
    ("Acme announced a new office. In 2021 it migrated its billing platform. The work took a year.",
     [(date(2026, 11, 20), "Acme announced a new office."),
      (date(2021, 1, 1), "In 2021 it migrated its billing platform. The work took a year.")]),
    ("Acme announced a new office. On November 5, 2026 it launched a project. It will migrate the billing platform.",
     [(date(2026, 11, 20), "Acme announced a new office."),
      (date(2026, 11, 5), "On November 5, 2026 it launched a project. It will migrate the billing platform.")]),
    ("In Nov. 2021 Acme opened an office. It also hired engineers.\n\nAcme announced a new office.",
     [(date(2021, 11, 1), "In Nov. 2021 Acme opened an office. It also hired engineers."),
      (date(2026, 11, 20), "Acme announced a new office.")]),
])
def test_publication_contexts_inherit_only_the_nearest_date_in_the_paragraph(text, expected):
    published = [{"event_date": "2026-11-20", "quote": "Acme announced a new office."}]
    assert list(evidence.publication_contexts(text, published)) == expected


def test_only_account_owned_github_org_repos_are_read(monkeypatch):
    calls = []
    def response(trace, snapshots, kind, url):
        calls.append(url)
        if url.endswith("/orgs/other"):
            return {"login": "other", "blog": "https://other.test"}
        if url.endswith("/orgs/acme"):
            return {"login": "Acme", "blog": "https://engineering.acme.test"}
        if url.endswith("/repos/acme/owned"):
            return {"private": False, "owner": {"type": "Organization", "login": "Acme"}, "default_branch": "main"}
        if url.endswith("/repos/acme/transferred"):
            return {"private": False, "owner": {"type": "Organization", "login": "other"}, "default_branch": "main"}
        return {}
    monkeypatch.setattr(evidence_sources, "read_api", response)
    links = ["https://github.com/other/dependency", "https://github.com/acme/owned", "https://github.com/acme/transferred"]
    list(evidence_sources.github_versions({"input": {"domain": "acme.test"}}, None, links))
    assert any("/repos/acme/owned/contents/" in url for url in calls)
    assert not any("/repos/other/" in url or "/repos/acme/transferred/contents/" in url for url in calls)


def test_long_fact_excerpt_preserves_late_keyword():
    trace = {"facts": []}
    source = {"id": "source"}
    text = "Background information. " * 80 + "The core team is hiring COBOL engineers."
    fact = evidence.register_fact(trace, source, date(2026, 11, 12), text, anchor=evidence.LEGACY)
    assert "The core team is hiring COBOL engineers." in fact["claim"]
    assert len(fact["claim"]) <= 700


@pytest.mark.parametrize(("name", "domain", "sentence", "expected"), [
    ("Airwallex", "airwallex.com",
     "Airwallex is also using Gemini on Vertex AI and NotebookLM to boost engineering productivity.",
     {"Gemini", "Vertex AI", "NotebookLM"}),
    ("Acme", "acme.test", "Acme engineers use GitHub Copilot to generate tests.", {"GitHub Copilot"}),
    ("Acme", "acme.test", "Acme customers use Cursor to generate tests.", set()),
    ("Acme", "acme.test", "Acme will use Claude Code for software development.", set()),
    ("Acme", "acme.test", "Acme says Beta uses Cursor to generate tests.", set()),
    ("Acme", "acme.test", "Acme uses an SDK compatible with Gemini to generate tests.", set()),
])
def test_tech_stack_requires_explicit_account_engineering_use(name, domain, sentence, expected):
    trace = {"input": {"name": name, "domain": domain}, "sources": [], "facts": []}
    url = "https://cloud.google.com/customers/airwallex-ai"
    rows = evidence.detected_tech_stack(trace, [(url, "article", None, sentence, {})])
    assert {row["name"] for row in rows} == expected
    assert all(row["event_date"] is None and row["url"] == url
               and row["usage_status"] == "confirmed_engineering_use" for row in rows)


def test_signals_on_one_page_use_their_nearby_dates(monkeypatch):
    url = "https://acme.test/careers"
    source = {"id": "s1", "type": "careers_site", "status": "ok", "url": url}
    text = "2026-11-10 — Hiring COBOL engineers. 2026-11-08 — Hiring a Staff Platform Engineer."
    monkeypatch.setattr(evidence, "digest_pages", lambda *a, **kw: {url: (source, text)})
    calls = []

    def search(_, query, **options):
        calls.append((query, options))
        return {"status": "empty"}

    monkeypatch.setattr(evidence.ResearchSearch, "search", search)
    trace = {"input": {"domain": "acme.test", "name": "Acme"}, "research_date": "2026-11-30",
             "sources": [source], "facts": []}
    documents, _ = evidence.collect_documents(trace, sources.Snapshots(False), None)
    dated = {snippet: day.isoformat() for _, _, day, snippet, _ in documents}
    assert dated == {"2026-11-10 — Hiring COBOL engineers.": "2026-11-10",
                     "2026-11-08 — Hiring a Staff Platform Engineer.": "2026-11-08"}
    assert len(calls) == 4
    assert "modernisation" in calls[0][0] and "jobs" not in calls[0][0]
    assert "job description" in calls[1][0]
    assert "AI investments, deployments or rollouts" in calls[2][0]
    assert calls[0][1] == calls[2][1] == {
        "count": 4, "category": "news", "start_published_date": "2025-11-30",
    }


def tool_footprint(monkeypatch, text, *, url="https://acme.test/engineering"):
    monkeypatch.setattr(evidence, "digest_pages", lambda rows, *a, **kw: {
        url: (source, text) for source in rows if source["url"] == url and source["status"] == "ok"
    })
    monkeypatch.setattr(evidence.ResearchSearch, "search", lambda *a, **kw: {"status": "ok", "results": [{"url": url}]})
    monkeypatch.setattr(evidence.ResearchSearch, "contents", lambda *a: {"status": "ok"})
    monkeypatch.setattr(evidence.ResearchSite, "fetch", lambda _, page, domain: {
        "status": "ok" if page == url else "empty",
    })
    trace = {
        "input": {"domain": "acme.test", "name": "Acme"}, "sources": [], "facts": [], "contacts": [],
        "research_date": "2026-11-28", "mode": "live", "versions": {}, "totals": {},
    }
    evidence.research_evidence(trace, {"max_spend": 1})
    return core.evidence_summary(trace)["ai_footprint"]


def test_tool_inventory_outside_dated_passages_is_reported_without_adoption(monkeypatch):
    footprint = tool_footprint(
        monkeypatch, "2026-11-01 — Opened an office. 2026-11-02 — Held a meetup. Tool inventory: GitHub Copilot.",
    )
    assert footprint["tools"] == ["GitHub Copilot"]
    assert footprint["devin_position"] == "unknown"
    assert "without clear current assistant use" in footprint["devin_position_basis"]


@pytest.mark.parametrize(("text", "tools", "position"), [
    ("2026-11-01 — OtherCo uses GitHub Copilot.", [], "unknown"),
    ("2026-11-01 — Acme uses GitHub Copilot.", ["GitHub Copilot"], "complements"),
])
def test_tool_mentions_from_third_party_search_results_must_relate_to_account(monkeypatch, text, tools, position):
    footprint = tool_footprint(monkeypatch, text, url="https://news.example/articles/engineering")
    assert footprint["tools"] == tools
    assert footprint["devin_position"] == position


@pytest.mark.parametrize(("claim", "tools", "position"), [
    ("Acme will roll out GitHub Copilot.", ["GitHub Copilot"], "unknown"),
    ("Acme plans to use GitHub Copilot.", ["GitHub Copilot"], "unknown"),
    ("Acme will pilot GitHub Copilot next year.", ["GitHub Copilot"], "unknown"),
    ("Acme uses GitHub Copilot.", ["GitHub Copilot"], "complements"),
    ("Acme uses GİTHUB COPİLOT.", ["GitHub Copilot"], "complements"),
    ("GitHub Copilot is used by Acme.", ["GitHub Copilot"], "complements"),
    ("Acme uses GitHub Actions alongside GitHub Copilot in the inventory.", ["GitHub Copilot"], "unknown"),
    ("Acme uses OpenCode. Tool inventory also lists GitHub Copilot.", ["GitHub Copilot", "OpenCode"], "unknown"),
])
def test_devin_position_requires_current_use_of_the_mentioned_assistant(monkeypatch, claim, tools, position):
    footprint = tool_footprint(monkeypatch, f"2026-11-01 — {claim}")
    assert footprint["tools"] == tools
    assert footprint["devin_position"] == position
    assert ("without clear current assistant use" if position == "unknown" else "reports use") in footprint["devin_position_basis"]


def test_expired_evidence_does_not_corroborate_current_signal():
    current = ("https://example.test/jobs/cobol", "jobs", date(2026, 11, 15), "Hiring COBOL engineers.", {"id": "current"})
    expired = ("https://example.test/report", "filing", date(2020, 1, 1), "COBOL in the report.", {"id": "expired"})
    trace = {"facts": [], "contacts": []}
    cards = evidence.rank_cards(trace, {"legacy_stack_hiring": [current, expired]}, {}, date(2026, 11, 28),
                                "legacy_enterprise", load_signals_config())
    assert cards[0]["tier"] == "mid" and cards[0]["independent_sources"] == 1
    assert [fact["source"] for fact in trace["facts"]] == ["current"]


def test_live_relevance_filters_only_no_before_card_wording_and_draft_fallback(monkeypatch):
    _, trace = run.start_trace("Acme", domain="acme.test")
    reference = date(2026, 11, 28)
    trace.update(mode="live", research_date=reference.isoformat())
    trace["versions"]["model"] = "test-model"
    rows = {
        "yes": ("https://acme.test/migration", "filing", "Acme is adding regression tests for its core ledger migration."),
        "weak": ("https://example.test/hiring", "jobs", "Acme is hiring COBOL engineers."),
        "no": ("https://example.org/office", "news", "Acme opened a retail office in Singapore."),
    }
    observations = {}
    for rating, (url, kind, claim) in rows.items():
        source = {"id": rating, "url": url, "type": kind}
        trace["sources"].append(source)
        observations[rating] = (url, kind, reference, claim, source)
    evidence.register_fact(trace, trace["sources"][-1], reference, rows["no"][2], "pressure")
    industry = {"value": "Banking", "claim": "Acme is a bank.", "url": "https://acme.test/about"}
    trace["company_brief"] = {"details": {"industry": industry}}
    monkeypatch.setattr(evidence, "collect_documents", lambda *args: ([], []))
    monkeypatch.setattr(evidence, "classify", lambda *args: ({
        "named_migration": [observations["yes"], observations["no"]],
        "legacy_stack_hiring": [observations["weak"]],
    }, {}))
    monkeypatch.setattr(evidence, "append_context", lambda *args: None)
    monkeypatch.setattr(evidence, "digest_pages", lambda *args, **kwargs: {})

    def model(_snapshots, _spend, _model, prompt, inputs):
        assert inputs["account_industry"] == industry
        if prompt == evidence.RELEVANCE_PROMPT:
            assert {row["claim"] for row in inputs["results"].values()} == {row[2] for row in rows.values()}
            by_claim = {row[2]: rating for rating, row in rows.items()}
            return {"ratings": {key: by_claim[row["claim"]] for key, row in inputs["results"].items()}}
        assert [card["devin_relevance"] for card in inputs["cards"]] == ["yes", "weak"]
        assert all(rows["no"][2] != fact["claim"] for card in inputs["cards"] for fact in card["facts"])
        return {"cards": {card["signal"]: {"why_it_matters": "Review the sourced claim.",
                                          "suggested_pilot": "Confirm whether a pilot makes sense."}
                          for card in inputs["cards"]}}

    monkeypatch.setattr(evidence, "model_json", model)
    evidence.research_evidence(trace, {"max_spend": 1})

    summary = evidence.evidence_summary(trace, preserve_batch_job=False)
    strong, weak = summary["cards"]
    assert strong["independent_sources"] == 1
    assert [card["sources"][0]["devin_relevance"] for card in (strong, weak)] == ["yes", "weak"]
    assert any("rated No" in row["reason"] for row in summary["dropped"])
    assert all(row["claim"] != rows["no"][2] for row in summary["fallback_signals"])
    assert all(claim != rows["no"][2] for _, claim in drafts.company_news_facts(trace))
    assert drafts.draft_signal_metadata(summary, weak, has_facts=True)[0] == "weak"


def test_calendar_cutoff_precedes_evidence_scoring_and_corroboration():
    reference = date(2024, 3, 1)
    current = ("https://example.test/engineering", "engineering", date(2023, 3, 1),
               "Core ledger migration.", {"id": "current"})
    stale = ("https://example.test/report", "filing", date(2023, 2, 28),
             "Core ledger migration is underway.", {"id": "stale"})
    rules = load_signals_config()
    # Ordinary decay still assigns a useful score to the stale report.
    assert evidence.weighted_score("named_migration", "bounded", (reference - stale[2]).days, rules) > 2
    trace = {"facts": [], "contacts": []}
    groups = {"named_migration": [current, stale]}
    card, = evidence.rank_cards(trace, groups, {}, reference, "bounded", rules)
    assert card["tier"] == "mid" and card["independent_sources"] == 1
    assert [fact["source"] for fact in trace["facts"]] == ["current"]
    row, = evidence.inactive_signals(groups, reference)
    assert (row["recency"], row["event_date"]) == ("stale", "2023-02-28")
    assert evidence.signal_recency(date(2023, 2, 28), date(2024, 2, 29)) == "current"


def test_only_inactive_signals_leave_the_run_brief_only(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)

    def collect(trace, *_):
        docs = []
        for slug, kind, source_type, day, text in (
            ("report", "filing", "annual_report", date(2025, 11, 27), "A core ledger migration was announced."),
            ("jobs", "jobs", "careers_site", None, "Hiring COBOL engineers."),
            ("engineering", "engineering", "evidence_page", date(2026, 11, 30), "A billing system migration was announced."),
        ):
            url = f"https://uob.com.sg/{slug}"
            source = evidence.add_source(trace, source_type, url, {"status": "ok", "reason": "Test source"})
            docs.append((url, kind, day, text, source))
        return docs, set()

    monkeypatch.setattr(evidence, "collect_documents", collect)
    monkeypatch.setattr(evidence, "model_json", lambda *a, **kw: pytest.fail("Inactive evidence reached the model"))
    monkeypatch.setattr(
        drafts, "model_json",
        lambda _snaps, _spend, _model, _prompt, inputs: {
            "drafts": {
                slot["id"]: {"text": "{{fact}}\n\n{{offer}}", "subject": ""}
                for slot in inputs["slots"]
            },
        },
    )
    run_id, trace = core.start_run("UOB", offline=True)
    summary = core.evidence_summary(trace)
    assert trace["research_date"] == "2026-11-29"
    assert {row["recency"] for row in summary["inactive_evidence"]} == {"stale", "undated", "future"}
    assert not summary["cards"] and summary["signal_score"] == 0 and not summary["drafts_enabled_by_default"]
    assert trace["route"]["name"] == "brief_only"
    assert trace["drafts"]
    assert all(row["signal_strength_label"] == "Light-touch opener" for row in trace["drafts"])
    assert all("core ledger migration" not in row["text"] and "billing system migration" not in row["text"]
               for row in trace["drafts"])
    assert "claim (undated)" in core.export_run(run_id)


def test_clean_evidence_snippet_strips_markdown_and_job_board_chrome():
    raw = (
        "I’m interested # Group Business Technology Intern ## Singapore "
        "Application generator Turn this role into an interview — resume. "
        "Get past ATS filters Generate application ### Job summary UOB seeks an intern."
    )
    cleaned = evidence.clean_evidence_snippet(raw)
    assert "#" not in cleaned
    for noise in ("I’m interested", "Application generator", "Get past ATS filters", "Generate application"):
        assert noise not in cleaned
    assert "Group Business Technology Intern" in cleaned
    assert "UOB seeks an intern." in cleaned


def test_stale_saved_card_and_company_hook_cannot_trigger():
    fact = {"id": "f_hook_example", "source": "s1", "claim": "Migrate the core platform.", "event_date": "2025-11-27"}
    trace = {"sources": [{"id": "s1", "type": "company_site", "url": "https://example.test"},
                         {"id": "clock", "type": "evidence_clock", "fetched_at": "2026-11-28"}],
             "facts": [fact], "dropped_evidence": [], "deal_size": {"band": "small"},
             "evidence": [{"id": "e_named_migration", "signal": "named_migration", "tier": "top",
                           "facts": [fact["id"]], "score": 12}]}
    summary = core.evidence_summary(trace)
    assert not summary["cards"] and not summary["drafts_enabled_by_default"]
    assert summary["inactive_evidence"][0]["recency"] == "stale"
    sections = core.company_summary(trace)["sections"]
    assert not sections["Non-obvious hook"]
    assert sections["Historical context"][0]["recency"] == "stale"


def test_legacy_score_using_uncited_stale_profile_input_cannot_regenerate(tmp_path, monkeypatch, warm_sequence):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, trace = warm_sequence()
    reference = date.fromisoformat(trace.pop("research_date"))
    trace["sources"].append({"id": "s_clock", "type": "evidence_clock", "fetched_at": reference.isoformat()})
    trace.pop("inactive_evidence")
    source = {"id": "s_jobs", "url": "https://example.test/jobs", "type": "careers_site"}
    trace["sources"].append(source)
    current = (source["url"], "jobs", date(2026, 11, 15), "Hiring a software engineer.", source)
    stale = ("https://example.test/news", "article", date(2025, 9, 15),
             "The company raised its Series A funding.", {"id": "s_funding"})
    rules = load_signals_config()
    groups = {"eng_hiring": [current]}
    assert evidence.profile_for([current]) == "bounded"
    assert evidence.profile_for([current, stale]) == "early_startup"
    trace["evidence"] = evidence.rank_cards(trace, groups, {}, reference, "early_startup", rules)
    assert trace["evidence"][0]["score"] >= rules["outreach_cutoff"]
    core.save_trace(trace)
    monkeypatch.setattr(drafts, "model_json", lambda *a, **kw: pytest.fail("Legacy score reached draft generation"))
    summary = core.evidence_summary(trace)
    assert not summary["cards"] and summary["signal_score"] == 0
    assert "Rerun research" in summary["verdict"]
    assert summary["inactive_evidence"][0]["recency"] == "current"
    assert not core.regenerate(run_id)


def test_evidence_uses_dated_source_not_fetch_date_and_rejects_mirrors():
    rules = load_signals_config()
    assert evidence.weighted_score("new_tech_eng_leader", "legacy_enterprise", 60, rules) == 30
    assert evidence.weighted_score("new_tech_eng_leader", "legacy_enterprise", 90, rules) == 15
    assert evidence.weighted_score("new_tech_eng_leader", "legacy_enterprise", 181, rules) == 0
    assert evidence.weighted_score("new_tech_eng_leader", "legacy_enterprise", 60, rules, security=True) == 9.99
    assert evidence.weighted_score("funding", "early_startup", 90, rules) == 10
    assert evidence.weighted_score("funding", "bounded", 0, rules) == 0
    day = date(2026, 7, 1)
    text = "2026-07-01 The core systems team is hiring COBOL engineers."
    source = {"id": "s1", "fetched_at": "2026-11-28"}
    first = ("https://uob.com.sg/careers/cobol?id=1", "jobs", day, text, source)
    mirror = ("https://example.com/news/mirror", "article", day, text, source)
    groups = {"legacy_stack_hiring": [first, mirror]}
    cards = evidence.rank_cards({"facts": [], "contacts": []}, groups, {}, date(2026, 11, 28), "legacy_enterprise", rules)
    assert [(card["tier"], card["score"]) for card in cards] == [("mid", 11.22)]


def test_ats_parses_all_three_boards_and_offline_refuses_missing_snapshot(tmp_path, monkeypatch):
    links = ["https://job-boards.greenhouse.io/acme", "https://jobs.lever.co/acme", "https://jobs.ashbyhq.com/acme"]
    fixtures = {
        "boards-api.greenhouse.io": {"jobs": [{"absolute_url": links[0] + "/jobs/1", "updated_at": "2026-05-01T12:00Z", "content": "COBOL"}]},
        "api.lever.co": [{"hostedUrl": links[1] + "/1", "publishedAt": "2026-05-02", "descriptionPlain": "Java 8"}],
        "api.ashbyhq.com": {"jobs": [{"jobUrl": links[2] + "/1", "publishedAt": "2026-05-03", "descriptionPlain": "AngularJS"}]},
    }
    monkeypatch.setattr(evidence_sources, "json_request", lambda url, **kw: {
        "status": "ok", "reason": "JSON response", "data": fixtures[sources.host(url)],
    })
    observed = list(evidence_sources.ats_jobs({"sources": []}, sources.Snapshots(False, tmp_path), links))
    assert [row[3] for row in observed] == ["AngularJS", "COBOL", "Java 8"]
    monkeypatch.setattr(evidence_sources, "json_request", lambda *a, **kw: pytest.fail("ATS replay used network"))
    offline = sources.Snapshots(True, tmp_path)
    assert list(evidence_sources.ats_jobs({"sources": []}, offline, links)) == observed
    with pytest.raises(sources.MissingSnapshot, match="greenhouse"):
        list(evidence_sources.ats_jobs({"sources": []}, offline, ["https://job-boards.greenhouse.io/absent"]))


def test_public_manifests_only_parse_recognizable_versions():
    assert list(evidence_sources.pinned_versions("requirements.txt", "requests==2.4.1\nflask>=2.0")) == [
        ("pypi", "requests", "2.4.1"),
    ]
    assert list(evidence_sources.pinned_versions("package.json", '{"dependencies":{"angular":"1.8.2"}}')) == [
        ("npm", "angular", "1.8.2"),
    ]
