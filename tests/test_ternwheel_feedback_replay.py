import pytest

from agent import core, drafts, run, sources


def test_ternwheel_regenerates_after_typed_feedback_without_an_edit(tmp_path, monkeypatch):
    for relative in ("rules/rep-rules.md", "knowledge/positioning.md"):
        target = tmp_path / relative
        target.parent.mkdir()
        target.write_bytes((core.ROOT / relative).read_bytes())
    for module in (core, drafts, run):
        monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline replay accessed the network"))

    run_id, initial = core.start_run("Ternwheel Logistics", offline=True)
    contact, = initial["contacts"]
    email, linkedin, *follow_ups = initial["drafts"]
    assert (email["kind"], linkedin["kind"]) == ("first_email", "linkedin_note")
    assert len(follow_ups) == 2 and all(row["kind"] == "follow_up" for row in follow_ups)
    feedback = "Put the pilot question before the supporting detail in direct first emails."
    candidate, = core.submit_feedback(run_id, contact_id=contact["id"], text=feedback)
    assert (candidate["status"], candidate["origin"], candidate["text"]) == ("pending", "typed", feedback)
    assert core.load_trace(run_id)["feedback"][-1]["edits"] == []
    assert core.approve_rule(candidate["id"], run_id=run_id)["version"] == initial["versions"]["rules"] + 1

    rows = core.regenerate(run_id, contact_id=contact["id"])
    assert [row["id"] for row in rows] == [row["id"] for row in initial["drafts"]]
    regenerated, regenerated_linkedin, *regenerated_follow_ups = rows
    greeting, hook, ask, *closing = email["text"].split("\n\n")
    assert ask.startswith("Could we scope a pilot")
    assert regenerated["text"] == "\n\n".join([greeting, ask, hook, *closing])
    assert regenerated["facts_used"] == email["facts_used"]
    assert regenerated_linkedin["text"] == linkedin["text"]
    assert [row["text"] for row in regenerated_follow_ups] == [row["text"] for row in follow_ups]
    assert core.regenerate(run_id, contact_id=contact["id"]) == rows
