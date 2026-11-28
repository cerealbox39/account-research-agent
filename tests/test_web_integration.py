"""Exercise the real offline Core through the UI's HTTP boundary."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent import core, run, sources
from agent.web import create_app


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline UI accessed the network"))
    with TestClient(create_app(offline=True), base_url="http://localhost") as client:
        result = client.post("/api/runs", json={"company": "Meridian Bank"})
        assert result.status_code == 200, result.text
        yield client, result.json(), tmp_path


def post(client, view, action, **data):
    run_id = view["trace"]["run_id"]
    response = client.post(f"/api/runs/{run_id}/{action}", json={"data": data})
    assert response.status_code == 200, response.text
    return response.json()


def test_partner_evidence_reaches_contacts_without_changing_core_values(workspace):
    client, view, _root = workspace
    assert view["contacts"]["partner_evidence"]
    assert {row["status"] for row in view["contacts"]["partner_evidence"]} == {"none"}
    rows = [
        {"id": "example-confirmed", "partner": "Example Consulting", "status": "confirmed-with-source",
         "source_url": "https://example.com/account-work", "event_date": "2026-06-14",
         "summary": "The partner delivered platform work for this account."},
        {"id": "example-possible", "partner": "Example Technology", "status": "possible-unconfirmed",
         "source_url": None, "event_date": None, "summary": None},
        {"id": "example-none", "partner": "Example Services", "status": "none",
         "source_url": None, "event_date": None, "summary": None},
    ]
    rows.sort(key=lambda row: row["id"])
    trace = core.load_trace(view["trace"]["run_id"])
    trace["partner_evidence"] = rows
    core.save_trace(trace)
    response = client.get(f"/api/runs/{trace['run_id']}")
    assert response.status_code == 200
    assert response.json()["contacts"]["partner_evidence"] == rows
    assert response.json()["trace"]["partner_evidence"] == rows


def test_contacts_remain_available_for_traces_before_partner_research(workspace):
    client, view, _root = workspace
    trace = core.load_trace(view["trace"]["run_id"])
    del trace["partner_evidence"]
    core.save_trace(trace)
    response = client.get(f"/api/runs/{trace['run_id']}")
    assert response.status_code == 200
    assert response.json()["contacts"]["partner_evidence"] == []
    assert response.json()["contacts"]["buying_centres"] == view["contacts"]["buying_centres"]


def test_real_comments_and_bug_reports_survive_a_reload(workspace):
    client, view, _root = workspace
    assert not view["unavailable"]
    assert view["trace"]["drafts"][0]["contact"]
    assert view["sequence"][0]["contact"]
    fact = view["trace"]["facts"][0]
    note = post(client, view, "comment", quote=fact["claim"], section="evidence", author="Rep",
                text="Use this when planning the outreach", fact_id=fact["id"])
    account_note = post(client, view, "comment", quote="Meridian Bank", section="account", author="Rep",
                        text="Ask about the team’s priorities")
    bug = post(client, view, "bug-feedback", text="Please check the small-screen layout")
    run_id = view["trace"]["run_id"]
    reloaded = client.get(f"/api/runs/{run_id}").json()
    assert {row["id"] for row in reloaded["notes"]} == {note["id"], account_note["id"]}
    assert note["timestamp"] and note["quote"] == fact["claim"]
    assert reloaded["research_feedback"] == [bug]
    assert bug["section"] == "Application bug" and bug["status"] == "pending"
    assert reloaded["rules"]["candidates"] == []
    assert reloaded["contacts"]["partner_evidence"] == reloaded["trace"]["partner_evidence"]
    assert client.get(f"/api/runs/{run_id}/trace").json() == reloaded["trace"]


def test_real_source_failure_blocks_send_even_when_every_warning_is_acknowledged(workspace):
    client, view, root = workspace
    draft = next(row for row in view["trace"]["drafts"] if row["id"] == "d_c_james_01")
    post(client, view, "edit-draft", contact_id="c_james", channel="email", touch=1,
         text=draft["text"] + "\nOur product eliminates all business risk.")
    scope = {"contact_ids": ["c_james"], "touch": 1}
    checks = post(client, view, "checks", **scope)
    assert next(row for row in checks if row["id"] == "sourced_claims")["result"] == "fail"
    result = post(client, view, "send", **scope, approved=True,
                  acknowledged_warnings=[row["id"] for row in checks])
    assert not result["outcomes"] and not result["exports"]
    assert any(row["result"] == "fail" for row in result["checks"])
    assert not (root / "outbox").exists()
    assert not (root / "runs" / view["trace"]["run_id"] / "sent-log.yml").exists()


def test_real_dry_run_exports_then_reply_pauses_sequence(workspace):
    client, view, _root = workspace
    scope = {"contact_ids": ["c_james"], "touch": 1}
    checks = post(client, view, "checks", **scope)
    result = post(client, view, "send", **scope, approved=True,
                  acknowledged_warnings=[row["id"] for row in checks if row["result"] == "warn"])
    assert result["send_mode"] == "dry_run" and result["outcomes"][0]["status"] == "sent"
    assert set(result["exports"]) == {"md", "csv"}
    assert all(Path(path).is_file() for path in result["exports"].values())
    reply = post(client, view, "outcome", contact_id="c_james", touch=1,
                 status="replied", reply_tag="Interested")
    assert reply["suggested_referral"] == "c_linh"
    sequence = post(client, view, "sequence", contact_id="c_james")
    assert [step["status"] for step in sequence] == ["replied", "paused", "paused"]
