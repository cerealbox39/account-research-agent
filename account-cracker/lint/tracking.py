"""Route media findings through the same qualification gate, then dedupe."""
from .qualify import qualify_candidate


def scan_media(items, account, *, reference, delivered_ids):
    """Return new findings, gaps, and ids that were already delivered.

    An unchecked source is a gap. It is not reported as "no news".
    Items are marked delivered only by the caller, after the roundup includes them.
    """
    delivered = set(delivered_ids or [])
    fresh = []
    gaps = []
    duplicates = []
    for item in items:
        if not item.get("source_checked", False):
            gaps.append({
                "id": item["id"],
                "kind": item.get("kind"),
                "gap": item.get("gap") or "This source was not checked.",
            })
            continue
        if item["id"] in delivered:
            duplicates.append(item["id"])
            continue
        signal = qualify_candidate(item["candidate"], account, reference=reference)
        entry = {
            "id": item["id"],
            "kind": item.get("kind"),
            "signal": signal,
            "transcript_access": item.get("transcript_access"),
            "limitation": item.get("limitation"),
            "takeaways": list(item.get("takeaways") or []),
            "quotes": list(item.get("quotes") or []),
            "show_notes": item.get("show_notes"),
        }
        if signal["status"] != "accepted":
            entry["rejected"] = signal["reject_reason"]
        if item.get("transcript_access") not in {"transcript", "captions", "audio"}:
            if any(quote.get("timestamp") for quote in entry["quotes"]):
                entry["signal"] = {**signal, "status": "rejected", "reject_reason": "Timestamp quoted without a transcript, captions, or audio."}
            entry["limitation"] = entry["limitation"] or "No transcript, captions, or audio. Use show notes only and do not invent quotes."
        fresh.append(entry)
    return {"fresh": fresh, "gaps": gaps, "duplicates": duplicates}


def mark_delivered(delivered_ids, rundown):
    """Mark an item delivered only when the roundup actually included it."""
    updated = list(delivered_ids or [])
    for entry in rundown["fresh"]:
        if entry.get("rejected"):
            continue
        if entry["id"] not in updated:
            updated.append(entry["id"])
    return updated
