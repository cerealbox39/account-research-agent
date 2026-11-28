"""Fixed non-claim text shared by draft rendering and send checks."""
import re

from .evidence_sources import iso_day
from .sources import profile_url, public_url

BOILERPLATE = {
    "greeting": "Hi {first_name},",
    "signoff": "Best,",
    "offer": "Could we scope a pilot?",
    "cta": "Would a short scope be useful?",
    "short_cta": "Open to a short scope?",
    "intro_ask": "Would you feel comfortable introducing me to {intro_person}?",
    "forward_ask": "Feel free to forward the separate blurb.",
    "easy_out": "No pressure if the timing isn't right.",
}
PERSON = re.compile(r"[^\W\d_]+(?:[ ’'\-][^\W\d_]+)*")


def outreach_lines(trace, draft):
    contacts = {row["id"]: row for row in trace["contacts"]}
    target = contacts.get(draft["contact"], {})
    recipient = draft["recipient"]
    direct = draft["route"] == "direct" or draft["channel"] == "forwardable"
    warm = draft["route"] == "warm_intro"
    is_intro = draft["kind"] == "intro_note"

    def dated_path(row):
        return public_url(row.get("source")) and iso_day(row.get("event_date"))

    target_name = target.get("name", "")
    target_sourced = PERSON.fullmatch(target_name) and profile_url(target.get("profile_url"))
    if direct:
        recipient_sourced = target_sourced and recipient == target_name
    elif warm:
        recipient_sourced = any(
            row["intro_gate"] and row["target_id"] == draft["contact"] and row["name"] == recipient
            and (dated_path(row) or (
                (contact := contacts.get(row["id"], {})).get("role_status") == "rep-confirmed"
                and contact["centre"] == "connector" and contact["name"] == recipient
            ))
            for row in trace["paths"]["connectors"]
        )
    else:
        recipient_sourced = any(row["name"] == recipient and row["status"] == "confirmed" and dated_path(row)
                                for row in trace["paths"]["partners"])
    lines = {key: BOILERPLATE[key] for key in ("signoff", "offer", "cta", "short_cta")}
    if recipient_sourced and PERSON.fullmatch(recipient):
        lines["greeting"] = BOILERPLATE["greeting"].format(first_name=recipient.split()[0])
    if is_intro and not direct and recipient_sourced and target_sourced:
        lines["intro_ask"] = BOILERPLATE["intro_ask"].format(intro_person=target_name)
        lines["forward_ask"] = BOILERPLATE["forward_ask"]
        lines["easy_out"] = BOILERPLATE["easy_out"]
    return lines
