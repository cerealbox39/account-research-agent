import json
import subprocess
from functools import partial

import pytest
import yaml

from agent import cli, config, core, drafts, feedback, positioning, run, sources
from agent.rep_rules import word_limit
from agent.trace import RULES_SECTIONS


def git(path, *args):
    return subprocess.run(["git", *args], cwd=path, check=True, text=True, capture_output=True).stdout.strip()


@pytest.fixture
def length_candidates(monkeypatch):
    def model(_snapshots, _spend, _model, _prompt, inputs):
        return {"candidates": [
            {"origin": "edit" if inputs["edits"] else "tag", "kind": "hard", "text": "Keep first emails under 75 words."},
        ]}

    monkeypatch.setattr(feedback, "model_json", model)


def test_shorter_edit_approval_and_regeneration(tmp_path, monkeypatch, capsys, warm_sequence, length_candidates):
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
    run_id, initial = warm_sequence()
    _, repeat = warm_sequence()
    assert {key: initial[key] for key in RULES_SECTIONS} == {key: repeat[key] for key in RULES_SECTIONS}
    original = next(row for row in initial["drafts"] if row["id"] == "d_c_james_01")
    shorter = original["text"].rsplit("\n\n", 1)[0]
    edited = core.edit_draft(run_id, "c_james", "email", 1, text=shorter)
    assert edited["word_count"] < original["word_count"]
    old = rules_path.read_text()
    assert cli.main(["feedback", run_id, "--contact", "c_james", "--tag", "too long"]) == 0
    candidates = json.loads(capsys.readouterr().out)
    assert all(row["status"] == "pending" for row in candidates)
    assert any(row["origin"] == "edit" for row in candidates)
    candidate = next(row for row in candidates if row["kind"] == "hard" and word_limit(row["text"]))
    reviewed_text = "Keep first emails under 90 words."
    assert cli.main(["rules", "edit", candidate["id"], "--text", reviewed_text]) == 0
    capsys.readouterr()
    limit = word_limit(reviewed_text)
    assert rules_path.read_text() == old
    assert core.list_rules(run_id=run_id)["version"] == 1
    assert cli.main(["rules", "approve", candidate["id"]]) == 0
    approved = json.loads(capsys.readouterr().out)
    assert approved["version"] == 2 and approved["text"] == reviewed_text
    assert git(tmp_path, "show", "--format=", "--name-only", "HEAD") == "rules/rep-rules.md"
    assert git(tmp_path, "diff", "--cached", "--name-only") == "knowledge/positioning.md"
    assert cli.main(["regenerate", run_id]) == 0
    output = capsys.readouterr().out
    assert "rules v2" in output and approved["text"] in output
    draft = next(row for row in core.load_trace(run_id)["drafts"] if row["id"] == original["id"])
    assert draft["word_count"] <= limit and "Would you be open to a quick intro call?" in draft["text"]
    assert draft["model_response_key"] != original["model_response_key"]
    _, approved_first = warm_sequence()
    _, approved_second = warm_sequence()
    assert approved_first["rules_hash"] == approved_second["rules_hash"]
    assert approved_first["drafts"] == approved_second["drafts"] == core.load_trace(run_id)["drafts"]
    over_limit = draft["text"] + " word" * (limit + 1 - draft["word_count"])
    with pytest.raises(ValueError, match="word limit"):
        core.edit_draft(run_id, "c_james", "email", 1, text=over_limit)
    assert core.edit_rule(approved["id"], enabled=False)["version"] == 3
    assert core.edit_draft(run_id, "c_james", "email", 1, text=over_limit)["word_count"] == limit + 1


@pytest.mark.parametrize(("contact_id", "with_edit"), [
    ("c_james", True),
    ("c_james", False),
    ("c_linh", False),
], ids=["james-shorter-edit", "james-tag-only", "linh-tag-only"])
def test_too_long_after_positioning_approval(
    tmp_path, monkeypatch, contact_id, with_edit, warm_sequence, length_candidates, positioning_replay_pages,
):
    for relative in ("rules/rep-rules.md", "knowledge/positioning.md"):
        target = tmp_path / relative
        target.parent.mkdir()
        target.write_bytes((core.ROOT / relative).read_bytes())
    for module in (run, core, drafts):
        monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(core, "propose_positioning", partial(positioning.propose_positioning, root=tmp_path))
    monkeypatch.setattr(core, "apply_positioning", partial(positioning.apply_positioning, root=tmp_path))
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline feedback accessed the network"))

    proposal = core.refresh_positioning(offline=True)
    assert proposal["status"] == "pending"
    next_version = core.positioning_version() + 1
    assert core.approve_positioning(proposal["id"])["version"] == next_version
    run_id, initial = warm_sequence()
    assert initial["versions"]["positioning"] == next_version
    original = next(row for row in initial["drafts"] if row["id"] == "d_c_james_01")
    if with_edit:
        core.edit_draft(run_id, "c_james", "email", 1, text=original["text"].rsplit("\n\n", 1)[0])
    candidates = core.submit_feedback(run_id, contact_id=contact_id, tags=["too long"])
    assert any(row["origin"] == ("edit" if with_edit else "tag") for row in candidates)
    candidate = next(row for row in candidates if row["kind"] == "hard" and word_limit(row["text"]))
    candidate = core.edit_rule(candidate["id"], text="Keep first emails under 90 words.")
    approved = core.approve_rule(candidate["id"], run_id=run_id)
    assert (approved["version"], approved["kind"], approved["text"]) == (2, "hard", candidate["text"])

    regenerated = core.regenerate(run_id)
    james = next(row for row in regenerated if row["id"] == original["id"])
    assert james["word_count"] <= word_limit(approved["text"]) and "Would you be open to a quick intro call?" in james["text"]
    assert james["model_response_key"] != original["model_response_key"]
    assert {row["contact"] for row in regenerated} == {"c_james", "c_linh"}
    for target in ("c_james", "c_linh"):
        checks = core.run_checks(run_id, contact_ids=[target], touch=1)
        assert next(check["result"] for check in checks if check["id"] == "sourced_claims") == "pass"
        assert core.regenerate(run_id, contact_id=target) == [row for row in regenerated if row["contact"] == target]

    assert core.regenerate(run_id) == regenerated
    trace_path = core.trace_path(run_id)
    sequence_path = trace_path.with_name("sequence.yml")
    saved = trace_path.read_bytes(), sequence_path.read_bytes()
    assert core.regenerate(run_id) == regenerated
    assert (trace_path.read_bytes(), sequence_path.read_bytes()) == saved


def test_research_queue_notes_and_panel_preferences(tmp_path, monkeypatch):
    (tmp_path / "knowledge").mkdir()
    (tmp_path / "config").mkdir()
    target = tmp_path / "config" / "rep_prefs.yml"
    target.write_bytes((core.ROOT / "config" / "rep_prefs.yml").read_bytes())
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(core, "ROOT", tmp_path)
    run_id, trace = core.start_run("UOB", offline=True)
    target_id = trace["drafts"][0]["contact"]
    fact = trace["facts"][0]
    note = core.add_research_comment(run_id, quote=fact["claim"], section="evidence", author="Rep",
                                     text="Useful on the next draft", fact_id=fact["id"])
    assert core.list_research_notes(run_id) == [note]
    assert note["timestamp"] and note["quote"] == fact["claim"]
    with pytest.raises(sources.MissingSnapshot, match="Missing offline snapshot for model"):
        core.regenerate(run_id, contact_id=target_id, use_notes=True)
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


def test_outcome_metrics_report_example_without_changing_scoring(warm_sequence):
    run_id, before = warm_sequence()
    core.send(run_id, contact_ids=["c_james"], touch=1, acknowledged_warnings=["role_status", "swap_the_name"])
    trace = core.load_trace(run_id)
    trace["input"]["domain"] = "sequence.example"
    core.save_trace(trace)
    core.record_outcome(run_id, "c_james", 1, status="replied", reply_tag="Interested")
    metric, = core.list_rules(run_id=run_id)["outcomes"]
    assert metric == {"run_id": run_id, "signal": "e_legacy_stack_hiring", "contacts": 1, "positive_replies": 1,
                      "contacts_per_positive_reply": 1.0, "example": True}
    assert core.load_trace(run_id)["evidence"] == before["evidence"]


def test_gtm_inbox_keeps_requests_when_draft_analysis_fails_and_shows_run_outcomes(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from agent.web import create_app

    monkeypatch.setattr(run, "ROOT", tmp_path)
    ids = iter(("r_gtm_success", "r_gtm_failure"))
    monkeypatch.setattr(run, "new_run_id", lambda: next(ids))
    run_id, trace = run.start_trace("Acme", domain="acme.test")
    trace["mode"] = "live"
    trace["pipeline_status"] = dict.fromkeys(("company", "contacts", "evidence", "route"), "complete")
    trace["pipeline_status"]["drafts"] = "pending"
    core.save_trace(trace)
    failed_id, failed = run.start_trace("Acme", domain="acme.test")
    failed["mode"] = "live"
    failed["pipeline_status"] = {"company": "Provider failed"}
    core.save_trace(failed)

    def unavailable(*args, **kwargs):
        saved = core.load_trace(run_id)
        assert any(item["type"] == "draft_feedback" for item in saved["feedback"])
        raise sources.ResearchError("Analysis unavailable")

    monkeypatch.setattr(feedback, "model_json", unavailable)
    with TestClient(create_app(), base_url="http://localhost") as client:
        for action, data in [
            ("research-feedback", {"kind": "wrong", "section": "Recommended next step", "text": "Use plain language."}),
            ("bug-feedback", {"text": "The card flickers."}),
            ("feedback", {"text": "Make the draft shorter."}),
            ("feedback", {"text": "Make the draft shorter."}),
        ]:
            response = client.post(f"/api/runs/{run_id}/{action}", json={"data": data})
            assert response.status_code == 200, response.text
        inbox = client.get("/api/gtm-engineer").json()
    assert {row["run_id"]: row["status"] for row in inbox["runs"]} == {run_id: "success", failed_id: "failed"}
    assert len(inbox["requests"]) == 3
    assert {item["category"] for item in inbox["requests"]} == {"draft", "research", "bug"}
    assert {item["account"] for item in inbox["requests"]} == {"acme.test"}


def test_research_comment_accepts_why_now_excerpt_without_photo_notes():
    claim = "Ms Gillian Chua, UOB (seated right) and Mr David Nguyen, FPT (seated left) signed an MoU on 29 May 2026."
    trace = {"run_id": "r_uob", "feedback": [], "facts": [{"id": "f_mou", "claim": claim, "quote": claim}]}
    note = feedback.comment(trace, quote="UOB and Mr David Nguyen, FPT signed", section="why-now",
                            author="Rep", text="Lead with the MoU", fact_id="f_mou")
    assert (note["fact_id"], note["quote"]) == ("f_mou", "UOB and Mr David Nguyen, FPT signed")
    with pytest.raises(ValueError, match="known fact and excerpt"):
        feedback.comment(trace, quote="UOB and Mr Someone Else", section="why-now",
                         author="Rep", text="Not in the fact", fact_id="f_mou")


def test_bulk_active_rules_reach_writer_and_guard_stale_edits(tmp_path, monkeypatch):
    from agent.drafts import active_rules
    from agent.rep_rules import RULES_PATH
    path = tmp_path / RULES_PATH
    path.parent.mkdir()
    path.write_text("# Rep rules (version 1)\n\n## Hard\n- Do not include unverified numbers.\n\n## Soft\n- Old style.\n")
    monkeypatch.setattr(core, "ROOT", tmp_path)
    changes = {"text": "Do not include unverified numbers.\nMaximum first-email word count: 65\nUse short paragraphs.", "version": 1}
    core.update_settings("active_rules", changes)
    assert active_rules(path.read_text()) == {"hard": changes["text"].splitlines()[:2],
                                             "soft": ["Use short paragraphs."]}
    assert core.get_settings("active_rules")["version"] == 2
    with pytest.raises(ValueError, match="rules changed"):
        core.update_settings("active_rules", changes)
