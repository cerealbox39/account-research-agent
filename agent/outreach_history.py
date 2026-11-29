"""Read account outreach from saved runs and keep rep-confirmed activity locally."""

import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import parse_qs, urlsplit

from . import core
from .approval import REPLY_TAGS, canonical_domain


def _notes_path(run_id):
    return core.trace_path(run_id).with_name("outreach-history.json")


def _read_notes(run_id):
    try:
        return json.loads(_notes_path(run_id).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def _write_notes(run_id, notes):
    path = _notes_path(run_id)
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as temp:
        temporary_path = Path(temp.name)
        try:
            json.dump(notes, temp, ensure_ascii=False, indent=2)
            temp.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)


def _step_key(record):
    return record.get("contact"), record.get("touch"), record.get("channel")


def _compose_copy(outcome):
    try:
        url = urlsplit(outcome.get("compose_url") or "")
    except ValueError:
        return {}
    if (url.scheme, url.netloc, url.path) != ("https", "mail.google.com", "/mail/"):
        return {}
    query = parse_qs(url.query, keep_blank_values=True)
    return {key: values[0] for key, values in query.items() if key in {"su", "body"}}


def _entries(trace, notes):
    run_id = trace["run_id"]
    contacts = {row["id"]: row for row in trace.get("contacts", []) if "id" in row}
    drafts = {_step_key(row): row for row in trace.get("drafts", [])}
    outcomes = trace.get("outcomes", [])
    replies = {_step_key(row): row for row in outcomes if row.get("status") == "replied"}
    bounced = {_step_key(row) for row in outcomes if row.get("status") == "bounced"}
    for outcome in outcomes:
        if outcome.get("status") != "sent":
            continue
        key = _step_key(outcome)
        draft = drafts.get(key, {})
        contact = contacts.get(key[0], {})
        entry_notes = notes.get(outcome["id"], {})
        mode = outcome.get("send_mode")
        sent_at = entry_notes.get("confirmed_at")
        saved_replies = entry_notes.get("replies", [])
        legacy_reply = replies.get(key)
        if legacy_reply and not any(row.get("outcome_id") == legacy_reply["id"] for row in saved_replies):
            saved_replies = [{"tag": legacy_reply.get("reply_tag"), "text": None, "recorded_at": None}, *saved_replies]
        if mode == "gmail_compose":
            status = "sent" if sent_at else "compose_prepared"
            copy = _compose_copy(outcome)
            subject, body = copy.get("su"), copy.get("body")
        else:
            if mode == "dry_run":
                # Bulk dry runs only create copy_ready events for non-email channels.
                status = "dry_run" if key[2] == "email" else "manual_sent"
            else:
                status = "sent" if mode == "gmail_send" else "unverified"
            subject, body = draft.get("subject"), draft.get("text")
        if key in bounced and status in {"sent", "compose_prepared", "manual_sent"}:
            status = "bounced"
        yield {
            "run_id": run_id, "id": outcome["id"],
            "recipient": draft.get("recipient") or contact.get("name") or "Unknown recipient",
            "to": outcome.get("to"), "channel": key[2], "touch": key[1],
            "subject": subject, "body": body, "status": status, "confirmed_at": sent_at,
            "prepared_copy": mode == "gmail_compose",
            "replies": [{field: reply.get(field) for field in ("tag", "text", "recorded_at")}
                        for reply in saved_replies],
            "can_confirm": mode == "gmail_compose" and not sent_at and key not in bounced,
            "can_reply": status in {"sent", "manual_sent"},
        }


def _domain(account):
    return canonical_domain(account.get("domain") or "")


def load_history(run_id):
    current = core.load_trace(run_id)
    domain = _domain(current["input"])
    entries = list(_entries(current, _read_notes(run_id)))
    if domain:
        for row in core.list_runs():
            other = row["run_id"]
            if other != run_id and _domain(row) == domain:
                trace = core.load_trace(other)
                if _domain(trace["input"]) == domain:
                    entries.extend(_entries(trace, _read_notes(other)))
    reply_tags = sorted(REPLY_TAGS.values())
    return {"entries": entries, "reply_tags": reply_tags}


def update_history(run_id, outcome_id, *, operation, reply_tag=None, text=None):
    trace = core.load_trace(run_id)
    notes = _read_notes(run_id)
    entry = next((row for row in _entries(trace, notes) if row["id"] == outcome_id), None)
    if not entry:
        raise FileNotFoundError("Outreach entry not found")
    changed = notes.setdefault(outcome_id, {})
    now = datetime.now(timezone.utc).isoformat()
    if operation == "confirm":
        if entry["confirmed_at"]:
            return
        if not entry["can_confirm"]:
            raise ValueError("Only a prepared Gmail compose can be marked sent")
        changed["confirmed_at"] = now
    elif operation == "reply":
        tag = REPLY_TAGS.get((reply_tag or "").strip().casefold())
        text = (text or "").strip()
        if not entry["can_reply"] or not tag or not 1 <= len(text) <= 10000:
            raise ValueError("A sent message, reply type, and reply text are required")
        outbound = next(row for row in trace["outcomes"] if row["id"] == outcome_id)
        key = _step_key(outbound)
        step = next((row for row in core.load_sequence(run_id) if _step_key(row) == key), None)
        reply = {"tag": tag, "text": text, "recorded_at": now}
        if step and step["status"] in {"sent", "opened"}:
            # Use the existing transition so future touches are paused or stopped.
            result = core.record_outcome(run_id, key[0], key[1], status="replied", reply_tag=tag)
            reply["outcome_id"] = result["id"]
        changed.setdefault("replies", []).append(reply)
    else:
        raise ValueError("Unknown outreach history action")
    _write_notes(run_id, notes)
