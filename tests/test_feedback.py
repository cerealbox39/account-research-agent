import json
import subprocess

import pytest
import yaml

from agent import cli, config, core, drafts, run, sources
from agent.trace import RULES_SECTIONS


def git(path, *args):
    return subprocess.run(["git", *args], cwd=path, check=True, text=True, capture_output=True).stdout.strip()


def test_offline_shorter_edit_approval_and_regeneration(tmp_path, monkeypatch, capsys):
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Fixture Reviewer")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "fixture@example.test")
    for relative in ("rules/rep-rules.md", "knowledge/positioning.md"):
        target = tmp_path / relative
        target.parent.mkdir(exist_ok=True)
        target.write_bytes((core.ROOT / relative).read_bytes())
    rules_path = tmp_path / "rules" / "rep-rules.md"
    git(tmp_path, "init")
    git(tmp_path, "add", "rules/rep-rules.md")
    git(tmp_path, "commit", "-m", "Initial rulebook")
    git(tmp_path, "add", "knowledge/positioning.md")
    for module in (run, core, drafts):
        monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline feedback accessed the network"))
    run_id, initial = core.start_run("Meridian Bank", offline=True)
    _, repeat = core.start_run("Meridian Bank", offline=True)
    assert {key: initial[key] for key in RULES_SECTIONS} == {key: repeat[key] for key in RULES_SECTIONS}
    original = next(row for row in initial["drafts"] if row["id"] == "d_c_james_01")
    shorter = original["text"].rsplit("\n\n", 1)[0]
    edited = core.edit_draft(run_id, "c_james", "email", 1, text=shorter)
    assert edited["word_count"] < original["word_count"]
    old = rules_path.read_text()
    assert cli.main(["feedback", run_id, "--contact", "c_james", "--tag", "too long"]) == 0
    candidate, = json.loads(capsys.readouterr().out)
    assert (candidate["status"], candidate["kind"], candidate["origin"]) == ("pending", "hard", "edit")
    assert rules_path.read_text() == old
    assert core.list_rules(run_id=run_id)["version"] == 1
    assert cli.main(["rules", "approve", candidate["id"]]) == 0
    approved = json.loads(capsys.readouterr().out)
    assert approved["version"] == 2 and approved["text"] == "Keep first emails under 90 words."
    assert git(tmp_path, "show", "--format=", "--name-only", "HEAD") == "rules/rep-rules.md"
    assert git(tmp_path, "diff", "--cached", "--name-only") == "knowledge/positioning.md"
    assert cli.main(["regenerate", run_id]) == 0
    output = capsys.readouterr().out
    assert "rules v2" in output and "Keep first emails under 90 words." in output
    draft = next(row for row in core.load_trace(run_id)["drafts"] if row["id"] == original["id"])
    assert draft["word_count"] < 90 and "Open to a short scope?" in draft["text"]
    assert draft["model_response_key"] != original["model_response_key"]
    _, approved_first = core.start_run("Meridian Bank", offline=True)
    _, approved_second = core.start_run("Meridian Bank", offline=True)
    assert approved_first["rules_hash"] == approved_second["rules_hash"]
    assert approved_first["drafts"] == approved_second["drafts"] == core.load_trace(run_id)["drafts"]
    exactly_90 = draft["text"] + " word" * (90 - draft["word_count"])
    with pytest.raises(ValueError, match="word limit"):
        core.edit_draft(run_id, "c_james", "email", 1, text=exactly_90)
    assert core.edit_rule(approved["id"], enabled=False)["version"] == 3
    assert core.edit_draft(run_id, "c_james", "email", 1, text=exactly_90)["word_count"] == 90


def test_research_queue_notes_and_panel_preferences(tmp_path, monkeypatch):
    (tmp_path / "knowledge").mkdir()
    (tmp_path / "config").mkdir()
    target = tmp_path / "config" / "rep_prefs.yml"
    target.write_bytes((core.ROOT / "config" / "rep_prefs.yml").read_bytes())
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(core, "ROOT", tmp_path)
    run_id, trace = core.start_run("Meridian Bank", offline=True)
    fact = trace["facts"][0]
    note = core.add_research_comment(run_id, quote=fact["claim"], section="evidence", author="Rep",
                                     text="Useful on the next draft", fact_id=fact["id"])
    assert core.list_research_notes(run_id) == [note]
    assert note["timestamp"] and note["quote"] == fact["claim"]
    with pytest.raises(sources.MissingSnapshot, match="Missing offline snapshot for model"):
        core.regenerate(run_id, contact_id="c_james", use_notes=True)
    assert core.load_trace(run_id)["drafts"] == trace["drafts"]
    item = core.submit_research_feedback(run_id, kind="outdated", section="evidence", fact_id=fact["id"], text="Review the date")
    path = tmp_path / "knowledge" / "research-feedback.yml"
    assert not path.exists()
    with pytest.raises(ValueError, match="needs a live"):
        core.approve_research_feedback(run_id, item["id"], refresh_source=True)
    assert core.list_research_feedback(run_id)[0]["status"] == "pending"
    assert core.approve_research_feedback(run_id, item["id"])["status"] == "approved"
    assert yaml.safe_load(path.read_text())[0]["fact_id"] == fact["id"]
    assert core.load_trace(run_id)["facts"] == trace["facts"]
    monkeypatch.setattr(config, "ROOT", tmp_path)
    order = core.load_panel_order()
    assert core.save_panel_order(reversed(order)) == order[::-1]
    assert core.load_panel_order() == order[::-1]
    assert core.reset_panel_order() == order


def test_outcome_metrics_report_example_without_changing_scoring(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, before = core.start_run("Meridian Bank", offline=True)
    core.send(run_id, contact_ids=["c_james"], touch=1, acknowledged_warnings=["role_status", "swap_the_name"])
    core.record_outcome(run_id, "c_james", 1, status="replied", reply_tag="Interested")
    metric, = core.list_rules(run_id=run_id)["outcomes"]
    assert metric == {"run_id": run_id, "signal": "e_legacy_stack_hiring", "contacts": 1, "positive_replies": 1,
                      "contacts_per_positive_reply": 1.0, "example": True}
    assert core.load_trace(run_id)["evidence"] == before["evidence"]
