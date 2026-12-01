"""Match saved outreach against Gmail and read replies from the matched threads."""
import base64
import binascii
import re
from email.utils import getaddresses

from .gmail import GmailSetupError


def _header(message, name):
    return next((row.get("value") or "" for row in message.get("payload", {}).get("headers", [])
                 if (row.get("name") or "").casefold() == name.casefold()), "")


def _addresses(value):
    return {address.casefold() for _, address in getaddresses([value]) if address}


def _text(part):
    if part.get("filename"):
        return ""
    if part.get("mimeType") == "text/plain":
        data = part.get("body", {}).get("data", "")
        try:
            return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", errors="replace")
        except (ValueError, binascii.Error):
            return ""
    return "\n".join(filter(None, (_text(child) for child in part.get("parts", []))))


def _normalized(value):
    return " ".join(value.split())


def _date(message):
    value = message.get("internalDate", "")
    return int(value) if str(value).isdigit() else 0


def _get(resource, ident, format):
    try:
        return resource.get(userId="me", id=ident, format=format).execute()
    except Exception as error:
        if getattr(getattr(error, "resp", None), "status", None) == 404:
            return {}
        raise


def _sent_match(messages, entry):
    if entry["message_id"]:
        return _get(messages, entry["message_id"], "metadata")
    if not entry["since"] or not entry["subject"] or not entry["body"]:
        return None
    if not re.fullmatch(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+", entry["to"] or ""):
        return None
    query = f"to:{entry['to']} after:{max(0, entry['since'] // 1000 - 1)}"
    # Gmail's subject operator narrows the search. Match exact content below.
    subject_terms = " ".join(re.findall(r"\w+", entry["subject"]))
    if subject_terms:
        query += f' subject:"{subject_terms}"'
    page = messages.list(userId="me", labelIds=["SENT"], q=query, maxResults=20).execute()
    if page.get("nextPageToken"):
        return None
    matches = []
    for item in page.get("messages", []):
        candidate = _get(messages, item["id"], "full")
        text = _text(candidate.get("payload", {}))
        # Gmail may append a standard plain-text signature to the browser draft.
        text_before_signature = re.split(r"\r?\n-- \r?\n", text, maxsplit=1)[0]
        if (_date(candidate) >= entry["since"] and "SENT" in candidate.get("labelIds", [])
                and entry["to"].casefold() in _addresses(_header(candidate, "To"))
                and _normalized(_header(candidate, "Subject")) == _normalized(entry["subject"])
                and _normalized(entry["body"]) in {_normalized(text), _normalized(text_before_signature)}):
            matches.append(candidate)
    return matches[0] if len(matches) == 1 else None


def lookup_replies(service, entries, seen):
    users = service.users()
    messages, threads = users.messages(), users.threads()
    mailbox = users.getProfile(userId="me").execute().get("emailAddress", "").casefold()
    if not mailbox:
        raise GmailSetupError("Gmail did not identify the connected mailbox.")
    groups = {}
    for entry in entries:
        match = entry["match"]
        if not match or match["mailbox"] != mailbox:
            sent = _sent_match(messages, entry)
            if not sent or not sent.get("threadId") or not _date(sent):
                continue
            match = {"mailbox": mailbox, "thread": sent["threadId"],
                     "message": sent["id"], "sent_ms": _date(sent)}
        groups.setdefault(match["thread"], []).append((entry, match))

    for thread, matches in groups.items():
        response = _get(threads, thread, "full")
        by_id = {message["id"]: message for message in response.get("messages", [])}
        valid = [(entry, match) for entry, match in matches if match["message"] in by_id and
                 "SENT" in by_id[match["message"]].get("labelIds", [])
                 and entry["to"].casefold() in _addresses(_header(by_id[match["message"]], "To"))]
        results = {match["message"]: [] for _, match in valid}
        for message in sorted(by_id.values(), key=_date):
            labels = set(message.get("labelIds", []))
            if ({"DRAFT", "SPAM", "TRASH"} & labels or (mailbox, message["id"]) in seen
                    or _header(message, "Auto-Submitted").casefold() not in {"", "no"}):
                continue
            eligible = [(entry, match) for entry, match in valid if _date(message) > match["sent_ms"]
                        and entry["to"].casefold() in _addresses(_header(message, "From"))]
            if "SENT" in labels:
                # Gmail also labels replies to oneself as sent. Require a real
                # reply header tied to the tracked send before importing one.
                parents = set(re.findall(r"<[^<>\s]+>", _header(message, "In-Reply-To")))
                eligible = [(entry, match) for entry, match in eligible
                            if entry["to"].casefold() == mailbox
                            and mailbox in _addresses(_header(message, "To"))
                            and _header(by_id[match["message"]], "Message-ID").strip() in parents
                            and message["id"] not in results]
            if eligible:
                _, parent = max(eligible, key=lambda item: item[1]["sent_ms"])
                text = _text(message.get("payload", {})).strip() or message.get("snippet", "").strip()
                if text:
                    results[parent["message"]].append((message["id"], _date(message), text[:10000]))
        emitted = set()
        for entry, match in valid:
            replies = results[match["message"]] if match["message"] not in emitted else []
            emitted.add(match["message"])
            yield entry, match, replies
