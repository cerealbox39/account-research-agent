"""Exercise the real offline Core through the UI's HTTP boundary."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent import core, crm, run, sources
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


def test_saved_report_exposes_names_roles_and_reporting_lines(workspace):
    client, view, _root = workspace
    saved = client.get(f"/api/runs/{view['trace']['run_id']}").json()
    people = {row["id"]: row for row in saved["trace"]["contacts"]}
    assert people["c_linh"]["reports_to"] == "c_priya"
    assert set(saved["contacts"]["direct_reports"]["c_priya"]) == {"c_linh", "c_james"}
    for rows in saved["contacts"]["buying_centres"].values():
        for row in rows:
            assert row["name"] == people[row["id"]]["name"]
            assert row["title"] == people[row["id"]]["title"]
            for child in saved["contacts"]["direct_reports"][row["id"]]:
                assert people[child]["name"] and people[child]["title"]


def test_meridian_evidence_copy_names_the_batch_job(workspace):
    _, view, _ = workspace
    migration = next(card for card in view["evidence"]["cards"] if card["signal"] == "named_migration")
    assert "batch job" in migration["why_it_matters"]


def test_meridian_api_labels_mock_crm_and_ambiguous_tool_evidence(workspace):
    _, view, _ = workspace
    crm_view = view["company"]["crm"]
    assert crm_view["label"] == "proprietary"
    assert {row["status"] for row in crm_view["relationships"]} == {"past_champion", "current_user", "replied"}
    assert all(row["owner"] for row in crm_view["relationships"])
    footprint = view["evidence"]["ai_footprint"]
    assert footprint["tools"] == ["AI coding assistant"]
    assert footprint["devin_position"] == "unknown"
    assert footprint["devin_position_basis"]


def test_saved_uob_history_and_private_context_through_http(workspace, monkeypatch):
    client, _view, root = workspace
    response = client.post('/api/runs', json={'company': 'UOB'})
    assert response.status_code == 200, response.text
    saved = response.json()
    run_id = saved['trace']['run_id']
    public_customers = (crm.ROOT / 'data/crm.yml').read_text(encoding='utf-8')
    (root / 'data').mkdir()
    (root / 'data/crm.yml').write_text(public_customers, encoding='utf-8')
    (root / 'data/crm.local.yml').write_text(
        'accounts:\n  uob.com.sg:\n    proprietary_info: Private CRM test note\n', encoding='utf-8',
    )
    monkeypatch.setattr(crm, 'ROOT', root)
    rows = client.get('/api/runs').json()
    row = next(item for item in rows if item['run_id'] == run_id)
    reopened = client.get(f'/api/runs/{run_id}').json()
    assert row['company'] == reopened['trace']['input']['name']
    assert row['draft_count'] == len(reopened['trace']['drafts']) > 0
    assert reopened['company']['proprietary_info'] == 'Private CRM test note'
    assert reopened['evidence']['icp_strength'] == 'strong'
    assert reopened['evidence']['lookalike']['name'] == 'OCBC'
    assert reopened['evidence']['ai_footprint']['devin_position'] == 'replaces'
    assert 'not proof of absence' in reopened['evidence']['ai_footprint']['devin_position_basis']
    assert 'not evidence of a relationship' in reopened['evidence']['lookalike']['why']
    assert all(draft['signal_strength_label'] in {'Strong signal', 'Light-touch opener'}
               for draft in reopened['trace']['drafts'])
    assert 'Private CRM test note' not in str(rows)
    assert 'Private CRM test note' not in client.get(f'/api/runs/{run_id}/trace').text
    for format in ('md', 'csv'):
        exported = client.get(f'/api/runs/{run_id}/export?format={format}')
        assert exported.status_code == 200
        assert 'Private CRM test note' not in exported.text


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
