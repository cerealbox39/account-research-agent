import pytest
from fastapi.testclient import TestClient

from agent import core, run
from agent.approval import save_sequence
from agent.gmail import compose_url
from agent.outreach_history import pending_gmail_compose_ids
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
    assert pending_gmail_compose_ids(run.load_trace("previous")) == ["outbound-1"]

    reply = {"operation": "reply", "reply_tag": "Not now", "text": "Try again next quarter.\nThanks!"}
    assert client.post(previous_message_url, json=reply).status_code == 400
    assert client.post(f"{history_url}/outbound-1", json={"operation": "confirm"}).status_code == 400
    assert client.post(previous_message_url, json={"operation": "confirm"}).status_code == 200
    assert pending_gmail_compose_ids(run.load_trace("previous")) == []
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


@pytest.mark.parametrize("self_reply", [False, True])
def test_gmail_refresh_imports_only_replies_to_matched_sent_outreach(tmp_path, monkeypatch, self_reply):
    import base64

    from agent import gmail, outreach_history

    monkeypatch.setattr(run, "ROOT", tmp_path)
    save_outreach("current", "uob.com.sg", "Contact A")
    save_outreach("other", "other.example", "Other contact")
    trace = run.load_trace("current")
    trace["research_date"] = "2026-12-01"
    run.save_trace(trace)

    def message(ident, sender, text, *, sent=False, day=0):
        headers = {"From": sender, "To": "contact@example.test", "Subject": "Intro & pilot"}
        return {"id": ident, "threadId": "tracked", "internalDate": str(1796083200000 + day),
                "labelIds": ["SENT"] if sent else ["INBOX"], "payload": {
                    "headers": [{"name": name, "value": value} for name, value in headers.items()],
                    "mimeType": "text/plain", "body": {"data": base64.urlsafe_b64encode(text.encode()).decode()},
                }}

    sent = message("sent", "rep@example.test", "Hello,\r\n\r\nOriginal copy.", sent=True)
    similar = message("similar", "rep@example.test", "Different outreach.", sent=True)
    reply = message("reply", "Contact A <contact@example.test>", "Let's talk.", day=6000)
    unrelated = message("unrelated", "someone@example.test", "Unrelated body.", day=7000)
    earlier = message("earlier", "contact@example.test", "Before outreach.", day=-6000)
    mailbox_address = "contact@example.test" if self_reply else "rep@example.test"
    if self_reply:
        sent["payload"]["headers"][0]["value"] = mailbox_address
        sent["payload"]["headers"].append({"name": "Message-ID", "value": "<original@example.test>"})
        reply["labelIds"] = ["SENT", "INBOX"]
        reply["payload"]["headers"].append({"name": "In-Reply-To", "value": "<original@example.test>"})
        unrelated = message("unrelated", mailbox_address, "Separate outgoing message", sent=True, day=8000)
    detailed_lookups, queries = [], []

    class Request:
        def __init__(self, result):
            self.result = result

        def execute(self):
            return self.result

    class Mailbox:
        def users(self):
            return self

        def getProfile(self, **_):
            return Request({"emailAddress": mailbox_address})

        def messages(self):
            return self

        def threads(self):
            return self

        def list(self, **options):
            queries.append(options)
            return Request({"messages": [{"id": "sent"}, {"id": "similar"}]})

        def get(self, id, **_):
            detailed_lookups.append(id)
            return Request({"sent": sent, "similar": similar, "tracked": {"messages": [sent, reply, unrelated, earlier]}}[id])

    monkeypatch.setattr(gmail, "reply_status", lambda: {"connected": True})
    monkeypatch.setattr(gmail, "reply_service", Mailbox)
    before = outreach_history.load_history("current")
    assert before["entries"][0]["status"] == "compose_prepared" and not queries
    report = outreach_history.sync_gmail("current")
    assert report["gmail_sync"] == {"checked": 1, "imported": 1, "unmatched": 0}
    assert queries[0]["labelIds"] == ["SENT"]
    assert detailed_lookups == ["sent", "similar", "tracked"]
    entry, = report["entries"]
    assert entry["status"] == "sent" and entry["gmail_sent_at"] and not entry["can_confirm"]
    assert [(row["text"], row["source"]) for row in entry["replies"]] == [("Let's talk.", "gmail")]
    assert [row["status"] for row in core.load_sequence("current")] == ["replied", "paused"]
    again = outreach_history.sync_gmail("current")
    assert again["gmail_sync"]["imported"] == 0 and len(queries) == 1
    assert len(core.load_trace("current")["outcomes"]) == 2
    assert not outreach_history.load_history("other")["entries"][0]["replies"]


def test_sync_distinguishes_disabled_api_from_missing_consent():
    from types import SimpleNamespace
    from agent.outreach_history import _sync_error

    error = Exception()
    error.resp = SimpleNamespace(status=403)
    error.content = b'{"error":{"details":[{"reason":"SERVICE_DISABLED"}]}}'
    assert "disabled" in _sync_error(error, "reading Gmail")
    error.content = b'{"error":{"errors":[{"reason":"insufficientPermissions"}]}}'
    assert "read permission" in _sync_error(error, "reading Gmail")
