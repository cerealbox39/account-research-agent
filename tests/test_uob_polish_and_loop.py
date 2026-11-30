from pathlib import Path

import pytest

from agent import cli, core, drafts, run, sources
from agent.company import company_summary
from agent.evidence import evidence_summary
from agent.outreach_copy import MIGRATION_FOLLOW_UP, ROLE_LED_FIRST_EMAIL, outreach_lines

PRESET_TAGS = (
    "too long",
    "wrong person",
    "weak evidence",
    "wrong angle",
    "don't lead with security",
)


def _isolate(monkeypatch, tmp_path):
    for relative in ("rules/rep-rules.md", "knowledge/positioning.md"):
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((core.ROOT / relative).read_bytes())
    for module in (core, drafts, run):
        monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("Offline replay accessed network")))


def test_uob_drafts_role_led_intro_and_full_sequence(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    run_id, trace = core.start_run("UOB", offline=True)

    by_contact = {}
    for row in trace["drafts"]:
        by_contact.setdefault(row["contact"], []).append(row)

    assert len(by_contact) == 2
    for contact_id, seq in by_contact.items():
        channels = [row["channel"] for row in seq]
        days = [row["day"] for row in seq]
        assert channels[0] == "email" and days[0] == 0
        assert "linkedin" in channels, f"Missing LinkedIn touch for {contact_id}"
        assert 7 in days and seq[-1]["channel"] == "email", f"Missing Day 7 email for {contact_id}"
        assert len(seq) >= 3

        day0 = seq[0]
        assert day0["cold_template"] == ROLE_LED_FIRST_EMAIL
        assert day0["subject"] == "Legacy application modernisation at UOB"
        assert day0["subject"] not in day0["text"]
        assert day0["facts_used"]
        if day0["recipient"] == "Federico Burgoni":
            assert day0["text"] == (
                "Hi Federico,\n\n"
                "Given your role leading Group Strategy and Transformation at UOB, I thought Devin might be relevant "
                "to your JBoss and Websphere application modernisation plans.\n\n"
                "Devin is an AI software engineer that helps take legacy migration work off your team’s plate, "
                "from updating code to running tests.\n\n"
                "Itaú Unibanco used Devin to analyse legacy services and rewrite them from .NET to Java.\n\n"
                "If JBoss or WebSphere modernisation is on your roadmap, would you be open to a 15-minute intro?\n\n"
                "Best,\nBrie"
            )
        else:
            assert day0["text"].startswith("Hi Lawrence,\n\nI thought Devin might be relevant to UOB’s")

        day7 = next(row for row in seq if row["day"] == 7 and row["channel"] == "email")
        assert day7["cold_template"] == MIGRATION_FOLLOW_UP
        assert day7["subject"] == "A small Devin pilot at UOB"
        assert "JBoss or WebSphere modernisation, Devin could start with one small change" in day7["text"]
        assert "Cross-border income" not in day7["text"]
        assert day0["facts_used"][0] == day7["facts_used"][0]
        assert day7["text"].count("?") == 1
        if day7.get("template_id") == "T06_last_touch_referral":
            assert "Is there someone else who owns that work?" in day7["text"]
        for draft, slug, name in ((day0, "itau", "Itaú Unibanco"), (day7, "nubank", "Nubank")):
            proof = draft["proof"]
            assert proof["name"] == name
            assert proof["fact_id"] in draft["facts_used"]
            cited = drafts.evidence_facts(trace)[proof["fact_id"]]
            assert cited["url"] == f"https://devin.ai/customers/{slug}"
            assert cited["claim"] in draft["text"]
            results = core.run_checks(run_id, contact_ids=[contact_id], touch=draft["touch"])
            assert not [check for check in results if check["result"] == "fail"]

    checks = core.run_checks(run_id)
    assert [row["id"] for row in checks if row["result"] == "fail"] == []
    by_id = {row["id"]: row["result"] for row in checks}
    assert by_id["sourced_claims"] == "pass"
    assert by_id["verified_numbers"] == "pass"


def test_role_confirmation_preserves_the_saved_account_only_opener(monkeypatch, tmp_path):
    from agent.contacts import verify_contact

    _isolate(monkeypatch, tmp_path)
    run_id, trace = core.start_run("UOB", offline=True)
    draft = next(row for row in trace["drafts"] if row["kind"] == "first_email" and row["recipient"] == "Lawrence Goh")
    verify_contact(trace, draft["contact"])
    assert outreach_lines(trace, draft)["cold_opener"].startswith("Given your role")
    core.save_trace(trace)
    checks = {row["id"]: row["result"] for row in core.run_checks(run_id, contact_ids=[draft["contact"]], touch=draft["touch"])}
    assert checks["sourced_claims"] == "pass"


def test_role_led_format_adapts_to_cited_work_at_another_account(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    _, trace = core.start_run("UOB", offline=True)
    draft = next(row for row in trace["drafts"] if row.get("cold_template") == ROLE_LED_FIRST_EMAIL)
    trace["input"]["name"] = "Example Co"
    fact = next(row for row in trace["facts"] if row["id"] == draft["facts_used"][0])
    for claim, topic, roadmap in (
        ("Example Co announced a payments migration.", "Payments migration", "payments migration"),
        ("Drive the modernization of consumer banking platforms through the adoption of cloud, microservices, and modern APIs.",
         "Modernising consumer banking platforms", "modernising consumer banking platforms"),
        ("Application Platform Strategy & Roadmap: Lead the modernisation of WebLogic applications.",
         "Legacy application modernisation", "WebLogic modernisation"),
        ("Example Co announced a migration from JBoss to OpenShift.", "Migration from JBoss to OpenShift",
         "the migration from JBoss to OpenShift"),
        ("Example Co announced a migration from JBoss to Kubernetes with support from the OpenShift team.",
         "Migration from JBoss to Kubernetes", "the migration from JBoss to Kubernetes"),
        ("Example Co announced a migration from IBM WebSphere to a managed Kubernetes cluster.",
         "Migration from WebSphere to Kubernetes", "the migration from WebSphere to Kubernetes"),
    ):
        fact["claim"] = claim
        lines = outreach_lines(trace, draft)
        assert lines["cold_subject"] == f"{topic} at Example Co"
        assert " at Example Co," in lines["cold_opener"]
        assert lines["cold_cta"] == f"If {roadmap} is on your roadmap, would you be open to a 15-minute intro?"
        if claim.startswith("Drive"):
            assert "scoped application change" in lines["cold_offer"]
            assert "Drive the modernization" not in lines["cold_opener"]
        assert "cold_opener" not in outreach_lines(trace, {**draft, "facts_used": []})
    for claim in ("Example Co has not announced a payments migration.", "Example Co announced a migration.",
                  "Example Co announced a migration from JBoss to a private cloud that also runs Kubernetes.",
                  "Application Platform Strategy & Roadmap: Maintain JBoss and WebSphere instances."):
        fact["claim"] = claim
        assert "cold_opener" not in outreach_lines(trace, draft)


def test_role_led_email_falls_back_if_the_topic_would_lead_with_regulation(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    _, trace = core.start_run("UOB", offline=True)
    draft = next(row for row in trace["drafts"] if row.get("cold_template") == ROLE_LED_FIRST_EMAIL)
    fact_id = draft["facts_used"][0]
    fact = next(row for row in trace["facts"] if row["id"] == fact_id)
    fact["claim"] = "UOB announced a regulatory reporting migration."
    slot = {key: draft[key] for key in drafts.SEQUENCE_FIELDS if key in draft}
    slot["fact"] = (fact_id, fact["claim"])
    contact = next(row for row in trace["contacts"] if row["id"] == draft["contact"])
    monkeypatch.setattr(drafts, "request_draft_choices", lambda *_: {slot["id"]: ("{{fact}}\n\n{{offer}}", "", "cached")})
    row, = drafts.generated_drafts(
        trace, contact, [slot], None, drafts.evidence_facts(trace), None, "", {"hard": [], "soft": []},
        drafts.settings_for(), None, None,
    )
    assert row.get("cold_template") != ROLE_LED_FIRST_EMAIL
    assert not drafts.SECURITY_LEAD.search(row["subject"])


def test_migration_email_can_reuse_a_sourced_version_without_sentence_punctuation(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    run_id, trace = core.start_run("UOB", offline=True)
    first = next(row for row in trace["drafts"] if row["kind"] == "first_email")
    fact = next(row for row in trace["facts"] if row["id"] == first["facts_used"][0])
    fact["claim"] = "Application Platform Roadmap: Lead the modernisation of applications running on Java 8."
    slot = {key: first[key] for key in drafts.SEQUENCE_FIELDS if key in first}
    slot["fact"] = (fact["id"], fact["claim"])
    contact = next(row for row in trace["contacts"] if row["id"] == first["contact"])
    monkeypatch.setattr(drafts, "request_draft_choices", lambda *_: {slot["id"]: ("{{fact}}\n\n{{offer}}", "", "cached")})
    generated, = drafts.generated_drafts(
        trace, contact, [slot], None, drafts.evidence_facts(trace), None, "", {"hard": [], "soft": []},
        drafts.settings_for(), None, None,
    )
    assert generated["cold_template"] == ROLE_LED_FIRST_EMAIL
    assert "Java 8 application modernisation" in generated["text"]
    assert generated["proof"]["name"] == "Itaú Unibanco"
    first.update(generated)
    core.save_trace(trace)
    results = {row["id"]: row["result"] for row in core.run_checks(run_id, contact_ids=[first["contact"]], touch=first["touch"])}
    assert results["sourced_claims"] == results["verified_numbers"] == "pass"
    assert drafts.unverified_numbers("Java 11 and 8%, not 12.5% or 1,000.", "", "Java 8. Metrics: 12.5% and 1,000.") == {"11", "8%"}


@pytest.mark.parametrize(("change", "failed_check"), [
    (lambda text: text.replace("15-minute", "20-minute"), "verified_numbers"),
    (lambda text: text.replace("legacy migration work", "15 legacy migrations"), "verified_numbers"),
    (lambda text: text.replace("Group Strategy", "Group Finance"), "sourced_claims"),
    (lambda text: text.replace("Best,\nBrie", "Brie\nBest,"), "sourced_claims"),
])
def test_role_led_email_does_not_exempt_unapproved_edits(monkeypatch, tmp_path, change, failed_check):
    _isolate(monkeypatch, tmp_path)
    run_id, trace = core.start_run("UOB", offline=True)
    draft = next(row for row in trace["drafts"] if row["kind"] == "first_email" and row["recipient"] == "Federico Burgoni")
    core.edit_draft(run_id, draft["contact"], "email", draft["touch"], text=draft["text"])
    edited = change(draft["text"])
    if failed_check == "verified_numbers":
        with pytest.raises(ValueError, match="number not present"):
            core.edit_draft(run_id, draft["contact"], "email", draft["touch"], text=edited)
    draft["text"] = edited
    core.save_trace(trace)
    checks = {row["id"]: row["result"] for row in core.run_checks(run_id, contact_ids=[draft["contact"]], touch=draft["touch"])}
    assert checks[failed_check] == "fail"


@pytest.mark.parametrize("day", [0, 7])
@pytest.mark.parametrize("edit", ["uncited", "fabricated", "metric"])
def test_customer_example_must_match_its_cited_study(monkeypatch, tmp_path, day, edit):
    _isolate(monkeypatch, tmp_path)
    run_id, trace = core.start_run("UOB", offline=True)
    draft = next(row for row in trace["drafts"] if row["channel"] == "email" and row["day"] == day)
    case_id = draft["proof"]["fact_id"]
    case_copy = drafts.evidence_facts(trace)[case_id]["claim"]
    if edit == "uncited":
        draft["facts_used"].remove(case_id)
    elif edit == "fabricated":
        draft["text"] = draft["text"].replace(case_copy, case_copy + " The team retired all production services.")
    else:
        draft["text"] = draft["text"].replace(case_copy, case_copy + " The team saved 40%.")
    core.save_trace(trace)
    checks = {row["id"]: row["result"] for row in core.run_checks(run_id, contact_ids=[draft["contact"]], touch=draft["touch"])}
    assert checks["sourced_claims"] == "fail"
    if edit == "metric":
        assert checks["verified_numbers"] == "fail"


def test_migration_drafts_do_not_invent_examples_when_no_case_is_available(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    monkeypatch.setattr(drafts, "migration_cases", lambda _: iter(()))
    _, trace = core.start_run("UOB", offline=True)
    for draft in trace["drafts"]:
        if draft["channel"] == "email" and draft["day"] in {0, 7}:
            assert "Devin" in draft["text"]
            assert draft["proof"] is None
            assert not any(key.startswith("f_proof_") for key in draft["facts_used"])


@pytest.mark.parametrize("edited_case", [False, True])
def test_migration_follow_up_uses_delivered_first_email_topic(monkeypatch, tmp_path, edited_case):
    _isolate(monkeypatch, tmp_path)
    run_id, trace = core.start_run("UOB", offline=True)
    first = next(row for row in trace["drafts"] if row["kind"] == "first_email")
    if edited_case:
        facts = drafts.evidence_facts(trace)
        follow_up = next(row for row in trace["drafts"] if row["day"] == 7 and row["contact"] == first["contact"])
        first_case, edited_case_id = first["proof"]["fact_id"], follow_up["proof"]["fact_id"]
        first["text"] = first["text"].replace(facts[first_case]["claim"], facts[edited_case_id]["claim"])
        first["facts_used"] = [first["facts_used"][0], edited_case_id]
        core.save_trace(trace)
    core.record_outcome(run_id, first["contact"], first["touch"], status="sent")

    def choices(_snapshots, _spend, _model, _prompt, inputs, *_args):
        return {slot["id"]: ("{{fact}}\n\n{{offer}}", "", "cached") for slot in inputs["slots"]}

    monkeypatch.setattr(drafts, "request_draft_choices", choices)
    rows = core.regenerate(run_id, contact_id=first["contact"])
    follow_up = next(row for row in rows if row["day"] == 7 and row["channel"] == "email")
    assert follow_up["facts_used"][0] == first["facts_used"][0]
    assert follow_up["proof"]["name"] == ("Itaú Unibanco" if edited_case else "Nubank")
    assert "JBoss or WebSphere modernisation" in follow_up["text"]


def test_uob_research_evidence_inactive_and_held_warm_path_wording(monkeypatch, tmp_path, capsys):
    _isolate(monkeypatch, tmp_path)
    assert cli.main(["run", "UOB", "--offline"]) == 0
    out = capsys.readouterr().out

    assert "Weak warm path: Devon Lim (held)" in out
    assert "Warm path checked: none_found" not in out
    assert "Application Platform Strategy & Roadmap:" not in out
    assert "Devin position: unknown" in out
    assert "Devin position: replaces" not in out

    run_id, trace = core.start_run("UOB", offline=True)
    cs = company_summary(trace)
    ev = evidence_summary(trace)

    assert cs["why_now"]
    assert all("Application Platform Strategy & Roadmap:" not in r["text"] for r in cs["why_now"])
    for sec in ("What they build", "How engineering is organised", "Current pressure", "Non-obvious hook"):
        assert cs["sections"][sec], f"Expected dated sourced fact for {sec}"

    why_now_claims = {r["text"].casefold() for r in cs["why_now"]}
    hook_claim = cs["sections"]["Non-obvious hook"][0]["claim"].casefold()
    assert hook_claim not in why_now_claims
    assert "fpt" not in hook_claim

    card = ev["cards"][0]
    assert "ensures that enterprise application platforms remain aligned" not in card["why_it_matters"]
    assert "JBoss/WebSphere" in card["suggested_pilot"] and "OpenShift" in card["suggested_pilot"]
    assert ev["ai_footprint"]["devin_position"] == "unknown"
    assert ev["inactive_evidence"]
    for row in ev["inactive_evidence"]:
        assert row["claim"].startswith("Job listing:")
        assert len(row["claim"]) <= 160
        assert "Our hist" not in row["claim"]


def test_uob_offline_feedback_all_preset_tags_and_full_loop_regenerate(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    run_id, trace = core.start_run("UOB", offline=True)
    contacts = sorted({row["contact"] for row in trace["drafts"]})
    assert len(contacts) == 2

    # Dry-run send touch 1 for first contact and record Interested reply
    first_contact = contacts[0]
    checks = core.run_checks(run_id, contact_ids=[first_contact], touch=1)
    warns = [row["id"] for row in checks if row["result"] == "warn"]
    sent = core.send(run_id, contact_ids=[first_contact], touch=1, acknowledged_warnings=warns)
    assert sent["exports"]
    outcome = core.record_outcome(run_id, first_contact, 1, status="Replied", reply_tag="Interested")
    assert outcome["reply_tag"] == "Interested"

    # All 5 preset feedback tags replay offline for both contacts with empty text
    too_long_candidate = None
    for cid in contacts:
        for tag in PRESET_TAGS:
            fb = core.submit_feedback(run_id, contact_id=cid, tags=[tag], text="")
            cands = fb if isinstance(fb, list) else fb.get("candidates", [])
            if tag == "too long" and too_long_candidate is None and cands:
                too_long_candidate = cands[-1]["id"]

    assert too_long_candidate is not None
    listed = core.list_rules(run_id=run_id)
    assert any(c["id"] == too_long_candidate for c in listed["candidates"])
    approved = core.approve_rule(too_long_candidate, run_id=run_id)
    assert approved["status"] == "approved"

    regenerated = core.regenerate(run_id)
    reg_drafts = regenerated["drafts"] if isinstance(regenerated, dict) else regenerated
    assert len(reg_drafts) >= 6


def test_plain_fact_opener_does_not_turn_maintenance_duty_into_modernisation():
    from agent.outreach_copy import plain_fact_opener

    maintenance = {
        "claim": "Application Support: Maintain JBoss and WebSphere instances in production.",
        "event_date": "2026-11-16",
        "url": "https://example.com/jobs/123",
    }
    assert "modernise" not in plain_fact_opener(maintenance, "UOB").casefold()


def test_company_fallback_skips_historical_event_years(monkeypatch):
    from agent import company
    from agent.sources import Snapshots, Spend

    monkeypatch.setattr(company, "model_json", lambda *a, **kw: {"facts": []})
    pages = {
        "https://uob.com.sg/news/2026-update": (
            "s_1",
            "Published 7 August 2026. In 2021, UOB faced margin pressures across regional markets. "
            "In 2026, UOB expanded its digital banking platforms across ASEAN.",
        )
    }
    facts = company.extract_company_facts(
        "uob.com.sg", pages, Snapshots(True), Spend(1.0), "gpt-4o-mini",
        account_name="UOB", publication_dates={},
    )
    claims = [f["claim"] for f in facts]
    assert not any("In 2021" in c for c in claims)
    assert any("In 2026" in c for c in claims)
