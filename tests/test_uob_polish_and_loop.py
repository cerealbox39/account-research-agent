from pathlib import Path

from agent import cli, core, drafts, run, sources
from agent.company import company_summary
from agent.evidence import evidence_summary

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


def test_uob_drafts_plain_opener_distinct_subject_pilot_and_full_sequence(monkeypatch, tmp_path):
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
        assert "Application Platform Strategy & Roadmap:" not in day0["text"]
        assert "while evaluating" not in day0["text"]
        assert "are likely focused on modernising your JBoss and WebSphere application platforms" in day0["text"]
        assert "Devin's an AI engineer that takes legacy migration work off your team's plate." in day0["text"]
        assert day0["subject"] == "JBoss/WebSphere to OpenShift pilot"
        assert day0["subject"] not in day0["text"]
        assert day0["facts_used"]

    checks = core.run_checks(run_id)
    assert [row["id"] for row in checks if row["result"] == "fail"] == []
    by_id = {row["id"]: row["result"] for row in checks}
    assert by_id["sourced_claims"] == "pass"
    assert by_id["verified_numbers"] == "pass"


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

