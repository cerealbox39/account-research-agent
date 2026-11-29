from fastapi.testclient import TestClient

from agent import core, run
from agent.approval import save_sequence
from agent.gmail import compose_url
from agent.web import create_app


def save_outreach(run_id, domain, name, *, mode="gmail_compose", channel="email", bounced=False):
    contact = {"id": "buyer", "name": name, "centre": "engineering_platform"}
    step = {"id": "draft-1", "contact": "buyer", "touch": 1, "channel": channel,
            "focus_signal": None, "kind": "first_email", "status": "bounced" if bounced else "sent"}
    outcome = {"id": "outbound-1", "contact": "buyer", "touch": 1, "channel": channel,
               "status": "sent", "send_mode": mode}
    if mode == "gmail_compose":
        outcome.update(to="contact@example.test",
                       compose_url=compose_url("contact@example.test", "Intro & pilot", "Hello,\n\nOriginal copy."))
    trace = {"run_id": run_id, "input": {"name": "UOB", "domain": domain}, "contacts": [contact],
             "drafts": [{**step, "recipient": name, "subject": "Saved draft", "text": "Saved text"}],
             "outcomes": [outcome]}
    if bounced:
        trace["outcomes"].append({**outcome, "id": "bounce-1", "status": "bounced"})
    run.save_trace(trace)
    save_sequence(run.trace_path(run_id).with_name("sequence.yml"), trace, mode, [
        step, {**step, "id": "draft-2", "touch": 2, "status": "scheduled"},
    ])


def test_account_history_confirm_and_log_reply_on_previous_run(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    save_outreach("current", "uob.com.sg", "Contact A", mode="dry_run")
    save_outreach("previous", "www.UOB.COM.SG.", "Connector B")
    save_outreach("unrelated", "other.example", "Other contact")
    client = TestClient(create_app(offline=True), base_url="http://localhost")
    history_url = "/api/runs/current/outreach-history"
    previous_message_url = "/api/runs/previous/outreach-history/outbound-1"

    rows = {row["run_id"]: row for row in client.get(history_url).json()["entries"]}
    assert set(rows) == {"current", "previous"}
    assert rows["current"]["status"] == "dry_run"
    assert not rows["current"]["can_confirm"] and not rows["current"]["can_reply"]
    prepared = rows["previous"]
    assert prepared["status"] == "compose_prepared"
    assert (prepared["recipient"], prepared["to"]) == ("Connector B", "contact@example.test")
    assert (prepared["subject"], prepared["body"]) == ("Intro & pilot", "Hello,\n\nOriginal copy.")
    assert prepared["can_confirm"] and not prepared["can_reply"]

    reply = {"operation": "reply", "reply_tag": "Not now", "text": "Try again next quarter.\nThanks!"}
    assert client.post(previous_message_url, json=reply).status_code == 400
    assert client.post(f"{history_url}/outbound-1", json={"operation": "confirm"}).status_code == 400
    assert client.post(previous_message_url, json={"operation": "confirm"}).status_code == 200
    assert client.post(previous_message_url, json={"operation": "confirm"}).status_code == 200
    assert client.post(previous_message_url, json={**reply, "text": "  "}).status_code == 400
    assert client.post(previous_message_url, json=reply).status_code == 200
    assert client.post(previous_message_url, json={**reply, "text": "Please follow up in March."}).status_code == 200

    reopened = TestClient(create_app(offline=True), base_url="http://localhost")
    updated = next(row for row in reopened.get(history_url).json()["entries"] if row["run_id"] == "previous")
    assert updated["status"] == "sent" and updated["confirmed_at"]
    assert not updated["can_confirm"] and updated["can_reply"]
    assert [row["text"] for row in updated["replies"]] == [reply["text"], "Please follow up in March."]
    assert all(row["tag"] == "Not now" and row["recorded_at"] for row in updated["replies"])
    assert [row["status"] for row in core.load_sequence("previous")] == ["replied", "paused"]
    assert len(core.load_trace("previous")["outcomes"]) == 2
    assert "next quarter" not in run.trace_path("previous").read_text()


def test_outreach_history_empty_unresolved_and_bounced(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run.save_trace({"run_id": "empty", "input": {"name": "UOB"}})
    save_outreach("other_unresolved", None, "Not matched by name")
    save_outreach("bounced", "uob.com.sg", "Contact A", bounced=True)
    client = TestClient(create_app(offline=True), base_url="http://localhost")
    assert client.get("/api/runs/empty/outreach-history").json()["entries"] == []
    assert client.get("/api/runs/missing/outreach-history").status_code == 404
    assert client.get("/api/runs/invalid!/outreach-history").status_code == 400
    path = "/api/runs/bounced/outreach-history"
    row, = client.get(path).json()["entries"]
    assert row["status"] == "bounced" and not row["can_reply"] and not row["can_confirm"]
    assert client.post(f"{path}/unknown", json={"operation": "confirm"}).status_code == 404


def test_manually_sent_whatsapp_can_receive_a_reply(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    save_outreach("whatsapp", "uob.com.sg", "Contact A", mode="dry_run", channel="whatsapp")
    client = TestClient(create_app(offline=True), base_url="http://localhost")
    path = "/api/runs/whatsapp/outreach-history"
    row, = client.get(path).json()["entries"]
    assert row["status"] == "manual_sent" and row["can_reply"]
    result = client.post(f"{path}/{row['id']}", json={
        "operation": "reply", "reply_tag": "Not now", "text": "Can you check back later?",
    })
    assert result.status_code == 200
