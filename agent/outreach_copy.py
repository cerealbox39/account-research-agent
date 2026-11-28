"""Fixed non-claim text shared by draft rendering and send checks."""
import re
from unicodedata import category

from .evidence_sources import iso_day
from .sources import profile_url, public_url

BOILERPLATE = {
    "greeting": "Hi {first_name},",
    "signoff": "Best,",
    "offer": "Could we scope a pilot?",
    "cta": "Would a short scope be useful?",
    "short_cta": "Open to a short scope?",
    "intro_ask": "Would you feel comfortable introducing me to {intro_person}?",
    "intro_ask_short": "Could you introduce me to {intro_person}?",
    "forward_ask": "Feel free to forward the blurb below.",
    "easy_out": "No pressure if the timing isn't right.",
}
LOCALIZED_LINES = {
    "id": {
        "offer": "Boleh kita bahas uji coba?",
        "cta": "Apakah pembahasan singkat akan membantu?",
        "short_cta": "Mau membahasnya sebentar?",
        "intro_ask": "Apakah Anda bersedia memperkenalkan saya kepada {intro_person}?",
        "intro_ask_short": "Bisa perkenalkan saya kepada {intro_person}?",
        "forward_ask": "Silakan teruskan pesan di bawah ini.",
        "easy_out": "Tidak apa-apa jika waktunya kurang tepat.",
    },
    "vi": {
        "offer": "Ta có thể bàn về một đợt thử nghiệm không?",
        "cta": "Một cuộc trao đổi ngắn có hữu ích không?",
        "short_cta": "Bạn muốn trao đổi nhanh không?",
        "intro_ask": "Bạn có thể giới thiệu tôi với {intro_person} không?",
        "intro_ask_short": "Bạn có sẵn lòng giới thiệu tôi với {intro_person} không?",
        "forward_ask": "Bạn có thể chuyển tiếp lời nhắn bên dưới.",
        "easy_out": "Nếu chưa tiện thì không sao.",
    },
}
NAME_FORM = re.compile(r"(?:L\.|L+)(?:[ ’'\-](?:L\.|L+))*")
BLURB_START = "--- Forwardable blurb ---"
BLURB_END = "--- End forwardable blurb ---"
BLURB_WORD_LIMIT = 100


def split_intro(text):
    lines = [line for line in text.replace("\r\n", "\n").split("\n") if line.strip()]
    if not lines or lines[-1] != BLURB_END or lines.count(BLURB_START) != 1 or lines.count(BLURB_END) != 1:
        return None
    opening = lines.index(BLURB_START)
    return lines[:opening], lines[opening + 1:-1]


def person_name(value):
    normalized = "".join("L" if category(char).startswith("L") else char
                         for char in value if not category(char).startswith("M"))
    return NAME_FORM.fullmatch(normalized) is not None


def outreach_lines(trace, draft, *, language="en"):
    templates = {**BOILERPLATE, **LOCALIZED_LINES.get(language, {})}
    contacts = {row["id"]: row for row in trace["contacts"]}
    target = contacts.get(draft["contact"], {})
    recipient = draft["recipient"]
    direct = draft["route"] == "direct"
    warm = draft["route"] == "warm_intro"
    is_intro = draft["kind"] == "intro_note"

    def dated_path(row):
        return public_url(row.get("source")) and iso_day(row.get("event_date"))

    target_name = target.get("name", "")
    target_sourced = person_name(target_name) and profile_url(target.get("profile_url"))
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
    lines = {key: templates[key] for key in ("signoff", "offer", "cta", "short_cta")}
    if recipient_sourced and person_name(recipient):
        lines["greeting"] = BOILERPLATE["greeting"].format(first_name=recipient.split()[0])
    if is_intro and not direct and recipient_sourced and target_sourced:
        lines["intro_ask"] = templates["intro_ask"].format(intro_person=target_name)
        lines["intro_ask_short"] = templates["intro_ask_short"].format(intro_person=target_name)
        lines["forward_ask"] = templates["forward_ask"]
        lines["easy_out"] = templates["easy_out"]
    return lines
