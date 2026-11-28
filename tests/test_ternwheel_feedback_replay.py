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
    email, linkedin = initial["drafts"]
    feedback = "Put the pilot question before the supporting detail in direct first emails."
    candidate, = core.submit_feedback(run_id, contact_id=contact["id"], text=feedback)
    assert (candidate["status"], candidate["origin"], candidate["text"]) == ("pending", "typed", feedback)
    assert core.load_trace(run_id)["feedback"][-1]["edits"] == []
    assert core.approve_rule(candidate["id"], run_id=run_id)["version"] == initial["versions"]["rules"] + 1

    regenerated, regenerated_linkedin = core.regenerate(run_id, contact_id=contact["id"])
    greeting, hook, ask, cta, signoff = email["text"].split("\n\n")
    assert ask == "Could we scope a pilot?"
    assert regenerated["text"] == "\n\n".join([greeting, ask, hook, cta, signoff])
    assert regenerated["facts_used"] == email["facts_used"]
    assert regenerated_linkedin["text"] == linkedin["text"]
    assert core.regenerate(run_id, contact_id=contact["id"]) == [regenerated, regenerated_linkedin]
