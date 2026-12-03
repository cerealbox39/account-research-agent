"""Executable checks. Prompt-only guidance is not claimed here."""
from datetime import date

from lint.cases import match_case
from lint.drafting import lint_draft
from lint.dry_run import ACCOUNT, PEOPLE, STARTER_RULES, catalog, run_dry_run
from lint.feedback import apply_feedback, fresh_preferences
from lint.people import lint_person_card
from lint.qualify import qualify_all, qualify_candidate
from lint.rules_text import enforceable, word_limit
from lint.tracking import mark_delivered, scan_media


def test_word_limit_matches_the_app_parser():
    assert word_limit("Maximum first-email word count: 90") == 90
    assert word_limit("first emails under 80 words") == 79
    assert word_limit("Keep my emails under 80 words") is None
    assert enforceable("Do not use the phrase \"digital transformation journey\".")
    assert not enforceable("Be more punchy.")


def test_job_clause_blanks_and_generic_posting_is_rejected():
    account = {"name": "DBS", "domain": "dbs.com"}
    posting = {
        "id": "job_fresh",
        "kind": "job_posting",
        "company_name": "DBS",
        "role_title": "Platform engineer",
        "claim": "DBS is hiring a platform engineer to work on code migrations.",
        "quote": "Own code migrations and regression tests for the platform.",
        "url": "https://www.dbs.com/careers/platform-engineer",
        "event_date": "2026-11-20",
        "date_checked": "2026-12-02",
    }
    fresh = qualify_candidate(posting, account, reference=date(2026, 12, 2))
    assert fresh["status"] == "accepted" and fresh["copy_clause"] and "platform engineer" in fresh["copy_clause"]
    stale_clause = qualify_candidate({
        **posting,
        "id": "job_old",
        "event_date": "2026-10-01",
        "url": "https://www.dbs.com/careers/platform-engineer-older",
    }, account, reference=date(2026, 12, 2))
    assert stale_clause["status"] == "accepted" and stale_clause["copy_clause"] is None
    assert "blanked" in stale_clause["note"]
    mismatch = qualify_candidate({
        "id": "job_other",
        "kind": "job_posting",
        "company_name": "OCBC",
        "role_title": "Platform engineer",
        "claim": "OCBC is hiring a platform engineer for a code migration.",
        "quote": "OCBC is hiring a platform engineer for a code migration.",
        "url": "https://www.ocbc.com/careers/platform-engineer",
        "event_date": "2026-11-20",
        "date_checked": "2026-12-02",
    }, account, reference=date(2026, 12, 2))
    assert mismatch["status"] == "rejected" and mismatch["copy_clause"] is None


def test_buying_intent_is_rejected():
    row = qualify_candidate({
        "id": "intent",
        "kind": "timing_trigger",
        "company_name": "DBS",
        "title": "Chief Information Officer",
        "claim": "DBS named a CIO.",
        "quote": "DBS named a CIO.",
        "url": "https://www.dbs.com/example",
        "effective_start": "2026-11-20",
        "date_checked": "2026-12-02",
        "buying_intent": "ready to buy",
    }, {"name": "DBS", "domain": "dbs.com"}, reference=date(2026, 12, 2))
    assert row["status"] == "rejected"
    assert "budget" in row["reject_reason"].casefold() or "buying" in row["reject_reason"].casefold()


def test_case_order_is_industry_and_use_case_then_use_case_then_industry():
    rows = catalog()
    payment = match_case(rows, industry="finance", subsector="banking", use_cases=["integration"], context="payment provider", account_names=["DBS"])
    assert payment["name"] == "EBANX"
    migration = match_case(rows, industry="finance", subsector="banking", use_cases=["migration"], context="ETL data pipeline", account_names=["DBS"])
    assert migration["name"] == "Nubank"
    assert match_case(rows, industry="finance", subsector="banking", use_cases=["integration"], context="payment", account_names=["DBS"], include=False) is None


def test_person_card_rejects_a_workforce_label():
    assert lint_person_card({"name": "Customer service officers using CSO Assistant", "title": "Staff"}) == "name"
    assert lint_person_card({"name": "Derrick Goh", "title": "Group Chief Operating Officer"}) is None


def test_one_off_does_not_stick_and_unverified_correction_is_not_a_fact():
    prefs, rules, claims = fresh_preferences(), [], [{"id": "c1", "claim": "Old", "status": "eligible"}]
    prefs, rules, claims, once = apply_feedback(prefs, rules, claims, {"id": "once", "kind": "one_off", "text": "Shorter this time."})
    assert once["applied"] is False and prefs["revision"] == 1 and rules == []
    before = len(claims)
    prefs, rules, claims, corr = apply_feedback(prefs, rules, claims, {
        "id": "fix", "kind": "research_correction", "fact_id": "c1",
        "text": "Use a different figure.", "proposed_claim": "The figure is 10.", "source_verified": False,
    })
    assert corr["promoted"] is False
    assert len(claims) == before
    assert claims[0]["status"] == "pending_review"
    vague_prefs, vague_rules, _, vague = apply_feedback(prefs, rules, claims, {
        "id": "soft", "kind": "preference", "text": "Be more punchy.", "rule": "Be more punchy.",
    })
    assert vague["executable"] is False
    assert vague_rules[-1]["kind"] == "soft"
    assert vague_prefs["tone"] == "conversational"


def test_dry_run_covers_the_requested_path():
    report = run_dry_run()
    assert report["issues_v1"] == []
    assert report["issues_v2"] == []
    assert report["issues_final"] == []
    assert report["record_issues"] == []
    assert report["lead_before"] == "sig_memo"
    assert report["lead_after"] == "sig_stripe"
    assert "Stripe" in report["draft_v3"]["text"]
    assert "credit memo" not in report["draft_v3"]["text"].casefold()
    assert report["words"]["v2"] > 79 and report["words"]["v2"] <= 90
    assert report["words"]["v3"] <= 79
    assert report["preferences"]["depth"] == "tldr"
    assert report["preferences"]["tone"] == "conversational"
    assert report["preferences"]["include_case_studies"] is True
    assert report["one_off"]["applied"] is False
    assert report["promoted_claims"] == []
    assert report["issues_bad"]
    assert report["signal_lookup"]["sig_careers"]["status"] == "rejected"
    assert report["signal_lookup"]["sig_stripe"]["status"] == "accepted"
    assert report["signal_lookup"]["sig_eugene_start"]["status"] == "rejected"
    assert report["warm"]["next"] == "cold"
    joy = report["media_first"]["fresh"][0]
    assert joy["quotes"] == []
    assert "transcript" in joy["limitation"].casefold()
    assert report["media_first"]["gaps"] and report["media_second"]["gaps"]
    assert report["media_second"]["duplicates"] == ["media_joy"]
    assert not any(not row.get("rejected") for row in report["media_second"]["fresh"])
    fixture = report["leader_fixture"]
    announce = fixture["announcement_loses_to_effective_start"]
    # Effective start (92 days) wins over the announcement (12 days): decayed, not full weight.
    assert announce["status"] == "accepted" and announce["age_basis"] == "effective_start"
    assert announce["weight"] == 0.25 and announce["buying_intent"] is None
    assert fixture["connected_trigger"]["can_lead"] is True
    assert fixture["connected_trigger"]["buying_intent"] is None
    assert fixture["unconnected_trigger"]["can_lead"] is False
    # Brie, 3 Dec: a new CISO is a timing trigger like a new CTO or CIO.
    assert fixture["ciso_trigger"]["status"] == "accepted" and fixture["ciso_trigger"]["can_lead"] is True


def test_a_new_banned_phrase_fails_the_next_draft_and_keeps_older_rules():
    report = run_dry_run()
    prefs, rules, claims, saved = apply_feedback(
        report["preferences"], report["rules"], report["claims"],
        {"id": "fb_ban", "kind": "preference", "text": "Stop saying journey.",
         "rule": 'Do not use the phrase "digital transformation journey".'},
    )
    assert saved["executable"] is True
    assert any(row["text"] == "first emails under 80 words" and row["enabled"] for row in rules)
    assert prefs["lengths"]["first_email_max_words"] == 79
    assert prefs["depth"] == "tldr" and prefs["tone"] == "conversational"
    draft = dict(report["draft_v3"])
    draft["text"] = draft["text"].replace(
        "If that work is taking time from roadmap work, Devin could help free up engineering capacity.",
        "If that work is a digital transformation journey, Devin could help free up engineering capacity.",
    )
    errors = lint_draft(
        draft, facts=claims, signals=report["signals"], people=PEOPLE, rules=rules,
        catalog=catalog(), account=ACCOUNT, use_cases=["integration"], context="payment", preferences=prefs,
    )
    assert any("digital transformation journey" in item for item in errors)


def test_specificity_blank_and_excluded_fact():
    draft = {
        "id": "blank",
        "recipient_id": "p_derrick",
        "channel": "email",
        "kind": "first_email",
        "subject": "A question for DBS",
        "text": (
            "Hi Derrick,\n\nIs the published Stripe work a priority for your teams this year?\n\n"
            "I work with engineering leaders on recurring work such as integrations, migrations and upgrades, "
            "where Devin takes the ticket and your engineers review each pull request before it merges.\n\n"
            "If integration work is competing with roadmap work, where would extra engineering capacity "
            "help operations and transformation most?\n\nBest,"
        ),
        "fact_ids": ["c_stripe"],
        "signal_id": "sig_stripe",
        "personalised_line": "",
        "include_case_study": False,
    }
    report = run_dry_run()
    errors = lint_draft(
        draft, facts=report["claims"], signals=report["signals"], people=PEOPLE, rules=STARTER_RULES,
        catalog=catalog(), account=ACCOUNT, use_cases=["integration"], context="payment",
    )
    assert errors == []


def test_scan_does_not_call_a_gap_no_news():
    items = [{
        "id": "x1", "kind": "x_post", "source_checked": False, "gap": "X was not checked.",
    }]
    first = scan_media(items, ACCOUNT, reference="2026-12-02", delivered_ids=[])
    assert first["gaps"] and first["fresh"] == []
    assert mark_delivered([], first) == []
