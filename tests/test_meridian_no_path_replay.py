import shutil
from functools import partial

import pytest

from agent import approval, config, core, drafts, positioning, run, sources
from agent.outreach_copy import FIRST_EMAIL_CTA
from agent.rep_rules import word_limit


@pytest.fixture
def meridian_demo(tmp_path, monkeypatch):
    root = core.ROOT
    for directory in ("config", "knowledge", "rules"):
        shutil.copytree(root / directory, tmp_path / directory)
    (tmp_path / "snapshots").symlink_to(root / "snapshots", target_is_directory=True)
    for module in (run, core, config, drafts, approval):
        monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(core, "write_connectors", partial(core.write_connectors, root=tmp_path))
    monkeypatch.setattr(core, "propose_positioning", partial(positioning.propose_positioning, root=tmp_path))
    monkeypatch.setattr(core, "apply_positioning", partial(positioning.apply_positioning, root=tmp_path))
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline replay accessed the network"))

    def start(positioned=False, *, warm=False):
        if not warm:
            assert core.update_settings("connectors", {"connectors": []})["connectors"] == []
        if positioned:
            proposal = core.refresh_positioning(offline=True)
            assert proposal["status"] == "pending"
            assert core.approve_positioning(proposal["id"])["version"] == 2
        return core.start_run("Meridian Bank", offline=True)

    return start


def saved_artifacts(run_id):
    trace = core.trace_path(run_id)
    return trace.read_bytes(), trace.with_name("sequence.yml").read_bytes()


def assert_stable_regeneration(run_id, regenerated, **options):
    saved = saved_artifacts(run_id)
    assert {row["id"]: row for row in core.regenerate(run_id, **options)} == {
        row["id"]: row for row in regenerated
    }
    assert saved_artifacts(run_id) == saved


def assert_checked_first_touch(run_id, contact_id):
    checks = core.run_checks(run_id, contact_ids=[contact_id], touch=1)
    assert {row["id"]: row["detail"] for row in checks if row["result"] == "fail"} == {}
    return [row["id"] for row in checks if row["result"] == "warn"]


@pytest.mark.parametrize("positioned", [False, True])
def test_meridian_no_path_runs_offline_through_send_and_feedback(meridian_demo, positioned):
    run_id, initial = meridian_demo(positioned)
    repeat_id, _ = core.start_run("Meridian Bank", offline=True)
    assert run_id != repeat_id
    assert tuple(data.replace(run_id.encode(), b"RUN_ID") for data in saved_artifacts(run_id)) == tuple(
        data.replace(repeat_id.encode(), b"RUN_ID") for data in saved_artifacts(repeat_id)
    )
    assert initial["versions"]["positioning"] == (2 if positioned else 1)
    assert all(initial["pipeline_status"][step] == "complete"
               for step in ("company", "contacts", "evidence", "route", "drafts"))
    assert initial["deal_size"]["band"] == "large" and initial["deal_size"]["override"] is None
    assert initial["route"]["name"] == "find_a_path" and initial["route"]["cold_fallback"]
    assert not any(connector["intro_gate"] for connector in initial["paths"]["connectors"])
    assert {(row["contact"], row["kind"]) for row in initial["drafts"]} == {
        (contact_id, kind) for contact_id in ("c_linh", "c_james")
        for kind in ("first_email", "linkedin_note", "follow_up")
    }
    for row in initial["drafts"]:
        assert (row["route"], row["label"], row["collapsed"]) == ("direct", "FALLBACK_COLD", False)
        assert "Maya" not in row["text"]
    assert_stable_regeneration(run_id, initial["drafts"])

    assert_checked_first_touch(run_id, "c_james")
    warnings = assert_checked_first_touch(run_id, "c_linh")
    sent = core.send(run_id, contact_ids=["c_linh"], touch=1, approved=True, acknowledged_warnings=warnings)
    assert sent["send_mode"] == "dry_run" and sent["exports"]
    assert [(row["contact"], row["status"]) for row in sent["outcomes"]] == [("c_linh", "sent")]

    candidates = core.submit_feedback(run_id, contact_id="c_james", tags=["too long"])
    candidate = next(row for row in candidates if row["kind"] == "hard" and word_limit(row["text"]))
    assert candidate["status"] == "pending"
    core.edit_rule(candidate["id"], text="Keep first emails under 90 words.")
    assert core.approve_rule(candidate["id"], run_id=run_id)["text"] == "Keep first emails under 90 words."
    regenerated = core.regenerate(run_id)
    assert {row["id"] for row in regenerated} == {row["id"] for row in initial["drafts"]} - {"d_c_linh_01"}
    james = next(row for row in regenerated if row["id"] == "d_c_james_01")
    assert james["word_count"] < 90 and FIRST_EMAIL_CTA in james["text"]
    assert core.load_sequence(run_id, contact_id="c_linh")[0]["status"] == "sent"
    assert_stable_regeneration(run_id, regenerated)
    assert_checked_first_touch(run_id, "c_james")


@pytest.mark.parametrize("contact_id", ["c_james", "c_linh"])
@pytest.mark.parametrize("tag", ["don't lead with security", "weak evidence", "wrong angle", "wrong person"])
@pytest.mark.parametrize(("positioned", "warm"), [(False, False), (True, False), (False, True)])
def test_meridian_replays_approved_feedback_tags(meridian_demo, contact_id, tag, positioned, warm):
    run_id, initial = meridian_demo(positioned, warm=warm)
    assert initial["versions"]["positioning"] == (2 if positioned else 1)
    assert initial["route"]["name"] == ("partner_or_warm_intro" if warm else "find_a_path")
    candidates = core.submit_feedback(run_id, contact_id=contact_id, tags=[tag])
    candidate = next(row for row in candidates if row["origin"] == "tag")
    assert core.approve_rule(candidate["id"], run_id=run_id)["version"] == 2
    regenerated = core.regenerate(run_id)
    assert {row["id"] for row in regenerated} == {row["id"] for row in initial["drafts"]}
    assert {row["model_response_key"] for row in regenerated}.isdisjoint(
        row["model_response_key"] for row in initial["drafts"]
    )
    assert_stable_regeneration(run_id, regenerated)
    for target in ("c_james", "c_linh"):
        assert_checked_first_touch(run_id, target)


@pytest.mark.parametrize("positioned", [False, True])
def test_meridian_no_path_replays_with_approved_pilot_first_rule(meridian_demo, positioned):
    ternwheel_id, ternwheel = core.start_run("Ternwheel Logistics", offline=True)
    contact, = ternwheel["contacts"]
    candidate, = core.submit_feedback(
        ternwheel_id, contact_id=contact["id"],
        text="Put the pilot question before the supporting detail in direct first emails.",
    )
    _, baseline = meridian_demo(positioned)
    approved = core.approve_rule(candidate["id"], run_id=ternwheel_id)

    run_id, trace = core.start_run("Meridian Bank", offline=True)
    _, replay = core.start_run("Meridian Bank", offline=True)
    assert trace["route"]["name"] == "find_a_path" and trace["route"]["cold_fallback"]
    assert trace["versions"]["rules"] == approved["version"]
    assert trace["versions"]["positioning"] == (2 if positioned else 1)
    assert trace["drafts"] == replay["drafts"]
    expected = {row["id"]: row for row in baseline["drafts"]}
    assert {row["id"] for row in trace["drafts"]} == expected.keys()
    for row in trace["drafts"]:
        before = expected[row["id"]]
        assert row["facts_used"] == before["facts_used"]
        assert row["model_response_key"] != before["model_response_key"]
        if row.get("cold_template") == "first_email":
            assert row["text"] == before["text"] and FIRST_EMAIL_CTA in row["text"]
            assert_checked_first_touch(run_id, row["contact"])
        elif row["kind"] == "first_email":
            greeting, fact, offer, *tail = before["text"].split("\n\n")
            assert offer.startswith("Could we scope a pilot")
            assert row["text"] == "\n\n".join([greeting, offer, fact, *tail])
            assert_checked_first_touch(run_id, row["contact"])
        else:
            assert row["text"] == before["text"]


@pytest.mark.parametrize("positioned", [False, True])
def test_meridian_no_path_replays_linh_missing_role_before_feedback(meridian_demo, positioned):
    run_id, initial = meridian_demo(positioned)
    assert initial["versions"]["rules"] == 1
    options = {"contact_id": "c_linh", "focus_signal": "e_missing_role"}
    regenerated = core.regenerate(run_id, **options)
    assert len(regenerated) == 4
    assert {(row["focus_signal"], row["route"], row["recipient"]) for row in regenerated} == {
        ("e_missing_role", "direct", "Linh Tran")
    }
    assert_stable_regeneration(run_id, regenerated, **options)
    assert_checked_first_touch(run_id, "c_linh")


@pytest.mark.parametrize(("contact_id", "focus_signal"), [
    ("c_linh", "e_missing_role"), ("c_james", "e_named_migration"),
])
def test_meridian_no_path_replays_focus_switch_with_word_limit(meridian_demo, contact_id, focus_signal):
    run_id, initial = meridian_demo(positioned=True)
    james = next(row for row in initial["drafts"] if row["id"] == "d_c_james_01")
    core.edit_draft(run_id, "c_james", "email", 1, text=james["text"].rsplit("\n\n", 1)[0])
    candidates = core.submit_feedback(run_id, contact_id="c_james", tags=["too long"])
    assert any(row["origin"] == "edit" for row in candidates)
    candidate = next(row for row in candidates if row["kind"] == "hard" and word_limit(row["text"]))
    core.edit_rule(candidate["id"], text="Keep first emails under 90 words.")
    core.approve_rule(candidate["id"], run_id=run_id)
    options = {"contact_id": contact_id, "focus_signal": focus_signal}
    regenerated = core.regenerate(run_id, **options)
    assert {row["focus_signal"] for row in regenerated} == {focus_signal}
    assert next(row for row in regenerated if row["kind"] == "first_email")["word_count"] < 90
    assert_stable_regeneration(run_id, regenerated, **options)
    assert_checked_first_touch(run_id, contact_id)
