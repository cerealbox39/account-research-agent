"""Read account outreach from saved runs and keep rep-confirmed activity locally."""

import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import parse_qs, urlsplit

from . import core
from .approval import REPLY_TAGS, canonical_domain
from .gmail import GmailSetupError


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
        gmail_sent_at = entry_notes.get("gmail_sent_at")
        saved_replies = entry_notes.get("replies", [])
        legacy_reply = replies.get(key)
        if legacy_reply and not any(row.get("outcome_id") == legacy_reply["id"] for row in saved_replies):
            saved_replies = [{"tag": legacy_reply.get("reply_tag"), "text": legacy_reply.get("text"), "recorded_at": None}, *saved_replies]
        if mode == "gmail_compose":
            status = "sent" if sent_at or gmail_sent_at else "compose_prepared"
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
            "gmail_sent_at": gmail_sent_at,
            "prepared_copy": mode == "gmail_compose",
            "replies": [{field: reply.get(field) for field in ("tag", "text", "recorded_at", "source", "received_at")}
                        for reply in saved_replies],
            "can_confirm": mode == "gmail_compose" and not sent_at and not gmail_sent_at and key not in bounced,
            "can_reply": status in {"sent", "manual_sent"},
        }


def pending_gmail_compose_ids(trace):
    outcomes = trace.get("outcomes", [])
    if not any(row.get("send_mode") == "gmail_compose" for row in outcomes):
        return []
    return [entry["id"] for entry in _entries(trace, _read_notes(trace["run_id"])) if entry["can_confirm"]]


def _domain(account):
    return canonical_domain(account.get("domain") or "")


def _account_traces(run_id):
    current = core.load_trace(run_id)
    yield current
    if current.get("demo_fixture"):
        return
    domain = _domain(current["input"])
    if domain:
        for row in core.list_runs():
            other = row["run_id"]
            if other != run_id and _domain(row) == domain:
                trace = core.load_trace(other)
                if not trace.get("demo_fixture") and _domain(trace["input"]) == domain:
                    yield trace


def load_history(run_id):
    return {"entries": [entry for trace in _account_traces(run_id)
                        for entry in _entries(trace, _read_notes(trace["run_id"]))],
            "reply_tags": sorted(REPLY_TAGS.values())}


def _millis(value):
    try:
        day = datetime.fromisoformat(value)
        return int((day if day.tzinfo else day.replace(tzinfo=timezone.utc)).timestamp() * 1000)
    except (TypeError, ValueError):
        return 0


def _sync_error(error, stage):
    status = getattr(getattr(error, "resp", None), "status", None)
    if status == 403:
        try:
            detail = json.loads(getattr(error, "content", b"{}"))["error"]
            reasons = {row.get("reason") for key in ("errors", "details")
                       for row in detail.get(key, []) if isinstance(row, dict)}
        except (ValueError, TypeError, AttributeError, KeyError):
            reasons = set()
        if reasons & {"accessNotConfigured", "SERVICE_DISABLED"}:
            return "Google reports that Gmail API is disabled for the project that issued your OAuth file. Enable it in that project, wait a few minutes, then refresh."
        if reasons & {"rateLimitExceeded", "userRateLimitExceeded", "quotaExceeded"}:
            return "Gmail's request limit was reached. Wait a few minutes before refreshing."
        if reasons & {"insufficientPermissions", "ACCESS_TOKEN_SCOPE_INSUFFICIENT"}:
            return "Google reports missing Gmail read permission. Use Reconnect Gmail and approve read-only access."
        return "Google denied mailbox access (HTTP 403). Check the Gmail API and Google Workspace app access settings for your OAuth project."
    if status == 401:
        return "Google rejected the saved sign-in (HTTP 401). Use Reconnect Gmail for the mailbox that sent the outreach."
    if status == 429 or isinstance(status, int) and 500 <= status < 600:
        return f"Gmail is temporarily unavailable (HTTP {status}). Wait a few minutes before refreshing."
    if isinstance(status, int):
        return f"Google returned HTTP {status} while {stage}."
    if isinstance(error, OSError) and stage == "reading Gmail":
        return "Account Cracker could not reach Gmail. Check the network connection on the computer running the app."
    return f"Reply sync failed while {stage} ({type(error).__name__}). Include this message when reporting the issue."


def sync_gmail(run_id):
    from .gmail import reply_service, reply_status
    from .gmail_replies import lookup_replies

    if not reply_status()["connected"]:
        return {**load_history(run_id), "gmail_sync": {"checked": 0, "imported": 0, "unmatched": 0}}
    entries, notes_by_run, seen = [], {}, set()
    for trace in _account_traces(run_id):
        rid = trace["run_id"]
        notes = notes_by_run[rid] = _read_notes(rid)
        seen.update((row.get("mailbox"), row["gmail_id"]) for item in notes.values()
                    for row in item.get("replies", []) if row.get("gmail_id"))
        outcomes = {row["id"]: row for row in trace.get("outcomes", [])}
        for entry in _entries(trace, notes):
            outbound = outcomes[entry["id"]]
            if entry["channel"] != "email" or not entry["to"] or entry["status"] == "bounced":
                continue
            if outbound["send_mode"] not in {"gmail_compose", "gmail_send"}:
                continue
            entries.append({**entry, "outbound": outbound,
                            "match": notes.get(entry["id"], {}).get("gmail_match"),
                            "since": _millis(outbound.get("prepared_at") or trace.get("research_date")),
                            "message_id": outbound.get("gmail_message_id")})
    if not entries:
        return {**load_history(run_id), "gmail_sync": {"checked": 0, "imported": 0, "unmatched": 0}}

    checked = imported = 0
    stage = "reading Gmail"
    try:
        for entry, match, messages in lookup_replies(reply_service(), entries, seen):
            stage = "saving outreach history"
            rid, oid = entry["run_id"], entry["id"]
            notes = notes_by_run[rid]
            saved = notes.setdefault(oid, {})
            saved["gmail_match"] = match
            saved["gmail_sent_at"] = datetime.fromtimestamp(match["sent_ms"] / 1000, timezone.utc).isoformat()
            replies = saved.setdefault("replies", [])
            for message_id, received_ms, text in messages:
                if (match["mailbox"], message_id) in seen:
                    continue
                seen.add((match["mailbox"], message_id))
                if any(reply.get("text") == text and not reply.get("gmail_id") for reply in replies):
                    continue
                reply = {"source": "gmail", "gmail_id": message_id, "mailbox": match["mailbox"],
                         "received_at": datetime.fromtimestamp(received_ms / 1000, timezone.utc).isoformat(),
                         "text": text}
                outbound = entry["outbound"]
                step = next((row for row in core.load_sequence(rid) if _step_key(row) == _step_key(outbound)), None)
                if step and step["status"] in {"sent", "opened"}:
                    event = core.record_outcome(rid, outbound["contact"], outbound["touch"],
                                                status="replied", reply_tag="Reply received")
                    reply["outcome_id"] = event["id"]
                replies.append(reply)
                imported += 1
            _write_notes(rid, notes)
            checked += 1
            stage = "reading Gmail"
    except ImportError:
        raise GmailSetupError("Install Gmail support with pip install -e '.[gmail]' and try again.") from None
    except GmailSetupError:
        raise
    except Exception as error:
        raise GmailSetupError(_sync_error(error, stage)) from None

    return {**load_history(run_id), "gmail_sync": {"checked": checked, "imported": imported,
                                                  "unmatched": len(entries) - checked}}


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
