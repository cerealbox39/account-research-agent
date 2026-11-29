import subprocess
import sys

import pytest

from agent import cli, feedback, model, sources
from agent.sources import MissingSnapshot

TRACE = {"drafts": [{"contact": "c_1", "touch": 1, "day": 0, "channel": "email", "subject": "Hi", "text": "Hello"}]}
SENT = {"exports": {"md": "send-001.md"}, "outcomes": [{"status": "sent"}]}


def run_loop_feedback(monkeypatch, answers, submit):
    replies = iter(answers)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(replies))
    monkeypatch.setattr(cli, "run_checks", lambda run_id, **scope: [])
    monkeypatch.setattr(cli, "send", lambda run_id, **kwargs: SENT)
    monkeypatch.setattr(cli, "submit_feedback", submit)
    return cli.review_draft("r_test", TRACE)


def test_loop_reprompts_when_free_text_is_typed_at_the_tag_prompt(monkeypatch, capsys):
    calls = []

    def submit(run_id, *, contact_id, tags, text):
        calls.append({"contact_id": contact_id, "tags": tags, "text": text})
        return []

    answers = ["c_1", "1", "y", "", "make it shorter please", "Too long, ", ""]
    assert run_loop_feedback(monkeypatch, answers, submit) is None
    assert calls == [{"contact_id": "c_1", "tags": ["Too long"], "text": ""}]
    assert '"make it shorter please" is not a preset tag.' in capsys.readouterr().err


def test_loop_reports_missing_offline_feedback_snapshot_in_plain_words(monkeypatch, capsys):
    def submit(run_id, **kwargs):
        raise MissingSnapshot("Missing offline snapshot for model: snapshots/model/abc.json")

    answers = ["c_1", "1", "y", "", "", "Please skip the pleasantries."]
    assert run_loop_feedback(monkeypatch, answers, submit) == 1
    err = capsys.readouterr().err
    assert "The dry-run send is saved, but offline mode has no recorded model response for this feedback." in err
    assert "snapshots/model/abc.json" in err


def test_offline_free_text_feedback_fails_loudly_without_going_live(monkeypatch):
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline feedback accessed the network"))
    monkeypatch.setattr(model, "json_request", lambda *a, **kw: pytest.fail("Offline feedback called the model"))
    trace = {"run_id": "r_test", "mode": "offline", "contacts": [{"id": "c_1"}], "drafts": [], "feedback": [],
             "rule_candidates": [], "totals": {"tokens_in": 0, "tokens_out": 0, "cost_usd": 0},
             "versions": {"model": model.DEFAULT_MODEL}}
    with pytest.raises(MissingSnapshot):
        feedback.propose_rules(trace, {"max_spend": 1}, contact_id="c_1", tags=(), text="An unrecorded note.")
    assert trace["feedback"] == [] and trace["rule_candidates"] == []


def test_python_dash_m_agent_runs_the_cli():
    result = subprocess.run([sys.executable, "-m", "agent", "--help"], capture_output=True, text=True, cwd=cli.ROOT)
    assert result.returncode == 0, result.stderr
    assert "loop" in result.stdout
