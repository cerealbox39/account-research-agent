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
ANGLE_BOILERPLATE = {
    "new_role": {
        "congrats": "Congratulations on the new role.",
        "offer": "Happy to share how we could help as you settle in.",
        "cta": "Open to a brief conversation?",
        "short_cta": "Open to a quick chat?",
    },
    "funding": {
        "congrats": "Congratulations on the recent funding.",
        "offer": "Happy to explore how we could support your next phase.",
        "cta": "Open to a brief conversation?",
        "short_cta": "Open to a quick chat?",
    },
    "company_news": {
        "offer": "Would be glad to hear what priorities are top of mind and see how we can help.",
        "cta": "Open to a brief conversation?",
        "short_cta": "Open to a quick chat?",
    },
    "generic_opener": {
        "offer": "Reaching out to open a conversation and see how we might help with your team's priorities.",
        "cta": "Open to a brief conversation?",
        "short_cta": "Open to a quick chat?",
    },
}
ANGLE_LOCALIZED_LINES = {
    "id": {
        "new_role": {
            "congrats": "Selamat atas peran baru Anda.",
            "offer": "Senang berbagi bagaimana kami dapat membantu saat Anda mulai menyesuaikan diri.",
            "cta": "Terbuka untuk percakapan singkat?",
            "short_cta": "Mau mengobrol sebentar?",
        },
        "funding": {
            "congrats": "Selamat atas pendanaan terbaru.",
            "offer": "Senang menjajaki bagaimana kami dapat mendukung tahap berikutnya.",
            "cta": "Terbuka untuk percakapan singkat?",
            "short_cta": "Mau mengobrol sebentar?",
        },
        "company_news": {
            "offer": "Senang mendengar prioritas utama Anda dan melihat bagaimana kami dapat membantu.",
            "cta": "Terbuka untuk percakapan singkat?",
            "short_cta": "Mau mengobrol sebentar?",
        },
        "generic_opener": {
            "offer": "Ingin membuka percakapan dan melihat bagaimana kami dapat membantu prioritas tim Anda.",
            "cta": "Terbuka untuk percakapan singkat?",
            "short_cta": "Mau mengobrol sebentar?",
        },
    },
    "vi": {
        "new_role": {
            "congrats": "Chúc mừng bạn với vai trò mới.",
            "offer": "Rất vui được chia sẻ cách chúng tôi có thể hỗ trợ khi bạn bắt đầu.",
            "cta": "Bạn có tiện trao đổi ngắn không?",
            "short_cta": "Trao đổi nhanh nhé?",
        },
        "funding": {
            "congrats": "Chúc mừng vòng gọi vốn mới.",
            "offer": "Rất vui được tìm hiểu cách chúng tôi có thể hỗ trợ giai đoạn tiếp theo.",
            "cta": "Bạn có tiện trao đổi ngắn không?",
            "short_cta": "Trao đổi nhanh nhé?",
        },
        "company_news": {
            "offer": "Rất mong được nghe các ưu tiên hiện tại và xem chúng tôi có thể hỗ trợ thế nào.",
            "cta": "Bạn có tiện trao đổi ngắn không?",
            "short_cta": "Trao đổi nhanh nhé?",
        },
        "generic_opener": {
            "offer": "Muốn mở một cuộc trao đổi để xem chúng tôi có thể hỗ trợ gì cho ưu tiên của đội ngũ bạn.",
            "cta": "Bạn có tiện trao đổi ngắn không?",
            "short_cta": "Trao đổi nhanh nhé?",
        },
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


def _signal_fact_ids(trace, signal):
    ids = set()
    for card in trace.get("evidence", ()):
        if card.get("signal") == signal:
            ids.update(card.get("facts", ()))
    return ids


def _fact_mentions_person(trace, fact_ids, name):
    if not name or not fact_ids:
        return False
    pattern = re.compile(rf"(?<!\w){re.escape(name.strip())}(?!\w)", re.I)
    wanted = set(fact_ids)
    return any(fact["id"] in wanted and pattern.search(fact.get("claim", "")) for fact in trace.get("facts", ()))


def outreach_lines(trace, draft, *, language="en"):
    angle = draft.get("outreach_angle") or "pilot"
    templates = {**BOILERPLATE, **LOCALIZED_LINES.get(language, {})}
    if angle in ANGLE_BOILERPLATE:
        templates.update(ANGLE_BOILERPLATE[angle])
        templates.update(ANGLE_LOCALIZED_LINES.get(language, {}).get(angle, {}))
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
    if "congrats" in templates and draft.get("facts_used"):
        cited = set(draft["facts_used"])
        if angle == "funding" and cited & _signal_fact_ids(trace, "funding"):
            lines["congrats"] = templates["congrats"]
        elif angle == "new_role":
            role_cited = cited & _signal_fact_ids(trace, "new_tech_eng_leader")
            if target_sourced and _fact_mentions_person(trace, role_cited, target_name):
                lines["congrats"] = templates["congrats"]
    if recipient_sourced and person_name(recipient):
        lines["greeting"] = BOILERPLATE["greeting"].format(first_name=recipient.split()[0])
    if is_intro and not direct and recipient_sourced and target_sourced:
        lines["intro_ask"] = templates["intro_ask"].format(intro_person=target_name)
        lines["intro_ask_short"] = templates["intro_ask_short"].format(intro_person=target_name)
        lines["forward_ask"] = templates["forward_ask"]
        lines["easy_out"] = templates["easy_out"]
    return lines
