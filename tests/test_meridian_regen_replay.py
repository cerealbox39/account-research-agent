import shutil
from functools import partial

import pytest

from agent import approval, config, core, drafts, run, sources
from agent.outreach_copy import outreach_lines


@pytest.fixture
def meridian(tmp_path, monkeypatch):
    for directory in ("config", "knowledge", "rules"):
        shutil.copytree(core.ROOT / directory, tmp_path / directory)
    for module in (approval, config, core, drafts, run):
        monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(core, "write_draft_settings", partial(drafts.write_draft_settings, root=tmp_path))
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline replay accessed the network"))
    return core.start_run("Meridian Bank", offline=True)


def artifacts(run_id):
    path = core.trace_path(run_id)
    return path.read_bytes(), path.with_name("sequence.yml").read_bytes()


def assert_stable(run_id, rows, **options):
    saved = artifacts(run_id)
    assert core.regenerate(run_id, **options) == rows
    assert artifacts(run_id) == saved


def first_touch_checks(run_id, contact_id):
    return {row["id"]: row["result"] for row in core.run_checks(run_id, contact_ids=[contact_id], touch=1)}


def test_bulk_regeneration_replays_standard_length(meridian):
    run_id, initial = meridian
    assert core.update_settings("drafts", {"length": "standard"})["length"] == "standard"
    rows = core.regenerate(run_id)
    assert {row["id"] for row in rows} == {row["id"] for row in initial["drafts"]}
    assert {row["model_response_key"] for row in rows}.isdisjoint(row["model_response_key"] for row in initial["drafts"])
    for row in rows:
        if row["channel"] == "linkedin":
            assert outreach_lines(initial, row)["offer"] in row["linkedin_message"]
    assert_stable(run_id, rows)
    for contact_id in ("c_linh", "c_james"):
        assert first_touch_checks(run_id, contact_id)["sourced_claims"] == "pass"


def test_linh_regeneration_changes_copy_when_settings_change(meridian):
    run_id, initial = meridian
    options = {"contact_id": "c_linh"}
    before = [row for row in initial["drafts"] if row["contact"] == "c_linh"]
    assert len(before) == 7
    assert core.regenerate(run_id, **options) == before
    core.update_settings("drafts", {"length": "standard"})
    rows = core.regenerate(run_id, **options)
    assert [row["id"] for row in rows] == [row["id"] for row in before]
    assert any(old["text"] != new["text"] for old, new in zip(before, rows))
    assert [row for row in core.load_trace(run_id)["drafts"] if row["contact"] != "c_linh"] == [
        row for row in initial["drafts"] if row["contact"] != "c_linh"
    ]
    assert_stable(run_id, rows, **options)


def test_priya_can_draft_on_demand_offline(meridian):
    run_id, initial = meridian
    assert not any(row["contact"] == "c_priya" for row in initial["drafts"])
    options = {"contact_id": "c_priya"}
    rows = core.regenerate(run_id, **options)
    assert [(row["recipient"], row["kind"], row["route"]) for row in rows] == [
        ("Priya Natarajan", kind, "direct") for kind in ("first_email", "linkedin_note", "follow_up", "follow_up")
    ]
    assert_stable(run_id, rows, **options)
    assert first_touch_checks(run_id, "c_priya")["sourced_claims"] == "pass"


@pytest.mark.parametrize("phrase", ["No pressure if you would rather check with them first.", "six-year-old Java batch job"],
                         ids=["boilerplate", "sourced-claim"])
def test_approved_banned_phrase_leaves_regenerated_drafts(meridian, phrase):
    run_id, initial = meridian
    text = f'Banned phrase: "{phrase}"'
    candidate, = core.submit_feedback(run_id, contact_id="c_linh", text=text)
    assert candidate["kind"] == "hard"
    core.edit_rule(candidate["id"], text=text)
    approved = core.approve_rule(candidate["id"], run_id=run_id)
    assert (approved["kind"], approved["text"], approved["version"]) == ("hard", text, 2)
    assert any(phrase in row["text"] or phrase in row["subject"] for row in initial["drafts"])
    assert first_touch_checks(run_id, "c_linh")["hard_rules"] == "fail"
    rows = core.regenerate(run_id)
    assert {row["id"] for row in rows} == {row["id"] for row in initial["drafts"]}
    assert all(phrase.casefold() not in (row["text"] + "\n" + row["subject"]).casefold() for row in rows)
    saved = core.load_trace(run_id)
    assert {row["id"]: row for row in saved["drafts"]} == {row["id"]: row for row in rows}
    assert (saved["facts"], saved["evidence"]) == (initial["facts"], initial["evidence"])
    assert_stable(run_id, rows)
    for contact_id in ("c_linh", "c_james"):
        checks = first_touch_checks(run_id, contact_id)
        assert checks["sourced_claims"] == checks["hard_rules"] == "pass"


def test_regeneration_blocks_touches_without_permitted_sourced_copy(meridian):
    run_id, initial = meridian
    candidate, = core.submit_feedback(run_id, contact_id="c_linh", text='Banned phrase: "six-year-old Java batch job"')
    core.edit_rule(candidate["id"], text='Banned phrase: "e"')
    core.approve_rule(candidate["id"], run_id=run_id)
    assert core.regenerate(run_id) == []
    steps = core.load_sequence(run_id)
    assert {row["id"] for row in steps} == {row["id"] for row in initial["drafts"]}
    assert all(row["status"] == "blocked" and "No sourced claim remains" in row["reason"] for row in steps)
    assert_stable(run_id, [])
    assert not core.send(run_id, approved=True, contact_ids=["c_linh"], touch=1)["exports"]


def test_sent_touch_does_not_use_the_only_permitted_replacement_claim(meridian, monkeypatch):
    run_id, initial = meridian
    james = [row for row in initial["drafts"] if row["contact"] == "c_james"]
    sent = next(row for row in james if row["kind"] == "first_email")
    follow_up = next(row for row in james if row["kind"] == "follow_up")
    assert core.record_outcome(run_id, "c_james", sent["touch"], status="sent")["status"] == "sent"
    trace = core.load_trace(run_id)
    banned_id, permitted_id = sent["facts_used"][0], follow_up["facts_used"][0]
    for card in trace["evidence"]:
        card["facts"] = [key for key in card["facts"] if key in {banned_id, permitted_id}]
    core.save_trace(trace)
    banned = drafts.fact_copy(next(row["claim"] for row in trace["facts"] if row["id"] == banned_id))
    candidate, = core.submit_feedback(run_id, contact_id="c_linh", text='Banned phrase: "six-year-old Java batch job"')
    core.edit_rule(candidate["id"], text=f'Banned phrase: "{banned}"')
    core.approve_rule(candidate["id"], run_id=run_id)
    monkeypatch.setattr(drafts, "model_json", lambda *args: {"drafts": {
        slot["id"]: {"text": ("{{proof}}\n\n" if slot["proof"] else "") + "{{fact}}\n\n{{offer}}"}
        for slot in args[-1]["slots"]
    }})

    options = {"contact_id": "c_james"}
    rows = core.regenerate(run_id, **options)
    assert [(row["id"], row["facts_used"]) for row in rows] == [(follow_up["id"], [permitted_id])]
    saved = next(row for row in core.load_trace(run_id)["drafts"] if row["id"] == sent["id"])
    assert saved == sent
    assert [row["status"] for row in core.load_sequence(run_id, **options)] == ["sent", "scheduled"]
    assert_stable(run_id, rows, **options)


@pytest.mark.parametrize("contact_id", ["c_linh", "c_james"])
def test_approved_banned_claim_replays_after_meridian_first_touch_is_sent(meridian, contact_id):
    run_id, initial = meridian
    sent = next(row for row in initial["drafts"] if row["contact"] == contact_id and row["touch"] == 1)
    assert core.record_outcome(run_id, contact_id, sent["touch"], status="sent")["status"] == "sent"
    phrase = "six-year-old Java batch job"
    candidate, = core.submit_feedback(run_id, contact_id="c_linh", text=f'Banned phrase: "{phrase}"')
    core.approve_rule(candidate["id"], run_id=run_id)

    rows = core.regenerate(run_id)
    assert {row["id"] for row in rows} == {row["id"] for row in initial["drafts"]} - {sent["id"]}
    assert all(phrase not in row["text"] and phrase not in row["subject"] for row in rows)
    assert next(row for row in core.load_trace(run_id)["drafts"] if row["id"] == sent["id"]) == sent
    assert core.load_sequence(run_id, contact_id=contact_id)[0]["status"] == "sent"
    assert_stable(run_id, rows)


@pytest.mark.parametrize("delivered", [False, True])
def test_regeneration_restores_selected_focus_after_all_unsent_touches_are_blocked(meridian, delivered):
    run_id, _ = meridian
    options = {"contact_id": "c_linh"}
    if delivered:
        assert core.record_outcome(run_id, "c_linh", 1, status="sent")["status"] == "sent"
    candidate, = core.submit_feedback(run_id, contact_id="c_linh", text='Banned phrase: "six-year-old Java batch job"')
    core.edit_rule(candidate["id"], text='Banned phrase: "e"')
    approved = core.approve_rule(candidate["id"], run_id=run_id)
    assert core.regenerate(run_id, **options, focus_signal="e_missing_role") == []
    assert {row["focus_signal"] for row in core.load_sequence(run_id, **options)
            if row["status"] == "blocked"} == {"e_missing_role"}
    core.edit_rule(approved["id"], enabled=False)

    rows = core.regenerate(run_id, **options)
    assert {row["focus_signal"] for row in rows} == {"e_missing_role"}
    assert_stable(run_id, rows, **options)
