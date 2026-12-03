"""Reply handling and the next sequence step for Tracked Accounts.

The reply watcher routine reads Gmail threads listed in state/track-state.yml.
A reply always pauses the sequence. The bot drafts a response for Brie and never auto-replies.
Stop or wrong person ends the sequence and queues a referral ask as a draft for Brie.
"""
import re

from .prefs import merged

STOP = re.compile(r"\b(?:stop|unsubscribe|remove me|take me off|do not (?:contact|email)|don't (?:contact|email)|not interested)\b", re.I)
WRONG = re.compile(r"\b(?:wrong person|not the right person|not my (?:area|remit)|you should (?:talk|speak) to|reach out to|try (?:my colleague|\w+ instead))\b", re.I)
LATER = re.compile(r"\b(?:not now|next quarter|later this year|circle back|in a few months|after (?:q\d|the new year))\b", re.I)


def classify_reply(text):
    """A first pass for the routine. The bot reads the reply and can override with a reason."""
    if STOP.search(text or ""):
        return "stop"
    if WRONG.search(text or ""):
        return "wrong_person"
    if LATER.search(text or ""):
        return "not_now"
    return "reply"


def apply_reply(thread, tag, *, received_at):
    """Return the updated thread and the action for the bot. Never an automatic reply."""
    thread = dict(thread)
    thread["last_reply_at"] = received_at
    thread["reply_tag"] = tag
    if tag == "stop":
        thread["status"] = "stopped"
        action = {"do": "draft_for_brie", "what": "referral_ask",
                  "note": "They asked to stop. The sequence is over. Draft a one-line referral ask to someone else at the same company for Brie to review. Do not send it automatically."}
    elif tag == "wrong_person":
        thread["status"] = "wrong_person"
        action = {"do": "draft_for_brie", "what": "referral_ask",
                  "note": "Wrong person. The sequence is over. Draft a referral ask that names only people already on this account's contact list, or 'whoever owns <pilot task>'."}
    else:
        thread["status"] = "replied"
        action = {"do": "draft_for_brie", "what": "reply",
                  "note": "A reply pauses every later step. Draft a human reply for Brie to edit. Never auto-reply."}
    return thread, action


def due_steps(track_state, preferences, today):
    """Steps due today or earlier on active threads with no reply.

    Email steps go to the send gate (auto) or the approval queue (manual).
    LinkedIn steps are copy-only reminders for Brie.
    """
    preferences = merged(preferences)
    mode = preferences["send"].get("mode")
    out = []
    for slug, entry in ((track_state or {}).get("tracked_accounts") or {}).items():
        for thread in entry.get("threads") or []:
            if thread.get("status") != "active":
                continue
            for row in preferences["sequence"]:
                step = row["step"]
                if step in (thread.get("steps_sent") or []) or step.startswith("day0"):
                    continue
                due = (thread.get("due") or {}).get(step)
                if not due or str(due) > str(today):
                    continue
                if row.get("channel") == "linkedin":
                    route = "copy_for_brie"
                elif mode == "auto":
                    route = "send_after_gate"
                else:
                    route = "queue_for_approval"
                out.append({"account": slug, "contact_id": thread.get("contact_id"), "thread_id": thread.get("thread_id"),
                            "step": step, "due": due, "route": route, "covers": row.get("covers")})
                break
    return out
