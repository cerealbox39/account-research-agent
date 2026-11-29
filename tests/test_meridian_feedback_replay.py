from functools import partial

import pytest

from agent import core, drafts, positioning, run, sources
from agent.rep_rules import word_limit


@pytest.fixture
def positioned_meridian(tmp_path, monkeypatch):
    for relative in ("rules/rep-rules.md", "knowledge/positioning.md"):
        target = tmp_path / relative
        target.parent.mkdir()
        target.write_bytes((core.ROOT / relative).read_bytes())
    (tmp_path / "snapshots").symlink_to(core.ROOT / "snapshots", target_is_directory=True)
    for module in (run, core, drafts):
        monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(core, "propose_positioning", partial(positioning.propose_positioning, root=tmp_path))
    monkeypatch.setattr(core, "apply_positioning", partial(positioning.apply_positioning, root=tmp_path))
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline replay accessed the network"))

    proposal = core.refresh_positioning(offline=True)
    assert proposal["status"] == "pending"
    assert core.approve_positioning(proposal["id"])["version"] == 2
    run_id, initial = core.start_run("Meridian Bank", offline=True)
    assert initial["versions"]["positioning"] == 2
    return run_id, initial


def assert_stable_replay(run_id, regenerated, **options):
    trace_path = core.trace_path(run_id)
    sequence_path = trace_path.with_name("sequence.yml")
    saved = trace_path.read_bytes(), sequence_path.read_bytes()
    assert core.regenerate(run_id, **options) == regenerated
    assert (trace_path.read_bytes(), sequence_path.read_bytes()) == saved


def assert_sourced_first_touch(run_id, contact_id):
    checks = core.run_checks(run_id, contact_ids=[contact_id], touch=1)
    assert next(check["result"] for check in checks if check["id"] == "sourced_claims") == "pass"


@pytest.mark.parametrize("contact_id", ["c_james", "c_linh"])
@pytest.mark.parametrize(("tag", "rule"), [
    ("don't lead with security", "Open with a sourced engineering priority rather than a security point."),
    ("weak evidence", "Lead with the strongest dated, account-specific fact."),
    ("wrong angle", "Lead with the engineering priority most relevant to the recipient."),
    ("wrong person", "Tie the outreach angle to the recipient's documented responsibilities."),
])
def test_meridian_replays_approved_feedback_rules(positioned_meridian, contact_id, tag, rule):
    run_id, initial = positioned_meridian
    candidates = core.submit_feedback(run_id, contact_id=contact_id, tags=[tag])
    candidate = next(row for row in candidates if row["origin"] == "tag" and row["kind"] == "soft")
    assert candidate["status"] == "pending" and candidate["text"]
    core.edit_rule(candidate["id"], text=rule)
    assert core.list_rules(run_id=run_id)["version"] == 1
    approved = core.approve_rule(candidate["id"], run_id=run_id)
    assert (approved["status"], approved["version"]) == ("approved", 2)

    regenerated = core.regenerate(run_id)
    assert {row["id"] for row in regenerated} == {row["id"] for row in initial["drafts"]}
    initial_keys = {row["model_response_key"] for row in initial["drafts"]}
    assert initial_keys.isdisjoint(row["model_response_key"] for row in regenerated)
    assert_stable_replay(run_id, regenerated)
    for target in ("c_james", "c_linh"):
        assert_sourced_first_touch(run_id, target)


@pytest.mark.parametrize(("contact_id", "focus_signal"), [
    ("c_linh", "e_missing_role"),
    ("c_james", "e_named_migration"),
])
def test_meridian_replays_focus_switch_with_approved_word_limit(positioned_meridian, contact_id, focus_signal):
    run_id, initial = positioned_meridian
    james = next(row for row in initial["drafts"] if row["id"] == "d_c_james_01")
    core.edit_draft(run_id, "c_james", "email", 1, text=james["text"].rsplit("\n\n", 1)[0])
    candidates = core.submit_feedback(run_id, contact_id="c_james", tags=["too long"])
    candidate = next(row for row in candidates if row["kind"] == "hard" and word_limit(row["text"]))
    core.edit_rule(candidate["id"], text="Keep first emails under 90 words.")
    approved = core.approve_rule(candidate["id"], run_id=run_id)
    assert (approved["version"], approved["kind"], approved["text"]) == (2, "hard", "Keep first emails under 90 words.")

    options = {"contact_id": contact_id, "focus_signal": focus_signal}
    regenerated = core.regenerate(run_id, **options)
    assert regenerated and {row["contact"] for row in regenerated} == {contact_id}
    assert {row["focus_signal"] for row in regenerated} == {focus_signal}
    first_email, = [row for row in regenerated if row["kind"] == "first_email"]
    assert first_email["word_count"] < 90
    assert_stable_replay(run_id, regenerated, **options)
    assert_sourced_first_touch(run_id, contact_id)
