"""Focused regression tests for PR #52 additions and Devin Review fixes."""
from datetime import date

from agent import approval, core, evidence, report_facts, run, routing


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


def test_meridian_copy_fixes_strip_instructions_and_keep_batch_job(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    _, trace = core.start_run("Meridian Bank", offline=True)
    summary = core.evidence_summary(trace)
    for row in summary["ai_footprint"]["sources"]:
        assert "Never invent" not in row["claim"]
    assert "Never invent" not in evidence.clean_evidence_snippet(
        "A job post lists AI coding assistant. Never invent a tool name."
    )
    migration = next(card for card in summary["cards"] if card["signal"] == "named_migration")
    assert "batch job" in migration["suggested_pilot"].lower()
    assert "the job that" not in migration["suggested_pilot"].lower()
    assert "batch job" in migration["why_it_matters"].lower()
    for draft in trace["drafts"]:
        assert "the job that" not in draft["text"].lower()


def test_company_partners_meridian_uob_and_mocked_live(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)

    # Meridian offline replay: Northstar Digital (not on Devin partner list).
    _, mer = core.start_run("Meridian Bank", offline=True)
    mer_partners = core.company_summary(mer)["partners"]
    northstar = next((p for p in mer_partners if p["name"] == "Northstar Digital"), None)
    assert northstar is not None
    assert northstar["role"] == "delivery partner"
    assert northstar["on_devin_partner_list"] is False
    assert northstar["devin_partner_id"] is None
    assert northstar["url"] and northstar["event_date"] == "2026-05-12"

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
