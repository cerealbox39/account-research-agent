import json

import pytest

from agent import core, crm, drafts, run
from agent.config import load_yaml
from agent.outreach_copy import TEMPLATE_LINES, outreach_lines, pick_template


def test_private_notes_and_uob_lookalike(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, trace = core.start_run("UOB", offline=True)
    summary = core.evidence_summary(trace)
    assert summary["lookalike"]["name"] == "Nubank"
    assert summary["lookalike"]["url"] == "https://devin.ai/customers/nubank"
    assert summary["lookalike"]["strength"] == summary["icp_strength"] == "strong"
    assert "not evidence of a relationship" in summary["lookalike"]["why"]
    assert {row["proof"]["name"] for row in trace["drafts"] if row["proof"]} == {"Itaú Unibanco", "Nubank"}
    assert all(row["proof"]["published_metric"] is None for row in trace["drafts"] if row["proof"])
    assert core.company_summary(trace)["proprietary_info"] == "Ask which platform team owns the JBoss/WebSphere modernisation pilot."
    crm_view = core.company_summary(trace)["crm"]
    assert crm_view["notes_label"] == "Mock fixture"
    assert crm_view["label"] == "proprietary"
    rel_names = [row["name"] for row in crm_view["relationships"]]
    assert "Devon Lim" in rel_names and "Fictional UOB contact" in rel_names
    fictional = next(row for row in crm_view["relationships"] if row["name"] == "Fictional UOB contact")
    assert {key: fictional[key] for key in ("name", "role", "status", "owner")} == {
        "name": "Fictional UOB contact", "role": "Demo engineering lead",
        "status": "replied", "owner": "Demo account lead",
    }
    assert crm_view["relationships"][0]["label"] == "Mock fixture"
    assert crm_view["prior_touches"][0]["type"] == "Workshop"

    (tmp_path / "data").mkdir()
    (tmp_path / "data/crm.local.yml").write_text(
        "accounts:\n  uob.com.sg:\n    proprietary_info: demo-private-note\n"
        "    relationships:\n      - {name: Local Contact, role: Engineer, status: current_user, owner: Private owner}\n"
        "      - {name: Invalid Contact, role: Engineer, status: unsupported, owner: Private owner}\n", encoding="utf-8",
    )
    monkeypatch.setattr(crm, "ROOT", tmp_path)
    assert core.company_summary(trace)["proprietary_info"] == "demo-private-note"
    assert core.company_summary(trace)["crm"]["notes_label"] == "Local CRM"
    assert core.company_summary(trace)["crm"]["relationships"] == [
        {"name": "Local Contact", "role": "Engineer", "status": "current_user", "owner": "Private owner",
         "flags": [], "event_attendance": [], "trials": [], "product_usage": None, "rep_notes": [], "label": "Local CRM"},
    ]
    assert "demo-private-note" not in json.dumps(core.load_trace(run_id))
    assert "demo-private-note" not in core.export_run(run_id)
    assert "Local Contact" not in json.dumps(core.load_trace(run_id))
    assert "Local Contact" not in core.export_run(run_id)


@pytest.mark.parametrize("broken", ["accounts: [private-note", "accounts: [private-note]",
                                    "accounts: {test.example: private-note}"])
def test_invalid_private_notes_do_not_block_company_summary(tmp_path, monkeypatch, caplog, broken):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    _, trace = core.start_run("UOB", offline=True)
    trace["input"]["domain"] = "test.example"
    (tmp_path / "data").mkdir()
    (tmp_path / "data/crm.local.yml").write_text(broken, encoding="utf-8")
    monkeypatch.setattr(crm, "ROOT", tmp_path)
    assert core.company_summary(trace)["proprietary_info"] is None
    assert "Ignoring data/crm.local.yml" in caplog.text
    assert "private-note" not in caplog.text


def test_customer_fixture_is_sourced_and_sector_is_not_a_relationship():
    public = load_yaml("data/crm.yml")["customers"]
    names = {row["name"] for row in public}
    assert {"OCBC", "Citi", "Itaú Unibanco", "Nubank", "Santander"} <= names
    assert not {"Goldman Sachs", "Infosys", "Cognizant", "LTM"} & names
    assert all(crm.official_customer_url(row["source"]) for row in public)
    assert crm.official_customer_url("https://devin.ai.example/customers/nubank") is None
    assert crm.match_customer({"input": {"name": "Unknown"}}, []) is None
    assert crm.match_customer({"input": {"name": "Unknown"}}, [{"signal": "named_migration"}])["strength"] == "mid"
    assert crm.match_customer({"input": {"name": "Nubank"}}, [{"signal": "named_migration"}])["name"] != "Nubank"


def test_case_metric_requires_exact_dated_customer_page(monkeypatch):
    class Site:
        text = "Nubank. 2024-11-14. The ETL migration ran 12x faster."
        url = "https://devin.ai/customers/nubank"

        def __init__(self, _):
            pass

        def fetch(self, *_):
            return {"status": "ok", "text": self.text, "url": self.url}

    monkeypatch.setattr(drafts, "ResearchSite", lambda snapshots, spend=None: Site(snapshots))
    trace = {"sources": [], "facts": []}
    match = {
        "name": "Nubank", "url": Site.url, "label": crm.CASE_LABEL, "strength": "strong",
        "same_work": True, "metric_anchor": "12x", "event_date": "2024-11-14",
    }
    assert drafts.crm_proof(trace, {**match, "strength": "mid"}, None) is None
    proof = drafts.crm_proof(trace, match, None)
    assert proof["published_metric"] == "The ETL migration ran 12x faster."
    assert trace["facts"][0]["id"] == proof["fact_id"]
    assert trace["sources"][0]["url"] == match["url"]
    Site.text = "Nubank. The ETL migration ran 12x faster."
    assert drafts.crm_proof(trace, match, None)["published_metric"] is None


@pytest.mark.parametrize("number, stage, fields, context", [
    ("01", 0, {}, {}),
    ("02", 1, {}, {}),
    ("03", 2, {}, {}),
    ("04", 0, {"fact": ("f_1", "Fact")}, {"smaller_deal": True}),
    ("05", 0, {}, {"icp": "strong", "matched_proof": True, "smaller_deal": True, "pvp": True}),
    ("06", 2, {}, {"referral": True}),
    ("07", 0, {}, {"pvp": True}),
    ("08", 0, {"channel": "linkedin"}, {"pvp": True}),
    ("09", 1, {}, {"pvp": True}),
    ("10", 0, {"kind": "intro_note", "route": "warm_intro"}, {}),
    ("11", 0, {}, {"champion": True}),
    ("12", 0, {"channel": "linkedin"}, {}),
])
def test_picker_reaches_all_twelve_templates(number, stage, fields, context):
    slot = {"kind": "first_email", "route": "direct", "channel": "email", **fields}
    template_id = pick_template(slot, stage=stage, **{"icp": "mid", **context})
    assert template_id.startswith(f"T{number}_")
    assert template_id in load_yaml("docs/archive/outreach/legacy-templates.yml")["templates"]
    assert all(not any(char.isdigit() for char in line) for line in TEMPLATE_LINES[template_id].values())


def test_template_copy_uses_one_fact_and_preserves_dry_run_checks(tmp_path, monkeypatch, warm_sequence):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, trace = warm_sequence()
    trace["drafts"] = []
    captured = []

    def model(_snapshots, _spend, _model, _prompt, inputs):
        captured.extend(inputs["slots"])
        return {"drafts": {row["id"]: {
            "text": "Linh Tran, Head of Core Platforms. " + ("{{proof}} " if row["proof"] else "") + "{{fact}} {{offer}}",
            "subject": "",
        } for row in inputs["slots"]}}

    monkeypatch.setattr(drafts, "model_json", model)
    # Focus on the cold backup to exercise the new email/LinkedIn sequence without a live provider.
    drafted = drafts.research_drafts(trace, {"max_spend": 0}, contact_id="c_james")
    assert [(row["day"], row["channel"]) for row in drafted] == [(0, "email"), (0, "linkedin"), (3, "email"), (7, "email")]
    assert len({tuple(row["facts_used"]) for row in drafted}) == 4
    assert all(row["facts_used"] and row["template_id"] and row["proof"] is None for row in drafted)
    assert drafted[-1]["new_thread"]
    assert len(drafted[1]["text"]) <= 300 and len(drafted[1]["linkedin_message"].split()) <= 70
    assert [row["template_id"] for row in captured] == [row["template_id"] for row in drafted]
    core.save_trace(trace)
    drafts.write_sequence(run.trace_path(run_id).with_name("sequence.yml"), trace, "dry_run")
    for row in drafted:
        checks = {check["id"]: check["result"] for check in core.run_checks(run_id, contact_ids=["c_james"], touch=row["touch"])}
        assert checks["sourced_claims"] == checks["verified_numbers"] == "pass"


def test_rescheduled_email_follow_ups_keep_distinct_sent_touch_ids():
    base = {"contact": "c_target", "route": "direct", "kind": "follow_up", "channel": "email", "recipient": "Target"}
    previous = [
        dict(base, id="d_c_target_03", touch=3, day=3, status="sent"),
        dict(base, id="d_c_target_04", touch=4, day=7, status="scheduled"),
    ]
    planned = [
        dict(base, id="d_c_target_02", touch=2, day=4),
        dict(base, id="d_c_target_03", touch=3, day=9),
    ]
    drafts.keep_sequence_identities(planned, previous)
    assert [(row["id"], row["day"]) for row in planned] == [("d_c_target_03", 4), ("d_c_target_04", 9)]


def test_template_first_email_can_follow_an_approved_pilot_first_rule(tmp_path, monkeypatch, warm_sequence):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    _, trace = warm_sequence()
    trace["drafts"] = []
    rule = "Put the pilot question before the supporting detail in direct first emails."
    active = drafts.active_rules
    monkeypatch.setattr(drafts, "active_rules", lambda text: {**active(text), "soft": [rule]})

    def model(_snapshots, _spend, _model, prompt, inputs):
        assert rule in inputs["rules"]["soft"]
        assert "rep rules may change the order" in prompt
        return {"drafts": {row["id"]: {
            "text": ("{{proof}} " if row["proof"] else "") + "{{offer}} {{fact}}",
            "subject": "",
        } for row in inputs["slots"]}}

    monkeypatch.setattr(drafts, "model_json", model)
    first, *_ = drafts.research_drafts(trace, {"max_spend": 0}, contact_id="c_james")
    assert first["template_id"] and first["kind"] == "first_email" and not first["proof"]
    if first.get("cold_template"):
        assert first["text"].startswith("Hi James - I saw that you are the ")
        assert "Devin's an AI engineer that takes legacy migration work off your team's plate." in first["text"]
    else:
        fact = drafts.evidence_facts(trace)[first["facts_used"][0]]["claim"]
        assert first["text"].index("Could we scope a pilot") < first["text"].index(drafts.fact_copy(fact))


def test_light_touch_follow_ups_have_distinct_offers():
    trace = {"contacts": []}
    row = {"contact": "c_target", "recipient": "Target", "route": "direct", "kind": "follow_up",
           "outreach_angle": "company_news"}
    offers = [outreach_lines(trace, dict(row, template_id=template))["offer"] for template in (
        "T01_email1_offer_signal", "T02_email2_new_angle", "T09_email_give_first",
    )]
    assert len(set(offers)) == 3
    assert "public sources" in offers[2]
    assert all("pilot" not in offer for offer in offers)
