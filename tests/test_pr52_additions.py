"""Focused regression tests for PR #52 additions and Devin Review fixes."""
from datetime import date

from agent import core, evidence, report_facts, run, routing


def test_revenue_table_aligns_annual_column_and_skips_9m():
    text = (
        "### FINANCIAL OVERVIEW\n\n"
        "[redacted] 2025 9M26\n\n"
        "| Key Indicators Total Income (S$ million) | 11,575 | 13,932 | 14,294 | 13,808 | 10,398 |\n"
    )
    pages = {
        "https://www.uobgroup.com/investor-relations/factsheet-3q-2026.pdf": ("s_fs", text),
    }
    sources = [{"id": "s_fs", "type": "ir", "url": "https://www.uobgroup.com/investor-relations/factsheet-3q-2026.pdf"}]
    rev = report_facts.extract_annual_revenue(pages, sources, company_name="UOB", domain="uob.com.sg")
    assert rev is not None
    assert rev["period"] == "FY2025"
    assert rev["value"] == 13_808_000_000
    assert rev["display"] == "S$13,808 million"


def test_revenue_table_ignores_third_party_peer_financials():
    peer_text = (
        "| Peer Bank | 2024 | 2025 |\n"
        "| --- | --- | --- |\n"
        "| Total Income (S$ million) | 20,000 | 22,500 |\n"
    )
    pages = {
        "https://www.otherbank.com/investor-relations/results-2025": ("s_peer", peer_text),
    }
    sources = [{"id": "s_peer", "type": "web", "url": "https://www.otherbank.com/investor-relations/results-2025"}]
    rev = report_facts.extract_annual_revenue(pages, sources, company_name="UOB", domain="uob.com.sg")
    assert rev is None


def test_why_now_ignores_job_duties_for_outage_and_ai_but_keeps_legacy_migration():
    job_text = (
        "Posted 2026-11-16.\n"
        "The engineer will monitor systems to avoid service disruption and outage incidents.\n"
        "Candidates should explore AI tools to accelerate personal productivity.\n"
        "Own the multi-year strategy for JBoss and WebSphere application-modernisation.\n"
    )
    url = "https://uobgroup.wd3.myworkdayjobs.com/en-US/UOBExternal/job/Platform-Lead_JR100732"
    pages = {url: ("s_job", job_text)}
    sources = [{"id": "s_job", "type": "ats_job", "url": url}]
    rows = report_facts.extract_why_now(
        pages, sources, reference=date(2026, 11, 29), company_name="UOB", domain="uob.com.sg",
    )
    triggers = [row["trigger"] for row in rows]
    assert "legacy_migration_hiring" in triggers
    assert "outage" not in triggers
    assert "ai_investment" not in triggers


def test_relaxed_named_migration_accepts_dated_legacy_system_and_rejects_stale_or_undated():
    ref = date(2026, 11, 29)
    s1 = {"id": "s1", "type": "ats_job", "url": "https://uob.example/jobs/jr100732"}
    s2 = {"id": "s2", "type": "ats_job", "url": "https://uob.example/jobs/old"}
    s3 = {"id": "s3", "type": "ats_job", "url": "https://uob.example/jobs/undated"}
    current_row = (
        s1["url"], "ats_job", date(2026, 11, 16),
        "Own the roadmap for enterprise platforms including JBoss and WebSphere aligned with application-modernisation.",
        s1,
    )
    stale_row = (
        s2["url"], "ats_job", date(2025, 6, 13),
        "Modernise legacy WebSphere and JBoss middleware platforms.",
        s2,
    )
    undated_row = (
        s3["url"], "ats_job", None,
        "Modernise legacy WebSphere and JBoss middleware platforms.",
        s3,
    )
    trace = {"facts": [], "contacts": [], "sources": [s1, s2, s3], "inactive_evidence": []}
    groups, dropped = evidence.classify(trace, [current_row, stale_row, undated_row], ref)
    assert len(groups["named_migration"]) == 3

    # Stale (>12 months) and undated posts are rejected by signal_recency / rank_cards.
    assert evidence.signal_recency(date(2026, 11, 16), ref) == "current"
    assert evidence.signal_recency(date(2025, 6, 13), ref) == "stale"
    assert evidence.signal_recency(None, ref) == "undated"
    rules = evidence.load_signals_config()
    cards = evidence.rank_cards(trace, groups, dropped, ref, "legacy_enterprise", rules)
    assert len(cards) == 1
    assert cards[0]["signal"] == "named_migration"
    assert [fact["source"] for fact in trace["facts"]] == ["s1"]

    # Negative check: stale and undated posts alone produce zero active cards.
    stale_trace = {"facts": [], "contacts": [], "sources": [s2, s3], "inactive_evidence": []}
    stale_groups, stale_dropped = evidence.classify(stale_trace, [stale_row, undated_row], ref)
    assert evidence.rank_cards(stale_trace, stale_groups, stale_dropped, ref, "legacy_enterprise", rules) == []


def test_evidence_copy_strips_instructions():
    assert "Never invent" not in evidence.clean_evidence_snippet(
        "A job post lists AI coding assistant. Never invent a tool name."
    )


def test_company_partners_uob_and_mocked_live(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)

    # UOB offline replay: FPT from 2026-05-29 MOU (not on Devin partner list).
    _, uob = core.start_run("UOB", offline=True)
    uob_partners = core.company_summary(uob)["partners"]
    fpt = next((p for p in uob_partners if p["name"] == "FPT"), None)
    assert fpt is not None
    assert fpt["on_devin_partner_list"] is False
    assert fpt["devin_partner_id"] is None
    assert fpt["event_date"] == "2026-05-29"
    assert "uob-fpt-mou.page" in fpt["url"]

    # Mocked-live extraction: on-list partner (Cognizant) vs unlisted partner, and never invents.
    pages = {
        "https://acme.example/news/modernisation": (
            "s1",
            "On 2026-06-01, Acme Bank partnered with Cognizant as its systems integrator for core cloud migration. "
            "Apex Labs is the named delivery partner on the payments programme.",
        ),
        "https://acme.example/about": ("s2", "Acme Bank provides retail banking services."),
    }
    sources = [
        {"id": "s1", "type": "newsroom", "url": "https://acme.example/news/modernisation"},
        {"id": "s2", "type": "company_site", "url": "https://acme.example/about"},
    ]
    extracted = report_facts.extract_account_partners(
        pages, sources, reference=date(2026, 11, 29), company_name="Acme Bank", domain="acme.example",
    )
    by_name = {row["name"]: row for row in extracted}
    assert set(by_name) == {"Cognizant", "Apex Labs"}
    assert by_name["Cognizant"]["on_devin_partner_list"] is True
    assert by_name["Cognizant"]["devin_partner_id"] == "cognizant"
    assert by_name["Apex Labs"]["on_devin_partner_list"] is False
    assert by_name["Apex Labs"]["devin_partner_id"] is None

    # Never invents partners when none are sourced.
    empty = report_facts.extract_account_partners(
        {"https://acme.example/about": ("s2", "Acme Bank provides retail banking services.")},
        [{"id": "s2", "type": "company_site", "url": "https://acme.example/about"}],
        reference=date(2026, 11, 29), company_name="Acme Bank", domain="acme.example",
    )
    assert empty == []


def test_tech_snippet_strips_markdown_and_avoids_mid_word_cuts():
    text = "### Core Platform\n- **Standardised** deployment across **IBM WebSphere** and OpenShift clusters.\n"
    snippet = report_facts._tech_snippet(text, report_facts.TECH_PATTERNS["IBM WebSphere"])
    assert "**" not in snippet
    assert "###" not in snippet
    assert "IBM WebSphere" in snippet


def test_uob_offline_loop_end_to_end_checks_dry_run_send_and_outcome(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, trace = core.start_run("UOB", offline=True)
    assert trace["drafts"]
    assert any(c["name"] == "Devon Lim" for c in trace["paths"]["connectors"])
    first = trace["drafts"][0]
    checks = core.run_checks(run_id, contact_ids=[first["contact"]], touch=first["touch"])
    assert not any(row["result"] == "fail" for row in checks)
    ack = [row["id"] for row in checks if row["result"] == "warn"]
    sent = core.send(
        run_id, contact_ids=[first["contact"]], touch=first["touch"],
        send_mode="dry_run", approved=True, acknowledged_warnings=ack,
    )
    assert sent["send_mode"] == "dry_run"
    assert sent["outcomes"]
    outcome = core.record_outcome(run_id, first["contact"], first["touch"], status="replied", reply_tag="interested")
    assert outcome["status"] == "replied"


def test_unrelated_vacancy_sentences_do_not_trigger_named_migration():
    trace = {
        "input": {"name": "Example Bank", "domain": "examplebank.com"},
        "contacts": [], "facts": [], "sources": [], "evidence": {},
    }
    source = {"id": "s_job", "type": "careers_site", "url": "https://careers.examplebank.com/job/99"}
    docs = [(
        source["url"], "jobs", date(2026, 11, 16),
        "Our platform team runs cloud migration workshops. Required skills: WebSphere administration experience.",
        source,
    )]
    groups, _ = evidence.classify(trace, docs, date(2026, 11, 29))
    assert not groups["named_migration"]


def test_fixture_only_uob_connector_excluded_in_live_mode():
    from pathlib import Path
    from agent import routing
    from agent.config import load_yaml

    root = Path(__file__).resolve().parents[1]
    rep = load_yaml("config/connectors.yml")
    route_cfg = load_yaml("config/routing.yml")["routing"]
    target = {"id": "c_exec", "name": "Federico Burgoni", "title": "Head, Group Strategy and Transformation"}
    base_trace = {
        "input": {"name": "UOB", "domain": "uob.com.sg"},
        "contacts": [target], "facts": [], "sources": [],
    }
    live_paths, _ = routing.connector_paths(
        {**base_trace, "mode": "live"}, rep, [], date(2026, 11, 29), root, target, True, True, route_cfg,
    )
    offline_paths, _ = routing.connector_paths(
        {**base_trace, "mode": "offline"}, rep, [], date(2026, 11, 29), root, target, True, True, route_cfg,
    )
    assert not any(row["name"] == "Devon Lim" for row in live_paths)
    assert any(row["name"] == "Devon Lim" for row in offline_paths)


def test_extract_account_partners_rejects_negated_and_third_party_deals():
    pages = {
        "https://news.example.com/banks-2026": (
            "s_news",
            "2026-06-01 — DBS partnered with Infosys on core banking, while UOB reported FY25 results. "
            "UOB is not partnered with RivalSoft and denied a partnership with FakeCorp. "
            "UOB signed a memorandum of understanding with FPT on 2026-05-29 to scale AI software engineering.",
        ),
    }
    sources = [{"id": "s_news", "type": "news", "url": "https://news.example.com/banks-2026"}]
    partners = report_facts.extract_account_partners(
        pages, sources, reference=date(2026, 11, 29), company_name="UOB", domain="uob.com.sg",
    )
    names = {row["name"] for row in partners}
    assert "FPT" in names
    assert "Infosys" not in names
    assert "RivalSoft" not in names
    assert "FakeCorp" not in names


def test_extract_account_partners_splits_bullet_joined_timeline_into_one_plain_claim():
    text = (
        "2016 \u25aa UOB\u2019s Manila branch commenced operations under its new commercial banking licence, "
        "taking over the banking business from United \nOverseas Bank Philippines. \n"
        "\u25aa UOB partnered with OurCrowd, a leading global equity crowdfunding platform, to provide equity crowdfunding in Asia. \n"
    )
    url = "https://www.uobgroup.com/investor-relations/corp-factsheet.pdf"
    partners = report_facts.extract_account_partners(
        {url: ("s_fs", text)}, [{"id": "s_fs", "type": "ir", "url": url}],
        reference=date(2026, 11, 29), company_name="UOB", domain="uob.com.sg",
    )
    ourcrowd = next(row for row in partners if row["name"] == "OurCrowd")
    assert ourcrowd["claim"] == (
        "UOB partnered with OurCrowd, a leading global equity crowdfunding platform, to provide equity crowdfunding in Asia."
    )


def test_uob_offline_ourcrowd_partner_claim_is_a_plain_sentence(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    _, uob = core.start_run("UOB", offline=True)
    ourcrowd = next(p for p in uob["account_partners"] if p["name"] == "OurCrowd")
    assert ourcrowd["claim"].startswith("UOB partnered with OurCrowd")
    assert not any(mark in ourcrowd["claim"] for mark in "\u2022\u25aa")


def test_existing_partners_do_not_use_publication_date_for_a_year_only_event():
    url = "https://www.uobgroup.com/news/partners"
    recent = "2026-10-01"
    trace = {
        "input": {"name": "UOB", "domain": "uobgroup.com"},
        "research_date": "2026-11-29",
        "sources": [{"id": "s_news", "type": "newsroom", "url": url}],
        "facts": [],
    }
    claim = "In 2020, UOB partnered with Acme on payments."
    explicit = "UOB partnered with Beta on payments on September 15, 2026."
    trace["account_partners"] = report_facts.extract_account_partners(
        {url: ("s_news", f"{claim} {explicit}")}, trace["sources"],
        publication_dates={url: recent}, company_name="UOB",
    )
    assert [(row["name"], row["event_date"]) for row in trace["account_partners"]] == [
        ("Acme", None), ("Beta", "2026-09-15"),
    ]
    trace["account_partners"][0]["event_date"] = recent
    trace["facts"] = [{
        "id": "f_hook_1", "claim": "UOB partnered with Delta on payments in 2020.",
        "event_date": recent, "source": "s_news",
    }]
    assert [row["name"] for row in report_facts.account_partners(trace)] == ["Beta"]


def test_existing_partners_prefer_an_explicit_date_to_an_incidental_year():
    url = "https://www.uobgroup.com/news/partners"
    current = "UOB partnered with Acme on 2026-09-15 to renew a deal first signed in 2020."
    future = "UOB partnered with Beta on 2026-12-15 on software following a trial in 2020."
    trace = {
        "input": {"name": "UOB", "domain": "uobgroup.com"},
        "research_date": "2026-11-29",
        "sources": [{"id": "s_news", "type": "newsroom", "url": url}],
        "facts": [
            {"id": "f_hook_1", "claim": current, "event_date": "2020-01-01", "source": "s_news"},
            {"id": "f_hook_2", "claim": future, "event_date": "2020-01-01", "source": "s_news"},
        ],
    }
    assert [(row["name"], row["event_date"]) for row in report_facts.account_partners(trace)] == [
        ("Acme", "2026-09-15"),
    ]
    partners = report_facts.extract_account_partners(
        {url: ("s_news", f"{current} {future}")}, trace["sources"], reference=date(2026, 11, 29), company_name="UOB",
    )
    assert [(row["name"], row["event_date"]) for row in partners] == [("Acme", "2026-09-15")]


def test_existing_partners_infer_role_from_their_own_timeline_bullet():
    url = "https://www.uobgroup.com/news/partners"
    trace = {
        "input": {"name": "UOB", "domain": "uobgroup.com"},
        "research_date": "2026-11-29",
        "sources": [{"id": "s_news", "type": "newsroom", "url": url}],
        "facts": [],
    }
    text = (
        "UOB milestones \u25aa UOB partnered with Acme on payments "
        "\u25aa UOB partnered with Beta as its systems integrator."
    )
    trace["account_partners"] = report_facts.extract_account_partners(
        {url: ("s_news", text)}, trace["sources"], publication_dates={url: "2024-10-01"}, company_name="UOB",
    )
    assert [(row["name"], row["role"]) for row in trace["account_partners"]] == [
        ("Acme", "strategic partner"), ("Beta", "SI"),
    ]
    assert [row["name"] for row in report_facts.account_partners(trace)] == ["Beta"]


def test_existing_partners_keep_older_systems_integrator_mentions():
    url = "https://www.uobgroup.com/news/partners"
    trace = {
        "input": {"name": "UOB", "domain": "uobgroup.com"},
        "research_date": "2026-11-29",
        "sources": [{"id": "s_news", "type": "newsroom", "url": url}],
        "facts": [{
            "id": "f_hook_1", "claim": "UOB partnered with Acme as its systems integrator on 2022-05-01.",
            "event_date": "2022-05-01", "source": "s_news",
        }],
    }
    partner, = report_facts.account_partners(trace)
    assert (partner["name"], partner["role"]) == ("Acme", "SI")


def test_existing_partners_keep_older_tech_evidence_across_source_merges():
    url = "https://www.uobgroup.com/news/partners"
    trace = {
        "input": {"name": "UOB", "domain": "uobgroup.com"},
        "research_date": "2026-11-29",
        "sources": [{"id": "s_news", "type": "newsroom", "url": url}],
        "facts": [],
    }
    tech = "UOB partnered with Acme on software on 2022-05-01."
    strategic = "UOB partnered with Acme on payments on 2024-05-01."

    def extract(text):
        return report_facts.extract_account_partners(
            {url: ("s_news", text)}, trace["sources"], company_name="UOB",
        )

    for mentions in (
        extract(f"{tech} {strategic}"),
        report_facts.merge_account_partner_mentions([*extract(tech), *extract(strategic)]),
    ):
        trace["account_partners"] = mentions
        partner, = report_facts.account_partners(trace)
        assert (partner["name"], partner["claim"]) == ("Acme", tech)


def test_existing_partners_keep_tech_or_recent_sourced_relationships():
    url = "https://www.uobgroup.com/news/partners"
    trace = {
        "input": {"name": "UOB", "domain": "uobgroup.com"},
        "sources": [
            {"id": "s_clock", "type": "evidence_clock", "fetched_at": "2024-02-29T00:00:00Z"},
            {"id": "s_news", "type": "newsroom", "url": url},
        ],
        "account_partners": [
            {"name": "Acme", "role": "cloud", "claim": "Acme is a cloud partner.", "event_date": None, "url": url},
            {"name": "Beta", "role": "strategic partner", "claim": "UOB partnered with Beta.", "event_date": None, "url": url},
            {"name": "Delta", "role": "delivery partner", "claim": "Delta is a delivery partner.",
             "event_date": "2023-02-27", "url": url},
        ],
        "facts": [
            {"id": "f_hook_1", "claim": "UOB partnered with Evergreen.", "event_date": "2023-02-28", "source": "s_news"},
            {"id": "f_hook_2", "claim": "UOB partnered with Foxtrot.", "event_date": "2023-02-27", "source": "s_news"},
            {"id": "f_hook_3", "claim": "UOB partnered with Gamma on software.", "event_date": "2024-03-01", "source": "s_news"},
            {"id": "f_hook_4", "claim": "UOB partnered with Delta.", "event_date": "2023-02-27", "source": "s_news"},
            {"id": "f_hook_5", "claim": "UOB partnered with Acme.", "event_date": "2023-02-27", "source": "s_news"},
            {"id": "f_hook_6", "claim": "UOB partnered with Indigo on software.", "event_date": "2023-02-27", "source": "s_news"},
        ],
    }
    assert [(row["name"], row["role"]) for row in report_facts.account_partners(trace)] == [
        ("Acme", "cloud"), ("Delta", "delivery partner"), ("Evergreen", "strategic partner"), ("Indigo", "technology partner"),
    ]

    trace["sources"].pop(0)
    assert [row["name"] for row in report_facts.account_partners(trace)] == ["Acme", "Delta", "Gamma", "Indigo"]


def test_bullet_split_partner_claims_keep_group_level_gating():
    text = (
        "UOB partner programme \u25aa Partnered with Acme Cloud on payments. \u25aa UOB denied a partnership with FakeCorp. \n"
    )
    url = "https://news.example.com/uob-timeline"
    partners = report_facts.extract_account_partners(
        {url: ("s_news", text)}, [{"id": "s_news", "type": "news", "url": url}],
        reference=date(2026, 11, 29), company_name="UOB", domain="uob.com.sg",
    )
    assert partners == []


def test_partner_claim_drops_a_leading_bullet_glyph():
    text = "\u25aa UOB partnered with OurCrowd to provide equity crowdfunding in Asia."
    url = "https://www.uobgroup.com/about/milestones"
    partners = report_facts.extract_account_partners(
        {url: ("s_ms", text)}, [{"id": "s_ms", "type": "company_site", "url": url}],
        reference=date(2026, 11, 29), company_name="UOB", domain="uob.com.sg",
    )
    assert [row["claim"] for row in partners] == ["UOB partnered with OurCrowd to provide equity crowdfunding in Asia."]
