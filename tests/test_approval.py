import csv
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
import yaml

from agent import approval, cli, core, drafts, gmail, routing, run, sources
from agent.evidence import evidence_facts
from agent.outreach_copy import BLURB_END, BLURB_START, BOILERPLATE, LOCALIZED_LINES, outreach_lines, split_intro
from agent.web_core import CoreBackend


@pytest.fixture
def warm_run_id(warm_sequence):
    run_id, _ = warm_sequence()
    return run_id


def warnings(checks):
    return [row["id"] for row in checks if row["result"] == "warn"]


@pytest.fixture
def legacy_sequence(tmp_path, monkeypatch, warm_sequence):
    replay = drafts.model_json

    def legacy_only(snapshots, spend, model, prompt, inputs, *, schema=None):
        if any("template_id" in slot for slot in inputs["slots"]):
            raise sources.MissingSnapshot("Use the legacy snapshots to build this historical run")
        return replay(snapshots, spend, model, prompt, inputs, schema=schema)

    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(drafts, "model_json", legacy_only)
    warm_run_id, _ = warm_sequence()
    trace = core.load_trace(warm_run_id)
    lin = [row for row in trace["drafts"] if row["contact"] == "c_linh"]
    intro, *later = lin
    note, blurb = split_intro(intro["text"])
    claim = blurb[0]
    intro["text"] = "\n\n".join([*note[:-1], claim, note[-1]])
    intro["text"] = intro["text"].replace("the blurb below", "the separate blurb")
    intro["original"] = {**intro["original"], "text": intro["text"]}
    for row in later:
        row["touch"] += 1
        row["id"] = f"d_c_linh_{row['touch']:02}"
    blurb_text = "\n\n".join(["Hi Linh,", *blurb, "Best,"])
    forwardable = {**intro, "id": "d_c_linh_02", "touch": 2, "channel": "forwardable", "kind": "forwardable",
                   "subject": "", "recipient": "Linh Tran", "text": blurb_text,
                   "original": {"text": blurb_text, "subject": "", "facts_used": intro["facts_used"]}}
    trace["drafts"].append(forwardable)
    trace["route"]["actions"].insert(1, "forwardable_blurb")
    core.save_trace(trace)
    drafts.write_sequence(run.trace_path(warm_run_id).with_name("sequence.yml"), trace, "dry_run")
    return warm_run_id


def test_open_legacy_blurb_is_not_selected_after_the_connector_email_is_sent(legacy_sequence):
    run_id = legacy_sequence
    assert core.record_outcome(run_id, "c_linh", 1, status="sent")["status"] == "sent"
    assert core.next_steps(run_id)["c_linh"] == "d_c_linh_03"
    scope = {"contact_ids": ["c_linh"]}
    checks = core.run_checks(run_id, **scope)
    outcomes = core.send(run_id, **scope, approved=True, acknowledged_warnings=warnings(checks))["outcomes"]
    assert [(row["touch"], row["channel"], row["status"]) for row in outcomes] == [(3, "linkedin", "copy_ready")]
    assert not core.send(run_id, **scope, touch=2, approved=True)["outcomes"]
    with pytest.raises(ValueError, match="retired"):
        core.record_outcome(run_id, "c_linh", 2, status="sent")


def test_regenerate_keeps_a_delivered_legacy_blurb_and_does_not_reuse_its_touch(legacy_sequence, monkeypatch):
    run_id = legacy_sequence
    trace = core.load_trace(run_id)
    steps = core.load_sequence(run_id)
    step = next(row for row in steps if row["kind"] == "forwardable")
    step["status"] = "sent"
    outcome = approval.outcome_entry(step, "sent", "dry_run")
    trace["outcomes"].append(outcome)
    core.save_trace(trace)
    approval.save_sequence(run.trace_path(run_id).with_name("sequence.yml"), trace, "dry_run", steps)
    historical = next(row for row in trace["drafts"] if row["id"] == step["id"])
    monkeypatch.setattr(drafts, "model_json", lambda *args: {"drafts": {
        row["id"]: {"text": (f"{args[-1]['target']['name']}, {args[-1]['target']['title']}\n\n"
                            if row["kind"] == "intro_note" else "")
                    + ("{{proof}}\n\n" if row["proof"] else "") + "{{fact}}\n\n{{offer}}"}
        for row in args[-1]["slots"]
    }})
    regened = core.regenerate(run_id, contact_id="c_linh")
    assert step["id"] not in {row["id"] for row in regened}
    after = core.load_trace(run_id)
    assert historical == next(row for row in after["drafts"] if row["id"] == step["id"])
    assert outcome in after["outcomes"]
    assert step in core.load_sequence(run_id)
    linkedin = next(row for row in regened if row["route"] == "warm_intro" and row["channel"] == "linkedin")
    assert linkedin["touch"] == 3
    assert core.record_outcome(run_id, "c_linh", 1, status="sent")["status"] == "sent"
    checks = core.run_checks(run_id, contact_ids=["c_linh"], touch=linkedin["touch"])
    assert all(row["result"] != "fail" for row in checks)


def test_regenerate_offline_after_a_legacy_connector_email_was_sent(legacy_sequence):
    run_id = legacy_sequence
    assert core.record_outcome(run_id, "c_linh", 1, status="sent")["status"] == "sent"
    before = core.load_trace(run_id)
    intro = next(row for row in before["drafts"] if row["id"] == "d_c_linh_01")
    regenerated = core.regenerate(run_id, contact_id="c_linh")
    expected = [row["id"] for row in before["drafts"] if row["contact"] == "c_linh" and row["touch"] > 2]
    assert [row["id"] for row in regenerated] == expected
    after = core.load_trace(run_id)
    assert intro == next(row for row in after["drafts"] if row["id"] == intro["id"])
    assert all(row["kind"] != "forwardable" for row in after["drafts"] + core.load_sequence(run_id))
    files = [run.trace_path(run_id), run.trace_path(run_id).with_name("sequence.yml")]
    saved = [path.read_bytes() for path in files]
    assert core.regenerate(run_id, contact_id="c_linh") == regenerated
    assert [path.read_bytes() for path in files] == saved


def test_manual_delivery_of_an_already_approved_legacy_blurb_is_preserved(legacy_sequence):
    run_id = legacy_sequence
    trace = core.load_trace(run_id)
    historical = next(row for row in trace["drafts"] if row["kind"] == "forwardable")
    steps = core.load_sequence(run_id)
    step = next(row for row in steps if row["id"] == historical["id"])
    step["status"] = "copy_ready"
    approval.save_sequence(run.trace_path(run_id).with_name("sequence.yml"), trace, "dry_run", steps)

    outcome = core.record_outcome(run_id, "c_linh", historical["touch"], status="sent")
    assert (outcome["channel"], outcome["status"]) == ("forwardable", "sent")
    regenerated = core.regenerate(run_id, contact_id="c_linh")
    assert all(row["id"] != historical["id"] for row in regenerated)
    after = core.load_trace(run_id)
    assert historical == next(row for row in after["drafts"] if row["id"] == historical["id"])
    assert {**step, "status": "sent"} in core.load_sequence(run_id)
    assert outcome in after["outcomes"]
    files = [run.trace_path(run_id), run.trace_path(run_id).with_name("sequence.yml")]
    saved = [path.read_bytes() for path in files]
    assert core.regenerate(run_id, contact_id="c_linh") == regenerated
    assert [path.read_bytes() for path in files] == saved


def test_unscoped_approval_does_not_start_a_contacts_collapsed_backup(warm_run_id):
    trace = core.load_trace(warm_run_id)
    core.set_included(trace, "c_james", True)
    core.save_trace(trace)
    checks = core.run_checks(warm_run_id)
    result = core.send(warm_run_id, approved=True, acknowledged_warnings=warnings(checks))
    assert result["outcomes"]
    assert all(row["contact"] != "c_james" for row in result["outcomes"])
    assert all(row["status"] in {"draft", "scheduled"}
               for row in core.load_sequence(warm_run_id, contact_id="c_james"))
    assert core.next_steps(warm_run_id)["c_james"] == "d_c_james_01"  # Individual review still offers it.


@pytest.mark.parametrize("bounced", [False, True])
def test_next_steps_respect_warm_success_bounce_and_completion(warm_run_id, bounced):
    scope = {"contact_ids": ["c_linh"]}
    checks = core.run_checks(warm_run_id, **scope, touch=1)
    assert core.send(warm_run_id, **scope, touch=1, approved=True,
                     acknowledged_warnings=warnings(checks))["exports"]
    if bounced:
        core.record_outcome(warm_run_id, "c_linh", 1, status="bounced")
    checks = core.run_checks(warm_run_id, **scope)
    assert next(row for row in checks if row["id"] == "sequence")["result"] == "pass"
    assert core.next_steps(warm_run_id)["c_linh"] == ("d_c_linh_04" if bounced else "d_c_linh_02")
    if not bounced:
        for touch in (2, 3):
            checks = core.run_checks(warm_run_id, **scope, touch=touch)
            assert core.send(warm_run_id, **scope, touch=touch, approved=True,
                             acknowledged_warnings=warnings(checks))["exports"]
        assert "c_linh" not in core.next_steps(warm_run_id)  # Do not start a cold backup after warm completion.


@pytest.mark.parametrize("outcome", [None, "replied", "bounced"])
def test_delivered_draft_cannot_rewrite_approval_history(warm_run_id, outcome):
    scope = {"contact_ids": ["c_james"], "touch": 1}
    checks = core.run_checks(warm_run_id, **scope)
    assert core.send(warm_run_id, **scope, approved=True, acknowledged_warnings=warnings(checks))["exports"]
    if outcome:
        core.record_outcome(warm_run_id, "c_james", 1, status=outcome,
                            reply_tag="Interested" if outcome == "replied" else None)
    path = core.trace_path(warm_run_id)
    before = path.read_bytes()
    draft = next(row for row in core.load_trace(warm_run_id)["drafts"] if row["id"] == "d_c_james_01")
    with pytest.raises(ValueError, match="delivered"):
        core.edit_draft(warm_run_id, "c_james", "email", 1, text=draft["text"].rsplit("\n\n", 1)[0])
    assert path.read_bytes() == before


def test_predicted_role_blocks_then_reply_pauses_james_and_suggests_linh(warm_run_id, tmp_path, capsys):
    scope = {"contact_ids": ["c_james"], "touch": 1}
    checks = core.run_checks(warm_run_id, **scope)
    assert [row["id"] for row in checks if row["result"] == "fail"] == []
    assert warnings(checks) == ["role_status"]
    assert not core.send(warm_run_id, **scope)["exports"]
    assert not (tmp_path / "outbox").exists()
    assert not (tmp_path / "runs" / warm_run_id / "sent-log.yml").exists()
    send_args = ["approve", warm_run_id, "--contact", "c_james", "--touch", "1", "--send"]
    assert cli.main(send_args + ["--ack", "role_status"]) == 0
    assert '"send_mode": "dry_run"' in capsys.readouterr().out
    trace = core.load_trace(warm_run_id)
    exports = trace["exports"][0]["formats"]
    with Path(exports["csv"]).open(newline="") as stream:
        rows = list(csv.DictReader(stream))
        assert [(row["contact"], row["channel"]) for row in rows] == [("James Whitfield", "email")]
        assert rows[0]["source_ids"].startswith("f_evidence_")
    assert "nothing delivered" in Path(exports["md"]).read_text()
    assert "**Source IDs:**" in Path(exports["md"]).read_text()
    reply = core.record_outcome(warm_run_id, "c_james", 1, status="Replied", reply_tag="Interested")
    assert reply["suggested_referral"] == "c_linh"
    steps = core.load_sequence(warm_run_id, contact_id="c_james")
    assert [(row["day"], row["status"]) for row in steps] == [(0, "replied"), (0, "paused"), (3, "paused"), (7, "paused")]
    assert not core.send(warm_run_id, contact_ids=["c_james"], touch=2, acknowledged_warnings=warnings(checks))["exports"]
    core.regenerate(warm_run_id, contact_id="c_james")
    assert [row["status"] for row in core.load_sequence(warm_run_id, contact_id="c_james")] == ["replied", "paused", "paused", "paused"]
    log = yaml.safe_load((tmp_path / "runs" / warm_run_id / "sent-log.yml").read_text())
    assert [row["status"] for row in log] == ["sent", "replied"]


def test_email_domains_scope_and_failing_checks_cannot_be_acknowledged(warm_run_id, monkeypatch):
    scope = {"contact_ids": ["c_james"], "touch": 1}
    key = "example@other.example"
    rows = core.run_checks(warm_run_id, **scope, recipient_emails={"c_james": key})
    assert next(row for row in rows if row["id"] == "domain_match")["result"] == "fail"
    monkeypatch.setattr(core, "account_aliases", lambda trace: ["other.example"])
    trace = core.load_trace(warm_run_id)
    draft = next(row for row in trace["drafts"] if row["id"] == "d_c_james_01")
    draft["text"] += "\nAcme achieved a 99% reduction."
    trace["paths"]["warm_path_checked"] = None
    core.save_trace(trace)
    result = core.send(warm_run_id, **scope, recipient_emails={"c_james": key}, acknowledged_warnings=[row["id"] for row in rows])
    assert not result["exports"]
    assert {row["id"] for row in result["checks"] if row["result"] == "fail"} == {
        "sourced_claims", "verified_numbers", "warm_path_checked",
    }
    assert key not in run.trace_path(warm_run_id).read_text()
    with pytest.raises(ValueError, match="Choose dry_run, gmail_draft or gmail_send"):
        core.send(warm_run_id, **scope, send_mode="live", approved=True)


def test_linkedin_is_copy_only_and_unsubscribe_stops_remaining_steps(warm_run_id):
    scope = {"contact_ids": ["c_james"], "touch": 2}
    checks = core.run_checks(warm_run_id, **scope)
    copies = core.send(warm_run_id, **scope, acknowledged_warnings=warnings(checks))
    assert copies["exports"] and [(row["channel"], row["status"]) for row in copies["outcomes"]] == [("linkedin", "copy_ready")]
    assert core.load_sequence(warm_run_id, contact_id="c_james")[1]["status"] == "copy_ready"
    core.record_outcome(warm_run_id, "c_james", 2, status="sent")
    core.record_outcome(warm_run_id, "c_james", 2, status="replied", reply_tag="Unsubscribe")
    assert [row["status"] for row in core.load_sequence(warm_run_id, contact_id="c_james")] == ["stopped", "replied", "stopped", "stopped"]


def test_long_linkedin_fact_is_excerpted_and_still_passes_source_check(warm_run_id, monkeypatch):
    trace = core.load_trace(warm_run_id)
    subject = next(row for row in trace["contacts"] if row["id"] == "c_james")
    draft = next(row for row in trace["drafts"] if row["id"] == "d_c_james_02")
    fact_id = draft["facts_used"][0]
    fact = next(row for row in trace["facts"] if row["id"] == fact_id)
    claim = "The company announced a migration project. " + "Public technical details about the scoped migration. " * 8
    fact["claim"] = claim.strip()
    slot = {key: draft[key] for key in ("id", "contact", "channel", "touch", "day", "kind", "route", "recipient", "label", "collapsed")}
    slot["fact"] = (fact_id, fact["claim"])
    other = {**slot, "id": "sample_email", "channel": "email", "kind": "follow_up"}
    monkeypatch.setattr(drafts, "model_json", lambda *a: {"drafts": {
        row["id"]: {"text": "Hi James, {{fact}} {{offer}}"} for row in (slot, other)
    }})
    facts = evidence_facts(trace)
    rows = drafts.generated_drafts(trace, subject, [slot, other],
                                   {"id": draft["focus_signal"], "signal": "migration", "tier": "top",
                                    "suggested_pilot": "Propose a test-backed rewrite."},
                                   facts, None, "", {"hard": [], "soft": []}, drafts.settings_for(), None, None,
                                   templates={slot["id"]: draft["template_id"], other["id"]: "T03_email3_better_offer"})
    assert len(rows) == 2 and len(rows[0]["text"]) <= 300 and "…”" in rows[0]["text"]
    assert rows[0]["facts_used"] == [fact_id] and facts[fact_id]["url"] and facts[fact_id]["event_date"]
    draft.update(rows[0])
    core.save_trace(trace)
    checks = core.run_checks(warm_run_id, contact_ids=["c_james"], touch=2)
    assert next(row for row in checks if row["id"] == "sourced_claims")["result"] == "pass"


def test_regeneration_does_not_rewrite_a_sent_draft_or_step(warm_run_id):
    scope = {"contact_ids": ["c_james"], "touch": 1}
    result = core.send(warm_run_id, **scope, acknowledged_warnings=warnings(core.run_checks(warm_run_id, **scope)))
    assert result["outcomes"][0]["status"] == "sent"
    sent = core.load_sequence(warm_run_id, contact_id="c_james")[0]
    original = next(row for row in core.load_trace(warm_run_id)["drafts"] if row["id"] == sent["id"])
    refreshed = core.regenerate(warm_run_id, contact_id="c_james", focus_signal="e_named_migration")
    assert refreshed and all(row["focus_signal"] == "e_named_migration" and row["id"] != sent["id"] for row in refreshed)
    assert core.load_sequence(warm_run_id, contact_id="c_james")[0] == sent
    assert next(row for row in core.load_trace(warm_run_id)["drafts"] if row["id"] == sent["id"]) == original


def test_removed_connector_blocks_stale_warm_drafts(warm_run_id, monkeypatch):
    load_yaml = routing.load_yaml

    def without_connector(path):
        value = load_yaml(path)
        return {**value, "connectors": []} if path == "config/connectors.yml" else value

    before = core.run_checks(warm_run_id)
    assert next(row for row in before if row["id"] == "route_current")["result"] == "pass"
    monkeypatch.setattr(routing, "load_yaml", without_connector)
    assert core.reroute(warm_run_id)["name"] == "find_a_path"
    for scope in ({}, {"contact_ids": ["c_linh"], "touch": 1}):
        result = core.send(warm_run_id, **scope, acknowledged_warnings=warnings(before))
        assert not result["exports"]
        assert next(row for row in result["checks"] if row["id"] == "route_current")["result"] == "fail"


def test_domain_check_normalizes_apex_and_www_in_trace_and_emails(warm_run_id, monkeypatch):
    trace = core.load_trace(warm_run_id)
    trace["input"]["domain"] = "www.example.test"
    core.save_trace(trace)
    monkeypatch.setattr(core, "load_run_config", lambda: {"domain_aliases": {
        "example.test": ["www.example-alias.test"],
    }})
    for domain, expected in (("example.test", "pass"), ("WWW.example.test", "pass"),
                             ("example-alias.test", "pass"), ("www.example-alias.test.other.test", "fail")):
        checks = core.run_checks(warm_run_id, contact_ids=["c_james"], touch=1, recipient_emails={"c_james": f"rep@{domain}"})
        assert next(row for row in checks if row["id"] == "domain_match")["result"] == expected


def test_warm_dry_run_exports_one_email_with_inline_blurb(warm_run_id):
    result = core.send(warm_run_id, acknowledged_warnings=warnings(core.run_checks(warm_run_id)))
    log = yaml.safe_load(run.trace_path(warm_run_id).with_name("sent-log.yml").read_text())
    assert log == result["outcomes"]
    assert [(row["channel"], row["status"]) for row in log] == [("email", "sent")]
    with Path(result["exports"]["csv"]).open() as export:
        email, = csv.DictReader(export)
    assert email["contact"] == "Maya Chen"
    note, blurb = split_intro(email["body"])
    assert any("introducing me to Linh Tran" in line for line in note)
    assert 0 < len(" ".join(blurb).split()) < 100


@pytest.mark.parametrize(("change", "check"), [
    ("missing delimiter", "sourced_claims"),
    ("duplicate delimiter", "sourced_claims"),
    ("unsourced blurb", "sourced_claims"),
    ("source only outside blurb", "sourced_claims"),
    ("exactly 100 words", "length"),
])
def test_warm_intro_checks_the_inline_section_before_send(warm_run_id, change, check):
    draft = next(row for row in core.load_trace(warm_run_id)["drafts"] if row["id"] == "d_c_linh_01")
    note, blurb = split_intro(draft["text"])
    start, end = BLURB_START, BLURB_END
    if change == "missing delimiter":
        end = ""
    elif change == "duplicate delimiter":
        blurb.insert(0, start)
    elif change == "unsourced blurb":
        blurb.append("The team is already using this successfully.")
    elif change == "source only outside blurb":
        note.insert(-1, blurb.pop(0))
    else:
        trace = core.load_trace(warm_run_id)
        source_line = ("A " * 99) + "fact."
        fact = next(row for row in trace["facts"] if row["id"] == draft["facts_used"][0])
        fact.update(claim=source_line, quote=source_line)
        core.save_trace(trace)
        blurb = [source_line]
    text = "\n\n".join([*note, start, *blurb, end])
    if check == "length":
        with pytest.raises(ValueError, match="word limit"):
            core.edit_draft(warm_run_id, "c_linh", "email", 1, text=text)
        draft = next(row for row in trace["drafts"] if row["id"] == draft["id"])
        draft["text"] = text
        core.save_trace(trace)
    else:
        core.edit_draft(warm_run_id, "c_linh", "email", 1, text=text)
    scope = {"contact_ids": ["c_linh"], "touch": 1}
    checks = {row["id"]: row["result"] for row in core.run_checks(warm_run_id, **scope)}
    assert checks[check] == "fail"
    if check == "length":
        assert checks["sourced_claims"] == "pass"
    assert not core.send(warm_run_id, **scope, acknowledged_warnings=["swap_the_name", "role_status"])["exports"]


@pytest.mark.parametrize(("touch", "intro_gate", "expected"), [
    (1, True, "pass"),
    (1, False, "fail"),
    (4, True, "fail"),
], ids=["warm-with-path", "warm-without-path", "cold-with-path"])
def test_whatsapp_requires_a_warm_intro_and_an_eligible_connector(warm_run_id, touch, intro_gate, expected):
    trace = core.load_trace(warm_run_id)
    draft = next(row for row in trace["drafts"] if row["contact"] == "c_linh" and row["touch"] == touch)
    assert (draft["route"] == "warm_intro") == (touch == 1)
    connector, = [row for row in trace["paths"]["connectors"] if row["intro_gate"]]
    assert connector["target_id"] == draft["contact"]
    connector["intro_gate"] = intro_gate
    draft["channel"] = "whatsapp"
    core.save_trace(trace)
    drafts.write_sequence(run.trace_path(warm_run_id).with_name("sequence.yml"), trace, "dry_run")

    scope = {"contact_ids": [draft["contact"]], "touch": touch}
    checks = core.run_checks(warm_run_id, **scope)
    assert next(row["result"] for row in checks if row["id"] == "whatsapp_warm") == expected
    result = core.send(warm_run_id, **scope, approved=True, acknowledged_warnings=warnings(checks))
    if expected == "pass":
        assert result["exports"]
        assert [(row["channel"], row["status"]) for row in result["outcomes"]] == [("whatsapp", "copy_ready")]
    else:
        assert not result["exports"] and not result["outcomes"]


def test_prepare_whatsapp_reuses_the_open_intro_and_only_approves_copy(warm_run_id):
    contact_id = "c_linh"
    scope = {"contact_ids": [contact_id], "touch": 1}
    assert core.whatsapp_eligibility(warm_run_id, contact_id) == {"eligible": True, "reason": None}
    before = core.load_trace(warm_run_id)
    intro = next(row for row in before["drafts"] if row["id"] == "d_c_linh_01")
    draft = core.prepare_whatsapp_draft(warm_run_id, contact_id)
    assert (draft["id"], draft["touch"], draft["recipient"]) == (intro["id"], intro["touch"], "Maya Chen")
    assert (draft["channel"], draft["subject"], draft["text"], draft["facts_used"]) == (
        "whatsapp", "", intro["text"], intro["facts_used"],
    )
    after = core.load_trace(warm_run_id)
    assert after.keys() == before.keys() and draft.keys() == intro.keys()
    assert after["drafts"] == [draft if row["id"] == draft["id"] else row for row in before["drafts"]]
    assert core.prepare_whatsapp_draft(warm_run_id, contact_id) == draft
    with pytest.raises(ValueError, match="do not have a subject"):
        core.edit_draft(warm_run_id, contact_id, "whatsapp", 1, text=draft["text"], subject="A subject")

    checks = core.run_checks(warm_run_id, **scope)
    result = core.send(warm_run_id, **scope, approved=True, acknowledged_warnings=warnings(checks))
    assert [(row["channel"], row["status"]) for row in result["outcomes"]] == [("whatsapp", "copy_ready")]
    with Path(result["exports"]["csv"]).open() as export:
        copied, = csv.DictReader(export)
    assert (copied["contact"], copied["channel"], copied["subject"], copied["body"]) == (
        "Maya Chen", "whatsapp", "", draft["text"],
    )
    later = core.run_checks(warm_run_id, contact_ids=[contact_id], touch=2)
    assert next(row["result"] for row in later if row["id"] == "sequence") == "fail"
    with pytest.raises(ValueError, match="No open warm intro"):
        core.prepare_whatsapp_draft(warm_run_id, contact_id)
    recorded = core.record_outcome(warm_run_id, contact_id, 1, status="sent")
    assert (recorded["channel"], recorded["status"]) == ("whatsapp", "sent")
    later = core.run_checks(warm_run_id, contact_ids=[contact_id], touch=2)
    assert next(row["result"] for row in later if row["id"] == "sequence") == "pass"


@pytest.mark.parametrize("research_only", [True, False], ids=["research-only", "already-copy-ready"])
def test_whatsapp_requires_an_open_intro_for_eligibility(warm_run_id, warm_sequence, research_only):
    contact_id = "c_linh"
    if research_only:
        warm_run_id, trace = warm_sequence(view="abm")
        assert trace["route"]["name"] == "partner_or_warm_intro" and not trace["drafts"]
        assert any(row["intro_gate"] and row["target_id"] == contact_id for row in trace["paths"]["connectors"])
    else:
        draft = core.prepare_whatsapp_draft(warm_run_id, contact_id)
        scope = {"contact_ids": [contact_id], "touch": draft["touch"]}
        result = core.send(warm_run_id, **scope, approved=True, acknowledged_warnings=warnings(core.run_checks(warm_run_id, **scope)))
        assert [row["status"] for row in result["outcomes"]] == ["copy_ready"]

    reason = "No open warm intro draft for the current connector; regenerate if the path changed."
    with pytest.raises(ValueError) as error:
        core.prepare_whatsapp_draft(warm_run_id, contact_id)
    assert str(error.value) == reason
    assert core.whatsapp_eligibility(warm_run_id, contact_id) == {"eligible": False, "reason": reason}


def test_whatsapp_disables_cold_contacts_and_rechecks_a_removed_connector(warm_run_id):
    for contact_id, reason in (("c_james", "eligible warm connector"), ("unknown", "known outreach contact")):
        eligibility = core.whatsapp_eligibility(warm_run_id, contact_id)
        assert not eligibility["eligible"] and reason in eligibility["reason"]
        with pytest.raises(ValueError, match=reason):
            core.prepare_whatsapp_draft(warm_run_id, contact_id)

    core.prepare_whatsapp_draft(warm_run_id, "c_linh")
    trace = core.load_trace(warm_run_id)
    trace["paths"]["connectors"] = []
    core.save_trace(trace)
    assert not core.whatsapp_eligibility(warm_run_id, "c_linh")["eligible"]
    scope = {"contact_ids": ["c_linh"], "touch": 1}
    result = core.send(warm_run_id, **scope, approved=True, acknowledged_warnings=warnings(core.run_checks(warm_run_id, **scope)))
    assert next(row["result"] for row in result["checks"] if row["id"] == "whatsapp_warm") == "fail"
    assert not result["exports"] and not result["outcomes"]


@pytest.mark.parametrize("change", ["text", "facts_used"])
def test_editing_whatsapp_copy_requires_reapproval_only_when_contents_change(warm_run_id, change):
    contact_id = "c_linh"
    draft = core.prepare_whatsapp_draft(warm_run_id, contact_id)
    touch = draft["touch"]
    scope = {"contact_ids": [contact_id], "touch": touch}
    approved = core.send(warm_run_id, **scope, approved=True, acknowledged_warnings=warnings(core.run_checks(warm_run_id, **scope)))
    assert [row["status"] for row in approved["outcomes"]] == ["copy_ready"]
    before = core.load_sequence(warm_run_id)

    core.edit_draft(warm_run_id, contact_id, "whatsapp", touch, text=draft["text"], subject="", facts_used=draft["facts_used"])
    assert core.load_sequence(warm_run_id) == before

    text, facts = draft["text"], draft["facts_used"]
    if change == "text":
        text = text.replace("\n\nFeel free to forward the blurb below.", "")
        assert text != draft["text"]
    else:
        extra_fact = next(key for key in evidence_facts(core.load_trace(warm_run_id)) if key not in facts)
        facts = [*facts, extra_fact]
    core.edit_draft(warm_run_id, contact_id, "whatsapp", touch, text=text, facts_used=facts)
    assert core.load_sequence(warm_run_id) == [
        {**row, "status": "draft"} if row["id"] == draft["id"] else row for row in before
    ]

    refreshed = core.send(warm_run_id, **scope, approved=True, acknowledged_warnings=warnings(core.run_checks(warm_run_id, **scope)))
    assert [row["status"] for row in refreshed["outcomes"]] == ["copy_ready"]
    with Path(refreshed["exports"]["csv"]).open() as export:
        copied, = csv.DictReader(export)
    assert (copied["body"], copied["source_ids"]) == (text, ", ".join(facts))
    core.record_outcome(warm_run_id, contact_id, touch, status="sent")
    with pytest.raises(ValueError, match="Cannot edit a delivered sequence step"):
        core.edit_draft(warm_run_id, contact_id, "whatsapp", touch, text=draft["text"])


def test_whatsapp_edit_does_not_save_new_copy_if_reopening_fails(warm_run_id, monkeypatch):
    contact_id = "c_linh"
    draft = core.prepare_whatsapp_draft(warm_run_id, contact_id)
    touch = draft["touch"]
    scope = {"contact_ids": [contact_id], "touch": touch}
    result = core.send(warm_run_id, **scope, approved=True, acknowledged_warnings=warnings(core.run_checks(warm_run_id, **scope)))
    assert [row["status"] for row in result["outcomes"]] == ["copy_ready"]
    text = draft["text"].replace("\n\nFeel free to forward the blurb below.", "")
    assert text != draft["text"]

    def fail_write(*args, **kwargs):
        raise OSError("Sequence file is not writable")

    with monkeypatch.context() as patch:
        patch.setattr(core, "write_sequence", fail_write)
        with pytest.raises(OSError, match="Sequence file is not writable"):
            core.edit_draft(warm_run_id, contact_id, "whatsapp", touch, text=text)

    step = next(row for row in core.load_sequence(warm_run_id, contact_id=contact_id) if row["id"] == draft["id"])
    assert step["status"] == "copy_ready"
    saved = next(row for row in core.load_trace(warm_run_id)["drafts"] if row["id"] == draft["id"])
    assert saved["text"] == draft["text"]

    core.edit_draft(warm_run_id, contact_id, "whatsapp", touch, text=text)
    step = next(row for row in core.load_sequence(warm_run_id, contact_id=contact_id) if row["id"] == draft["id"])
    assert step["status"] == "draft"


def test_regenerated_whatsapp_copy_requires_approval_when_the_text_changes(warm_run_id):
    draft = core.prepare_whatsapp_draft(warm_run_id, "c_linh")
    scope = {"contact_ids": ["c_linh"], "touch": draft["touch"]}
    approved = core.send(warm_run_id, **scope, approved=True, acknowledged_warnings=warnings(core.run_checks(warm_run_id, **scope)))
    assert [row["status"] for row in approved["outcomes"]] == ["copy_ready"]

    core.regenerate(warm_run_id, contact_id="c_linh")
    assert core.load_sequence(warm_run_id, contact_id="c_linh")[0]["status"] == "copy_ready"
    regenerated = core.regenerate(warm_run_id, contact_id="c_linh", focus_signal="e_missing_role")
    intro = next(row for row in regenerated if row["id"] == draft["id"])
    assert intro["text"] != draft["text"]
    assert core.load_sequence(warm_run_id, contact_id="c_linh")[0]["status"] == "draft"

    refreshed = core.send(warm_run_id, **scope, approved=True, acknowledged_warnings=warnings(core.run_checks(warm_run_id, **scope)))
    assert [row["status"] for row in refreshed["outcomes"]] == ["copy_ready"]
    first_id = approved["outcomes"][0]["id"]
    refreshed_id = refreshed["outcomes"][0]["id"]
    assert first_id == "o_" + sources.stable_key(draft["id"], "copy_ready")[:12]
    assert refreshed_id != first_id
    assert refreshed_id == "o_" + sources.stable_key(draft["id"], "copy_ready", "send-002")[:12]
    assert {row["id"] for row in core.load_trace(warm_run_id)["outcomes"]} == {first_id, refreshed_id}
    assert refreshed["exports"]["csv"] != approved["exports"]["csv"]
    with Path(refreshed["exports"]["csv"]).open() as export:
        copied, = csv.DictReader(export)
    assert copied["body"] == intro["text"]


def test_regenerate_keeps_the_whatsapp_choice_and_does_not_repeat_a_sent_intro(warm_run_id):
    draft = core.prepare_whatsapp_draft(warm_run_id, "c_linh")
    for sent in (False, True):
        if sent:
            core.record_outcome(warm_run_id, "c_linh", draft["touch"], status="sent")
        core.regenerate(warm_run_id, contact_id="c_linh", focus_signal="e_missing_role")
        intro, = [row for row in core.load_sequence(warm_run_id, contact_id="c_linh") if row["kind"] == "intro_note"]
        assert (intro["id"], intro["channel"], intro["status"]) == (
            draft["id"], "whatsapp", "sent" if sent else "draft",
        )
        saved = next(row for row in core.load_trace(warm_run_id)["drafts"] if row["id"] == draft["id"])
        assert saved["subject"] == ""


def test_later_warm_steps_require_a_sent_intro(warm_run_id):
    contact = {"contact_ids": ["c_linh"]}
    ack = ["swap_the_name", "role_status"]
    for touch in (2, 3):
        result = core.send(warm_run_id, **contact, touch=touch, acknowledged_warnings=ack)
        assert not result["exports"] and not result["outcomes"]
        assert next(row["result"] for row in result["checks"] if row["id"] == "sequence") == "fail"
        with pytest.raises(ValueError, match="Send the warm intro"):
            core.record_outcome(warm_run_id, "c_linh", touch, status="sent")
    assert not run.trace_path(warm_run_id).with_name("sent-log.yml").exists()

    intro = core.send(warm_run_id, **contact, touch=1, acknowledged_warnings=ack)
    assert [row["status"] for row in intro["outcomes"]] == ["sent"]
    for touch, status in ((2, "copy_ready"), (3, "sent")):
        result = core.send(warm_run_id, **contact, touch=touch, acknowledged_warnings=ack)
        assert [row["status"] for row in result["outcomes"]] == [status]


def test_regenerate_replaces_connector_without_reusing_sent_intro_touch(warm_run_id, monkeypatch):
    contact = {"contact_ids": ["c_linh"]}
    ack = ["swap_the_name", "role_status"]
    sent = core.send(warm_run_id, **contact, touch=1, acknowledged_warnings=ack)["outcomes"]
    assert [row["status"] for row in sent] == ["sent"]
    original = next(row for row in core.load_sequence(warm_run_id, contact_id="c_linh") if row["touch"] == 1)
    original_draft = next(row for row in core.load_trace(warm_run_id)["drafts"] if row["id"] == original["id"])
    replacement_touch = max(row["touch"] for row in core.load_sequence(warm_run_id, contact_id="c_linh")) + 1
    replacement_id = f"d_c_linh_{replacement_touch:02}"
    original_settings = drafts.settings_for()
    replacement_instruction = "Use the shorter intro ask."
    monkeypatch.setattr(drafts, "settings_for", lambda: {
        **original_settings, "instructions": {"1": "Use the longer ask.", str(replacement_touch): replacement_instruction},
    })
    load_yaml = routing.load_yaml

    def with_replacement(path):
        data = load_yaml(path)
        if path == "config/connectors.yml":
            return {**data, "connectors": [{
                **data["connectors"][0], "name": "Nina Lim", "source_url": "https://example.test/team",
                "event_date": "2026-10-01",
            }]}
        return data

    def model_json(snapshots, spend, model, prompt, inputs):
        result = {}
        target = inputs["target"]
        for slot in inputs["slots"]:
            lines = []
            if slot["kind"] == "intro_note":
                assert (slot["id"], slot["recipient"], slot["instruction"]) == (replacement_id, "Nina Lim", replacement_instruction)
                lines.append(f"Could you introduce me to {target['name']}, {target['title']}?")
            if slot["proof"]:
                lines.append("{{proof}}")
            result[slot["id"]] = {"text": "\n\n".join([*lines, "{{fact}}", "{{offer}}"]), "subject": ""}
        return {"drafts": result}

    monkeypatch.setattr(routing, "load_yaml", with_replacement)
    monkeypatch.setattr(drafts, "model_json", model_json)
    assert "Nina Lim" in core.reroute(warm_run_id)["reason"]

    regenerated = core.regenerate(warm_run_id, contact_id="c_linh")
    replacement = next((row for row in regenerated if row["kind"] == "intro_note"), None)
    assert replacement is not None
    assert replacement["recipient"] == "Nina Lim"
    assert replacement["touch"] != original["touch"]
    assert replacement == next(row for row in core.regenerate(warm_run_id, contact_id="c_linh")
                               if row["kind"] == "intro_note")
    follow_up = next(row for row in regenerated if row["kind"] == "follow_up" and row["route"] == "warm_intro")
    assert not core.send(warm_run_id, **contact, touch=follow_up["touch"], acknowledged_warnings=ack)["outcomes"]
    assert [row["status"] for row in core.send(warm_run_id, **contact, touch=replacement["touch"],
                                               acknowledged_warnings=ack)["outcomes"]] == ["sent"]
    assert [row["status"] for row in core.send(warm_run_id, **contact, touch=follow_up["touch"],
                                               acknowledged_warnings=ack)["outcomes"]] == ["sent"]
    core.regenerate(warm_run_id, contact_id="c_linh")
    steps = core.load_sequence(warm_run_id, contact_id="c_linh")
    assert original in steps
    assert len({row["touch"] for row in steps}) == len(steps)
    assert {row["recipient"]: row["status"] for row in steps if row["kind"] == "intro_note"} == {
        "Maya Chen": "sent", "Nina Lim": "sent",
    }
    assert original_draft in core.load_trace(warm_run_id)["drafts"]


@pytest.mark.parametrize("rule", ['Banned phrase: "quick intro call"', "Keep first emails under 25 words."])
def test_approved_hard_rules_block_saved_drafts_even_with_acknowledgement(warm_run_id, rule, tmp_path, monkeypatch):
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules" / "rep-rules.md").write_bytes((core.ROOT / "rules" / "rep-rules.md").read_bytes())
    monkeypatch.setattr(core, "ROOT", tmp_path)
    monkeypatch.setattr(approval, "ROOT", tmp_path)
    trace = core.load_trace(warm_run_id)
    trace["rule_candidates"].append({"id": "rc_test", "status": "pending", "kind": "hard", "origin": "typed", "text": rule})
    core.save_trace(trace)
    scope = {"contact_ids": ["c_james"], "touch": 1}
    assert all(row["result"] != "fail" for row in core.run_checks(warm_run_id, **scope))
    core.approve_rule("rc_test", run_id=warm_run_id)
    checks = core.run_checks(warm_run_id, **scope)
    assert next(row for row in checks if row["id"] == "hard_rules")["result"] == "fail"
    assert not core.send(warm_run_id, **scope, acknowledged_warnings=[row["id"] for row in checks])["exports"]
    assert not run.trace_path(warm_run_id).with_name("sent-log.yml").exists()
    assert core.load_trace(warm_run_id)["drafts"] == trace["drafts"]


def test_only_reviewed_non_claim_lines_can_be_exempt():
    assert BOILERPLATE == {
        "greeting": "Hi {first_name},",
        "signoff": "Best,",
        "offer": "Could we scope a pilot?",
        "cta": "Would a short scope be useful?",
        "short_cta": "Open to a short scope?",
        "intro_ask": "Would you feel comfortable introducing me to {intro_person}?",
        "intro_ask_short": "Could you introduce me to {intro_person}?",
        "forward_ask": "Feel free to forward the blurb below.",
        "easy_out": "No pressure if the timing isn't right.",
    }
    assert LOCALIZED_LINES == {
        "id": {
            "offer": "Boleh kita bahas uji coba?",
            "cta": "Apakah pembahasan singkat akan membantu?",
            "short_cta": "Mau membahasnya sebentar?",
            "intro_ask": "Apakah Anda bersedia memperkenalkan saya kepada {intro_person}?",
            "intro_ask_short": "Bisa perkenalkan saya kepada {intro_person}?",
            "forward_ask": "Silakan teruskan pesan di bawah ini.",
            "easy_out": "Tidak apa-apa jika waktunya kurang tepat.",
        },
        "vi": {
            "offer": "Ta có thể bàn về một đợt thử nghiệm không?",
            "cta": "Một cuộc trao đổi ngắn có hữu ích không?",
            "short_cta": "Bạn muốn trao đổi nhanh không?",
            "intro_ask": "Bạn có thể giới thiệu tôi với {intro_person} không?",
            "intro_ask_short": "Bạn có sẵn lòng giới thiệu tôi với {intro_person} không?",
            "forward_ask": "Bạn có thể chuyển tiếp lời nhắn bên dưới.",
            "easy_out": "Nếu chưa tiện thì không sao.",
        },
    }


def test_generated_greetings_signoffs_and_intro_use_the_exact_exempt_lines(warm_run_id):
    trace = core.load_trace(warm_run_id)
    draft = next(row for row in trace["drafts"] if row["id"] == "d_c_james_01")
    text = draft["text"]
    assert text.startswith("Hi James - I saw that you are the ") and text.endswith("\n\nBest,")
    core.edit_draft(warm_run_id, "c_james", "email", 1, text=text.removesuffix("\n\nBest,"))
    core.edit_draft(warm_run_id, "c_james", "email", 1, text=text)
    for row in trace["drafts"]:
        checks = core.run_checks(warm_run_id, contact_ids=[row["contact"]], touch=row["touch"])
        assert next(check["result"] for check in checks if check["id"] == "sourced_claims") == "pass"


@pytest.mark.parametrize("addition", ["Thanks for reading.", "PS, we cut Acme's costs 40%.",
                                      "Did Acme cut costs?", "Best, PS we cut costs.", "Open to a short scope?"])
def test_extra_text_is_not_exempt_even_when_it_matches_the_original(warm_run_id, addition):
    trace = core.load_trace(warm_run_id)
    draft = next(row for row in trace["drafts"] if row["id"] == "d_c_james_01")
    draft["text"] += "\n\n" + addition
    draft["original"]["text"] = draft["text"]
    core.save_trace(trace)
    scope = {"contact_ids": ["c_james"], "touch": 1}
    checks = core.run_checks(warm_run_id, **scope)
    assert next(row["result"] for row in checks if row["id"] == "sourced_claims") == "fail"
    assert not core.send(warm_run_id, **scope, acknowledged_warnings=warnings(checks))["exports"]


@pytest.mark.parametrize("contact", ["c_james", "c_linh"])
def test_placeholder_without_source_blocks_send(warm_run_id, contact):
    trace = core.load_trace(warm_run_id)
    next(row for row in trace["contacts"] if row["id"] == contact)["profile_url"] = None
    core.save_trace(trace)
    scope = {"contact_ids": [contact], "touch": 1}
    checks = core.run_checks(warm_run_id, **scope)
    assert next(row["result"] for row in checks if row["id"] == "sourced_claims") == "fail"
    assert not core.send(warm_run_id, **scope, acknowledged_warnings=warnings(checks))["exports"]


@pytest.mark.parametrize("name", ["J. P. Tan", "Jose\u0301 Tan"])
def test_sourced_name_accepts_initials_and_combining_marks(warm_run_id, name):
    trace = core.load_trace(warm_run_id)
    contact = next(row for row in trace["contacts"] if row["id"] == "c_linh")
    contact["name"] = name
    intro = next(row for row in trace["drafts"] if row["id"] == "d_c_linh_01")
    intro["text"] = intro["text"].replace("Linh Tran?", f"{name}?")
    direct = next(row for row in trace["drafts"] if row["id"] == "d_c_linh_04")
    direct["recipient"] = name
    direct["text"] = direct["text"].replace("Hi Linh", f"Hi {drafts.recipient_first_name(name)}")
    core.save_trace(trace)
    for touch in (1, 4):
        checks = core.run_checks(warm_run_id, contact_ids=["c_linh"], touch=touch)
        assert next(row["result"] for row in checks if row["id"] == "sourced_claims") == "pass"


def test_crlf_copy_has_the_same_exact_boilerplate_as_lf(warm_run_id):
    trace = core.load_trace(warm_run_id)
    draft = next(row for row in trace["drafts"] if row["id"] == "d_c_james_01")
    scope = {"contact_ids": ["c_james"], "touch": 1}
    core.edit_draft(warm_run_id, "c_james", "email", 1, text=draft["text"].replace("\n", "\r\n"))
    checks = core.run_checks(warm_run_id, **scope)
    assert next(row["result"] for row in checks if row["id"] == "sourced_claims") == "pass"
    assert core.send(warm_run_id, **scope, acknowledged_warnings=warnings(checks))["exports"]


@pytest.mark.parametrize("change", ["remove", "wrong_target", "after_signoff"])
def test_warm_intro_requires_an_actual_ask_naming_the_sourced_target(warm_run_id, change):
    trace = core.load_trace(warm_run_id)
    draft = next(row for row in trace["drafts"] if row["id"] == "d_c_linh_01")
    ask = "Would you feel comfortable introducing me to Linh Tran?"
    if change == "wrong_target":
        text = draft["text"].replace(ask, "Could you introduce me to James Whitfield?")
    else:
        text = draft["text"].replace(ask + "\n\n", "")
        if change == "after_signoff":
            text += "\n\n" + ask
    core.edit_draft(warm_run_id, "c_linh", "email", 1, text=text)
    scope = {"contact_ids": ["c_linh"], "touch": 1}
    checks = core.run_checks(warm_run_id, **scope)
    assert next(row["result"] for row in checks if row["id"] == "sourced_claims") == "fail"
    assert not core.send(warm_run_id, **scope, acknowledged_warnings=warnings(checks))["exports"]


class FakeGmail:
    def __init__(self, fail_ids=()):
        self.created, self.sent, self.fail_ids = [], [], set(fail_ids)

    def drafts(self):
        return self

    def messages(self):
        return self

    def users(self):
        return self

    def create(self, userId, body):
        self.created.append(body)
        return self

    def send(self, userId, body):
        self.sent.append(body)
        return self

    def execute(self):
        return {"id": "gmail_1"}


def sequence_emails(run_id):
    trace = core.load_trace(run_id)
    contacts = {row["id"]: row for row in trace["contacts"]}
    drafts = [row for row in trace["drafts"] if row["channel"] == "email"]
    return trace, contacts, drafts


def test_gmail_modes_require_explicit_approval(warm_run_id):
    scope = {"contact_ids": ["c_james"], "touch": 1}
    with pytest.raises(ValueError, match="requires explicit approval"):
        core.send(warm_run_id, **scope, send_mode="gmail_draft", approved=False)
    with pytest.raises(ValueError, match="requires explicit approval"):
        core.send(warm_run_id, **scope, send_mode="gmail_send")


def test_gmail_modes_require_a_recipient_email_for_every_email_draft(warm_run_id):
    scope = {"contact_ids": ["c_james"], "touch": 1}
    checks = core.run_checks(warm_run_id, **scope)
    with pytest.raises(ValueError, match="needs a recipient email"):
        core.send(warm_run_id, **scope, send_mode="gmail_draft", approved=True,
                  recipient_emails={}, acknowledged_warnings=warnings(checks),
                  gmail_service=FakeGmail())


def test_gmail_draft_creates_drafts_and_marks_copy_ready_not_sent(warm_run_id):
    scope = {"contact_ids": ["c_james"], "touch": 1}
    service = FakeGmail()
    checks = core.run_checks(warm_run_id, **scope, recipient_emails={"c_james": "james@example.test"})
    result = core.send(warm_run_id, **scope, send_mode="gmail_draft", approved=True,
                       recipient_emails={"c_james": "james@example.test"},
                       acknowledged_warnings=warnings(checks), gmail_service=service)
    assert service.created and not service.sent
    assert result["delivery"]["delivered"] and not result["delivery"]["failed"]
    statuses = {(row["channel"], row["status"]) for row in result["outcomes"]}
    assert ("email", "copy_ready") in statuses
    assert not any(row["status"] == "sent" and row["channel"] == "email" for row in result["outcomes"])
    step = next(row for row in core.load_sequence(warm_run_id, contact_id="c_james") if row["touch"] == 1)
    assert step["status"] == "copy_ready"


def test_gmail_send_delivers_and_marks_sent(warm_run_id):
    scope = {"contact_ids": ["c_james"], "touch": 1}
    service = FakeGmail()
    checks = core.run_checks(warm_run_id, **scope, recipient_emails={"c_james": "james@example.test"})
    result = core.send(warm_run_id, **scope, send_mode="gmail_send", approved=True,
                       recipient_emails={"c_james": "james@example.test"},
                       acknowledged_warnings=warnings(checks), gmail_service=service)
    assert service.sent and not service.created
    assert any(row["status"] == "sent" and row["channel"] == "email" for row in result["outcomes"])


@pytest.fixture
def without_gmail_api(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Open in Gmail called the Gmail API")

    for name in ("build_service", "create_draft", "send_message"):
        monkeypatch.setattr(gmail, name, unexpected)


@pytest.fixture
def compose_run(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, trace = run.start_trace("UOB", domain="uob.example", offline=True)
    claim = "UOB operates regional banking platforms."
    trace["pipeline_status"] = {}
    trace["sources"] = [{"id": "s_uob", "url": "https://uob.example/news"}]
    trace["facts"] = [{"id": "f_uob", "source": "s_uob", "claim": claim, "event_date": "2026-05-29"}]
    for cid, name, channel in (("c_mei", "Mei Tan", "email"), ("c_wei", "Wei Lim", "email"),
                               ("c_jon", "Jon Lau", "linkedin")):
        trace["contacts"].append({"id": cid, "name": name, "centre": "economic",
                                  "profile_url": f"https://www.linkedin.com/in/{cid}",
                                  "role_status": "predicted"})
        trace["drafts"].append({"id": f"d_{cid}", "contact": cid, "recipient": name, "channel": channel,
                                "touch": 1, "day": 0, "kind": "first_email" if channel == "email" else "linkedin",
                                "route": "direct", "collapsed": False, "focus_signal": "uob", "label": "Outreach",
                                "icp_badge": "", "icp_branch": "", "facts_used": ["f_uob"],
                                "subject": claim if channel == "email" else "", "text": claim})
    core.save_trace(trace)
    drafts.write_sequence(run.trace_path(run_id).with_name("sequence.yml"), trace, "dry_run")
    return run_id


def test_swap_the_name_passes_with_account_specific_detail_even_alongside_generic_copy(compose_run):
    trace = core.load_trace(compose_run)
    trace["facts"][0]["claim"] = "UOB announced a payments platform migration."
    mei = next(row for row in trace["contacts"] if row["id"] == "c_mei")
    mei.update(title="Head, Strategy and Transformation", role_status="confirmed")
    email = next(row for row in trace["drafts"] if row["contact"] == "c_mei")
    email["cold_template"] = approval.ROLE_LED_FIRST_EMAIL
    fixed = outreach_lines(trace, email)
    assert "leading Strategy and Transformation" in fixed["cold_opener"]
    assert "payments platform migration" in fixed["cold_account_opener"]
    email["subject"] = fixed["cold_subject"]
    scope = {"contact_ids": ["c_mei"], "touch": 1}
    role_line = "I saw that you are Head, Strategy and Transformation."
    for specific, uses_role in (
        (fixed["cold_opener"], True),
        (fixed["cold_account_opener"], False),
        (role_line, True),
        (trace["facts"][0]["claim"], False),
    ):
        lines = [fixed["greeting"], specific, fixed["cold_cta"], fixed["signoff"], fixed["cold_signature"]]
        email["text"] = "\n".join(lines)
        core.save_trace(trace)
        checks = {row["id"]: row for row in core.run_checks(compose_run, **scope)}
        assert checks["swap_the_name"]["result"] == "pass", checks["swap_the_name"]
        detail = checks["swap_the_name"]["detail"]
        assert ("Head, Strategy and Transformation" in detail) == uses_role
        assert "payments platform migration" in detail

    email["text"] = role_line
    core.save_trace(trace)
    checks = {row["id"]: row for row in core.run_checks(compose_run, **scope)}
    assert checks["swap_the_name"]["detail"] == "Tailored to: Mei’s role (Head, Strategy and Transformation)"

    generic = "We help teams move faster."
    email["text"] = "\n".join([fixed["greeting"], fixed["cold_opener"], generic, fixed["signoff"], fixed["cold_signature"]])
    core.save_trace(trace)
    checks = {row["id"]: row for row in core.run_checks(compose_run, **scope)}
    assert checks["swap_the_name"]["result"] == "pass"
    assert generic not in checks["swap_the_name"]["detail"]
    assert fixed["cold_opener"] not in checks["swap_the_name"]["detail"]
    assert checks["swap_the_name"]["detail"] == (
        "Tailored to: Mei’s role (Head, Strategy and Transformation); UOB announced a payments platform migration"
    )

    email["text"] = generic
    core.save_trace(trace)
    checks = {row["id"]: row for row in core.run_checks(compose_run, **scope)}
    assert checks["swap_the_name"]["result"] == "warn"
    assert checks["swap_the_name"]["detail"] == "No account-specific detail found"


@pytest.mark.parametrize("prefer_email", [False, True])
def test_swap_the_name_warns_for_the_untailored_recipient_in_a_mixed_batch(compose_run, prefer_email):
    trace = core.load_trace(compose_run)
    for contact in trace["contacts"]:
        contact["role_status"] = "confirmed"
    wei = next(row for row in trace["drafts"] if row["contact"] == "c_wei")
    wei.update(outreach_angle="generic_opener", facts_used=[], subject="")
    fixed = outreach_lines(trace, wei)
    wei["text"] = "\n".join([fixed["greeting"], fixed["offer"], fixed["signoff"]])
    core.save_trace(trace)

    scope = {"contact_ids": ["c_mei", "c_wei"], "touch": 1}
    checks = core.run_checks(compose_run, **scope, prefer_email=prefer_email)
    assert next(row for row in checks if row["id"] == "swap_the_name") == {
        "id": "swap_the_name", "result": "warn", "detail": "No account-specific detail found for Wei Lim",
    }
    if not prefer_email:
        assert not [row for row in checks if row["result"] == "fail"]
        assert warnings(checks) == ["swap_the_name"]
        assert not core.send(compose_run, **scope)["exports"]
        assert core.send(compose_run, **scope, acknowledged_warnings=["swap_the_name"])["exports"]


def test_swap_the_name_recognizes_grounded_opener_with_abbreviated_company_name(compose_run):
    trace = core.load_trace(compose_run)
    trace["input"]["name"] = "Acme Pte. Ltd."
    trace["facts"][0]["claim"] = "Acme Pte. Ltd. announced a payments platform migration."
    email = next(row for row in trace["drafts"] if row["contact"] == "c_mei")
    email["cold_template"] = approval.ROLE_LED_FIRST_EMAIL
    fixed = outreach_lines(trace, email)
    opener = fixed["cold_account_opener"]
    assert "Acme Pte. Ltd." in opener
    email["subject"] = fixed["cold_subject"]
    email["text"] = "\n".join([fixed["greeting"], f"  {opener}  ", "", fixed["signoff"], fixed["cold_signature"]])
    core.save_trace(trace)

    checks = {row["id"]: row for row in core.run_checks(compose_run, contact_ids=["c_mei"], touch=1)}
    assert checks["swap_the_name"]["result"] == "pass", checks["swap_the_name"]


def test_swap_the_name_recognizes_grounded_opener_on_same_line_as_sourced_sentence(compose_run):
    trace = core.load_trace(compose_run)
    claim = "UOB announced a payments platform migration."
    trace["facts"][0]["claim"] = claim
    email = next(row for row in trace["drafts"] if row["contact"] == "c_mei")
    email["cold_template"] = approval.ROLE_LED_FIRST_EMAIL
    fixed = outreach_lines(trace, email)
    email["subject"] = fixed["cold_subject"]
    email["text"] = "\n".join([fixed["greeting"], f'{fixed["cold_account_opener"]} {claim}',
                              fixed["signoff"], fixed["cold_signature"]])
    core.save_trace(trace)

    checks = {row["id"]: row for row in core.run_checks(compose_run, contact_ids=["c_mei"], touch=1)}
    assert checks["swap_the_name"]["result"] == "pass", checks["swap_the_name"]


def test_swap_the_name_preserves_sourced_fact_containing_signature_as_substring(compose_run):
    trace = core.load_trace(compose_run)
    claim = "UOB announced a payments platform migration in its Briefing."
    trace["facts"][0]["claim"] = claim
    email = next(row for row in trace["drafts"] if row["contact"] == "c_mei")
    email["cold_template"] = approval.ROLE_LED_FIRST_EMAIL
    fixed = outreach_lines(trace, email)
    email["subject"] = fixed["cold_subject"]
    email["text"] = "\n".join([fixed["greeting"], claim, fixed["signoff"], fixed["cold_signature"]])
    core.save_trace(trace)

    checks = {row["id"]: row for row in core.run_checks(compose_run, contact_ids=["c_mei"], touch=1)}
    assert checks["swap_the_name"]["result"] == "pass", checks["swap_the_name"]


def test_gmail_compose_url_encodes_compose_fields():
    url = gmail.compose_url("rep+uob@example.test", "UOB & #1", "Hi Mei,\n\nCafé + tea?")
    assert url == ("https://mail.google.com/mail/?view=cm&fs=1&to=rep%2Buob%40example.test"
                   "&su=UOB%20%26%20%231&body=Hi%20Mei%2C%0A%0ACaf%C3%A9%20%2B%20tea%3F")


@pytest.mark.parametrize("gate", ["approval", "recipient", "invalid_recipient", "empty", "sequence"])
def test_gmail_compose_respects_send_gates(compose_run, without_gmail_api, gate):
    kwargs = {"contact_ids": [] if gate == "empty" else ["c_mei", "c_wei"], "touch": 1,
              "recipient_emails": {"c_mei": "@" if gate == "invalid_recipient" else "mei@uob.example",
                                   **({} if gate == "recipient" else {"c_wei": "wei@uob.example"})}}
    if gate == "sequence":
        core.record_outcome(compose_run, contact_id="c_mei", touch=1, status="sent")
    checks = core.run_checks(compose_run, **kwargs)
    send = dict(kwargs, send_mode="gmail_compose", approved=gate != "approval")
    if gate in {"approval", "recipient", "invalid_recipient"}:
        message = "requires explicit approval" if gate == "approval" else "needs a recipient email"
        with pytest.raises(ValueError, match=message):
            core.send(compose_run, **send)
    else:
        assert any(row["id"] == "sequence" and row["result"] == "fail" for row in checks)
        result = core.send(compose_run, **send)
        assert not result.get("compose")
        assert not result["outcomes"] and not result["exports"]
    assert not core.load_trace(compose_run)["approvals"]
    if gate != "sequence":
        assert not run.trace_path(compose_run).with_name("sent-log.yml").exists()


@pytest.mark.parametrize("domain", ["uob..com", ".uob.com", "uob.com."])
def test_gmail_compose_rejects_empty_recipient_domain_labels(compose_run, without_gmail_api, domain):
    with pytest.raises(ValueError, match="needs a recipient email"):
        core.send(compose_run, contact_ids=["c_mei"], touch=1, approved=True,
                  send_mode="gmail_compose", recipient_emails={"c_mei": f"mei@{domain}"})
    assert not core.load_trace(compose_run)["outcomes"]
    assert not run.trace_path(compose_run).with_name("sent-log.yml").exists()


@pytest.mark.parametrize("mode", ["gmail_compose", "dry_run", "gmail_draft", "gmail_send"])
def test_compose_only_treats_failed_domain_and_predicted_roles_as_advisory(compose_run, without_gmail_api, mode):
    result = core.send(compose_run, contact_ids=["c_mei", "c_wei"], touch=1, approved=True,
                       send_mode=mode, recipient_emails={"c_mei": "mei@elsewhere.example", "c_wei": "wei@uob.example"})
    checks = {row["id"]: row["result"] for row in result["checks"]}
    assert checks["domain_match"] == "fail"
    assert checks["role_status"] == "warn"
    assert checks["sequence"] == "pass"
    if mode == "gmail_compose":
        assert len(result["compose"]) == 2
    else:
        assert not result["outcomes"] and not result["exports"]


def test_bulk_gmail_compose_blocks_whatsapp_without_a_warm_path(compose_run, without_gmail_api):
    trace = core.load_trace(compose_run)
    whatsapp = next(row for row in trace["drafts"] if row["contact"] == "c_jon")
    whatsapp.update(channel="whatsapp", kind="intro_note")
    core.save_trace(trace)
    path = run.trace_path(compose_run)
    drafts.write_sequence(path.with_name("sequence.yml"), trace, "dry_run")

    result = core.send(compose_run, contact_ids=["c_mei", "c_jon"], approved=True,
                       send_mode="gmail_compose", recipient_emails={"c_mei": "mei@uob.example"})
    checks = {row["id"]: row["result"] for row in result["checks"]}
    assert checks["whatsapp_warm"] == "fail"
    assert checks["sequence"] == "pass"
    assert not result.get("compose") and not result["outcomes"] and not result["exports"]
    assert not core.load_trace(compose_run)["outcomes"]
    assert not path.with_name("sent-log.yml").exists()


def test_web_checks_and_compose_scope_same_day_selection_to_email(compose_run, without_gmail_api):
    trace = core.load_trace(compose_run)
    email = next(row for row in trace["drafts"] if row["contact"] == "c_mei")
    email["text"] += "\nOnly the email needs reviewing."
    trace["drafts"].append(dict(email, id="d_mei_02", touch=2, channel="linkedin", kind="follow_up",
                                text="Do not review the LinkedIn draft. " * 25))
    trace["drafts"].append(dict(email, id="d_mei_03", touch=3, channel="whatsapp", kind="intro_note"))
    core.save_trace(trace)
    drafts.write_sequence(run.trace_path(compose_run).with_name("sequence.yml"), trace, "dry_run")
    backend = CoreBackend(offline=True)
    scope = {"contact_ids": ["c_mei"], "recipient_emails": {"c_mei": "mei@uob.example"}}
    cli_checks = {row["id"]: row for row in core.run_checks(compose_run, **scope)}
    assert "d_mei_02" in cli_checks["length"]["detail"]
    assert cli_checks["whatsapp_warm"]["result"] == "fail"

    scope["prefer_email"] = True
    checks = backend.action(compose_run, "checks", scope)
    by_id = {row["id"]: row for row in checks}
    assert by_id["hard_rules"]["result"] == "pass"
    assert by_id["length"]["result"] == "pass"
    assert by_id["whatsapp_warm"]["result"] == "pass"
    assert by_id["sourced_claims"]["detail"] == "Missing or unsupported claims"
    assert by_id["swap_the_name"] == {
        "id": "swap_the_name", "result": "pass", "detail": "Tailored to: UOB operates regional banking platforms",
    }
    result = backend.action(compose_run, "send", dict(scope, send_mode="gmail_compose", approved=True))
    assert result["checks"] == checks
    assert [row["id"] for row in result["compose"]] == ["d_c_mei"]
    assert [(row["channel"], row["touch"]) for row in result["outcomes"]] == [("email", 1)]
    assert next(row for row in core.load_sequence(compose_run) if row["id"] == "d_mei_02")["status"] == "draft"


@pytest.mark.parametrize("other_contact", ["draftless", "linkedin"])
def test_web_email_approval_requires_draft_coverage_for_all_selected_contacts(
    compose_run, without_gmail_api, other_contact,
):
    trace = core.load_trace(compose_run)
    if other_contact == "draftless":
        trace["drafts"] = [row for row in trace["drafts"] if row["contact"] != "c_jon"]
        core.save_trace(trace)
        drafts.write_sequence(run.trace_path(compose_run).with_name("sequence.yml"), trace, "dry_run")

    backend = CoreBackend(offline=True)
    scope = {"contact_ids": ["c_mei", "c_jon"], "prefer_email": True,
             "recipient_emails": {"c_mei": "mei@uob.example"}}
    checks = backend.action(compose_run, "checks", scope)
    sequence = next(row for row in checks if row["id"] == "sequence")
    result = backend.action(compose_run, "send", dict(scope, send_mode="gmail_compose", approved=True))
    assert result["checks"] == checks
    if other_contact == "draftless":
        assert sequence["result"] == "fail"
        assert not result.get("compose") and not result["outcomes"] and not result["exports"]
        assert not core.load_trace(compose_run)["outcomes"]
    else:
        assert sequence["result"] == "pass"
        assert [row["id"] for row in result["compose"]] == ["d_c_mei"]
        assert [row["channel"] for row in result["outcomes"]] == ["email"]


def test_gmail_compose_blocks_draft_above_hard_word_limit(compose_run, without_gmail_api):
    trace = core.load_trace(compose_run)
    next(row for row in trace["drafts"] if row["contact"] == "c_mei")["text"] = "word " * 100
    core.save_trace(trace)
    result = core.send(compose_run, contact_ids=["c_mei"], touch=1, approved=True,
                       send_mode="gmail_compose", recipient_emails={"c_mei": "mei@uob.example"})
    checks = {row["id"]: row["result"] for row in result["checks"]}
    assert checks["hard_rules"] == "fail"
    assert checks["sequence"] == "pass"
    assert not result.get("compose") and not result["outcomes"] and not result["exports"]
    assert not run.trace_path(compose_run).with_name("sent-log.yml").exists()


def test_gmail_compose_allows_advisory_length_warning(compose_run, without_gmail_api):
    trace = core.load_trace(compose_run)
    next(row for row in trace["drafts"] if row["contact"] == "c_jon")["text"] = "word " * 70
    core.save_trace(trace)
    result = core.send(compose_run, contact_ids=["c_mei", "c_jon"], touch=1, approved=True,
                       send_mode="gmail_compose", recipient_emails={"c_mei": "mei@uob.example"})
    checks = {row["id"]: row["result"] for row in result["checks"]}
    assert checks["length"] == "warn"
    assert checks["hard_rules"] == "pass"
    assert [row["to"] for row in result["compose"]] == ["mei@uob.example"]


def test_gmail_compose_returns_email_links_and_records_sequence_and_log(compose_run, without_gmail_api):
    recipients = {"c_mei": "mei+outreach@uob.example", "c_wei": "wei@uob.example"}
    scope = {"contact_ids": [*recipients, "c_jon"], "touch": 1, "recipient_emails": recipients}
    checks = core.run_checks(compose_run, **scope)
    result = CoreBackend(offline=True).action(compose_run, "send", dict(
        scope, send_mode="gmail_compose", approved=True, acknowledged_warnings=warnings(checks),
    ))

    trace = core.load_trace(compose_run)
    assert [row["contact"] for row in result["compose"]] == list(recipients)
    for compose in result["compose"]:
        draft = next(row for row in trace["drafts"] if row["id"] == compose["id"])
        recipient = recipients[draft["contact"]]
        assert (compose["contact"], compose["touch"], compose["to"]) == (draft["contact"], 1, recipient)
        assert parse_qs(urlsplit(compose["url"]).query) == {
            "view": ["cm"], "fs": ["1"], "to": [recipient], "su": [draft["subject"]], "body": [draft["text"]],
        }
        saved = next(row for row in trace["outcomes"] if row["contact"] == draft["contact"])
        assert (saved["to"], saved["compose_url"]) == (recipient, compose["url"])
    assert "delivery" not in result
    assert [(row["channel"], row["status"], row["send_mode"]) for row in result["outcomes"]] == [
        ("email", "sent", "gmail_compose"), ("email", "sent", "gmail_compose"), ("linkedin", "copy_ready", "gmail_compose"),
    ]
    assert all("can't confirm delivery" in row["detail"] for row in result["outcomes"] if row["channel"] == "email")
    path = run.trace_path(compose_run)
    assert trace["outcomes"] == sorted(result["outcomes"], key=lambda row: row["id"])
    assert yaml.safe_load(path.with_name("sent-log.yml").read_text()) == result["outcomes"]
    sequence = yaml.safe_load(path.with_name("sequence.yml").read_text())
    assert sequence["send_mode"] == "gmail_compose"
    assert {row["id"]: row["status"] for row in sequence["steps"]} == {
        "d_c_mei": "sent", "d_c_wei": "sent", "d_c_jon": "copy_ready",
    }
    assert all(row["send_mode"] == "gmail_compose" for row in sequence["steps"] if row["channel"] == "email")


@pytest.mark.parametrize("scenario", ["settings_missing", "settings_typed", "settings_wrong_domain", "contact_typed"])
def test_gmail_compose_intros_never_fall_back_to_buyer_email(compose_run, without_gmail_api, scenario):
    trace = core.load_trace(compose_run)
    connector_in_contacts = scenario == "contact_typed"
    connector = "Wei Lim" if connector_in_contacts else "Kai Goh"
    connector_id = "c_wei" if connector_in_contacts else "connector_kai"
    trace["paths"]["connectors"] = [{"id": connector_id, "name": connector, "intro_gate": True, "target_id": "c_mei",
                                     "source": "https://uob.example/news", "event_date": "2026-05-29"}]
    trace["route"]["name"] = "partner_or_warm_intro"
    intro = next(row for row in trace["drafts"] if row["contact"] == "c_mei")
    intro.update(kind="intro_note", route="warm_intro", recipient=connector)
    lines = outreach_lines(trace, intro)
    intro["text"] = "\n\n".join([lines["greeting"], lines["intro_ask"], lines["signoff"],
                                 BLURB_START, trace["facts"][0]["claim"], BLURB_END])
    core.save_trace(trace)
    path = run.trace_path(compose_run)
    drafts.write_sequence(path.with_name("sequence.yml"), trace, "dry_run")
    emails = {"c_mei": "buyer@uob.example"}
    if scenario != "settings_missing":
        emails[connector_id] = "connector@elsewhere.example" if scenario == "settings_wrong_domain" else "connector+intro@uob.example"
    scope = {"contact_ids": ["c_mei"], "touch": 1, "recipient_emails": emails}
    checks = core.run_checks(compose_run, **scope)
    send = dict(scope, send_mode="gmail_compose", approved=True, acknowledged_warnings=warnings(checks))
    if scenario == "settings_wrong_domain":
        assert next(row["result"] for row in checks if row["id"] == "domain_match") == "fail"
    else:
        assert all(row["result"] != "fail" for row in checks), checks
    if scenario != "settings_missing":
        compose, = core.send(compose_run, **send)["compose"]
        assert compose["to"] == emails[connector_id]
        assert parse_qs(urlsplit(compose["url"]).query)["to"] == [emails[connector_id]]
    else:
        with pytest.raises(ValueError, match="needs a recipient email"):
            core.send(compose_run, **send)
        assert not core.load_trace(compose_run)["outcomes"]
        assert not path.with_name("sent-log.yml").exists()


def test_gmail_compose_keeps_linkedin_copy_only(compose_run, without_gmail_api):
    scope = {"contact_ids": ["c_jon"], "touch": 1, "prefer_email": True}
    checks = core.run_checks(compose_run, **scope)
    result = core.send(compose_run, **scope, send_mode="gmail_compose", approved=True,
                       acknowledged_warnings=warnings(checks))
    assert result["compose"] == []
    assert [(row["channel"], row["status"]) for row in result["outcomes"]] == [("linkedin", "copy_ready")]
    assert "compose_url" not in result["outcomes"][0]


@pytest.mark.parametrize("mode", ["gmail_draft", "gmail_send"])
def test_cli_gmail_api_modes_still_work_with_approval(compose_run, monkeypatch, capsys, mode):
    service = FakeGmail()
    monkeypatch.setattr(gmail, "build_service", lambda: service)
    recipients = {"c_mei": "mei@uob.example"}
    checks = core.run_checks(compose_run, contact_ids=["c_mei"], touch=1, recipient_emails=recipients)
    args = ["approve", compose_run, "--send", "--send-mode", mode, "--approved", "--contact", "c_mei",
            "--touch", "1", "--recipient", "c_mei=mei@uob.example"]
    for warning in warnings(checks):
        args.extend(("--ack", warning))
    assert cli.main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["send_mode"] == mode
    assert result["delivery"] == {"delivered": [{"id": "d_c_mei", "gmail_id": "gmail_1"}], "failed": []}
    assert (len(service.created), len(service.sent)) == ((1, 0) if mode == "gmail_draft" else (0, 1))


def test_gmail_partial_failure_is_recorded_and_step_stays_open(warm_run_id, monkeypatch):
    scope = {"contact_ids": ["c_james"], "touch": 1}
    monkeypatch.setattr("agent.gmail.create_draft", lambda service, to, subject, body: (_ for _ in ()).throw(RuntimeError("boom")))
    checks = core.run_checks(warm_run_id, **scope, recipient_emails={"c_james": "james@example.test"})
    result = core.send(warm_run_id, **scope, send_mode="gmail_draft", approved=True,
                       recipient_emails={"c_james": "james@example.test"},
                       acknowledged_warnings=warnings(checks), gmail_service=FakeGmail())
    assert result["delivery"]["failed"] and not result["delivery"]["delivered"]
    step = next(row for row in core.load_sequence(warm_run_id, contact_id="c_james") if row["touch"] == 1)
    assert step["status"] not in {"sent", "copy_ready"}


def test_recipient_resolution_intro_note_goes_to_connector():
    contacts = {"c_target": {"id": "c_target", "name": "Target Person"},
                "c_conn": {"id": "c_conn", "name": "Connector One", "centre": "connector"}}
    intro = {"contact": "c_target", "kind": "intro_note", "recipient": "Connector One", "channel": "email"}
    plain = {"contact": "c_target", "kind": "first_email", "channel": "email"}
    emails = {"c_conn": "conn@example.test", "Target Person": "target@example.test"}
    assert core.recipient_for(intro, contacts, emails) == "conn@example.test"
    assert core.recipient_for(plain, contacts, emails) == "target@example.test"
    assert core.recipient_for(plain, contacts, {}) is None


def test_manual_compose_can_be_addressed_in_gmail_after_formatting(compose_run, without_gmail_api):
    trace = core.load_trace(compose_run)
    draft = next(row for row in trace["drafts"]
                 if row["contact"] == "c_mei" and row["touch"] == 1 and row["channel"] == "email")
    draft["formatting"] = [{"text": draft["text"], "bold": True}]
    core.save_trace(trace)
    result = CoreBackend(offline=True).action(compose_run, "send", dict(
        contact_ids=["c_mei"], touch=1, prefer_email=True, send_mode="gmail_compose",
        approved=True, address_in_gmail=True))
    compose, = result["compose"]
    query = parse_qs(urlsplit(compose["url"]).query, keep_blank_values=True)
    assert query["to"] == [""]
    assert query["body"] == [draft["text"]]
    assert "delivery" not in result


def test_unconfirmed_email_can_repeat_review_until_marked_sent(compose_run, without_gmail_api):
    from agent.outreach_history import update_history

    scope = dict(contact_ids=["c_mei"], touch=1, prefer_email=True,
                 recipient_emails={"c_mei": "mei@uob.example"})
    send = dict(scope, approved=True, send_mode="gmail_compose")
    trace = core.load_trace(compose_run)
    draft = next(row for row in trace["drafts"] if row["id"] == "d_c_mei")
    draft.update(offer="", original={"subject": draft["subject"], "text": draft["text"]})
    core.save_trace(trace)
    prepared = core.send(compose_run, **send)["outcomes"][0]
    checks = core.run_checks(compose_run, **scope)
    assert next(row for row in checks if row["id"] == "sequence")["result"] == "pass"
    core.edit_draft(compose_run, "c_mei", "email", 1, text=draft["text"], subject="Updated subject")
    retry = core.send(compose_run, **send)
    assert parse_qs(urlsplit(retry["compose"][0]["url"]).query)["su"] == ["Updated subject"]
    assert retry["outcomes"][0]["id"] == prepared["id"]
    assert len(core.load_trace(compose_run)["outcomes"]) == 1
    update_history(compose_run, prepared["id"], operation="confirm")
    assert not core.send(compose_run, **send)["outcomes"]
