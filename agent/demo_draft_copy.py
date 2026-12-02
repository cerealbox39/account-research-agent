"""Offline copy for the DBS recording, using only the selected evidence."""
import re

from .contacts import greeting_name

# The same recipient-specific angle is used for the short question and its expansion.
ANGLES = {
    "Derrick Goh": ("operational handoffs", "serah terima antartim", "bàn giao giữa các nhóm"),
    "Nimish Panchmatia": ("adoption across teams", "adopsi teknologi lintas tim", "việc áp dụng công nghệ giữa các nhóm"),
    "Soh Kian Tiong": ("change approval", "persetujuan perubahan", "việc phê duyệt thay đổi"),
    "Eugene Huang": ("platform modernisation", "modernisasi platform", "việc hiện đại hóa nền tảng"),
}
STRIPE = "DBS_and_Stripe_partner_to_accelerate_the_digital_and_AI_powered_economy_in_Asia"
CREDIT = "DBS_scales_agentic_AI_to_transform_way_of_working_for_corporate_bankers_freeing_up_time_for_more_strategic_client_engagements"
SIGNALS = {
    STRIPE: ("DBS dan Stripe sedang menjajaki penggunaan AI berbasis agen untuk nasabah DBS",
             "DBS và Stripe đang tìm hiểu cách dùng tác nhân AI để phục vụ khách hàng DBS"),
    CREDIT: ("DBS telah memperkenalkan alat AI untuk menyusun memo kredit",
             "DBS đã triển khai công cụ AI để soạn bản ghi nhớ tín dụng"),
}


def preferred_demo_copy(row, facts, settings, subject, text):
    lang = settings["language"]
    standard = settings["length"] == "standard"
    kind = row["kind"]
    guide = row["guide"]
    angles = ANGLES.get(row["recipient"], ("engineering priorities", "prioritas rekayasa", "các ưu tiên kỹ thuật"))
    if lang == "en":
        if standard and kind == "first_email":
            detail = f"Devin could take on recurring engineering work so your teams have more time for {angles[0]}."
            # Keep the closing question last, including when it shares a paragraph with proof.
            text = re.sub(r"(?<=[.?!])\s+([^.!?\n]+\?)(?=\s*Best,)", lambda m: " " + detail + "\n\n" + m[1], text)
        elif standard and row["day"] == 3 and len([line for line in text.splitlines() if line]) == 4:
            lines = text.splitlines()
            ask = next((i for i, line in enumerate(lines) if line.endswith("?")), None)
            if ask is not None:
                lines.insert(ask, f"Devin could help your engineers test those changes before they affect {angles[0]}.")
                text = "\n".join(lines)
        elif standard and kind == "linkedin_note":
            bridge = f" I wondered about {angles[0]}."
            start = text.rfind(". ")
            if start >= 0 and len(text) + len(bridge) <= 300:
                text = text[:start + 1] + bridge + text[start + 1:]
        return subject, text
    vi = lang == "vi"
    angle = angles[2 if vi else 1]
    name = greeting_name(row["recipient"], row.get("given_name"))
    greeting = f"Chào {name}," if vi else f"Halo {name},"
    close = "Trân trọng," if vi else "Salam,"
    signals = []
    for key in ("trigger", "second_signal"):
        fact_id = guide.get(key)
        if fact_id and fact_id in row["facts_used"]:
            source = facts[fact_id]["url"].rstrip("/").rsplit("/", 1)[-1]
            if source not in SIGNALS:
                raise ValueError("This saved demo signal has no translation in the selected language. Choose another signal or use Live mode.")
            signals.append(SIGNALS[source][vi])
    opening = (("Tôi thấy " if vi else "Saya melihat ") + (". Tôi cũng thấy " if vi else ". Saya juga melihat ").join(signals) + ".") if signals else ""
    proof = row.get("proof")
    result = ""
    if proof:
        customer = proof["name"]
        anchor = f"{customer} ({proof['url']})" if row["day"] == 3 else customer
        metric = proof["published_metric"]
        if customer == "EBANX" and "92%" in metric:
            result = f"Tại {anchor}, Devin đã viết 92% số PR được hợp nhất." if vi else f"Di {anchor}, Devin menulis 92% PR yang digabungkan."
        elif customer == "AngelList" and "5.2" in metric:
            result = f"{anchor} chuyển từ Redshift sang Snowflake nhanh gấp 5.2 lần nhờ Devin." if vi else f"Dengan Devin, {anchor} bermigrasi dari Redshift ke Snowflake 5.2 kali lebih cepat."
        else:
            raise ValueError("This demo case study has no translation in the selected language. Choose Live mode to translate it.")
    ask = f"Devin có thể hỗ trợ nhóm ở khâu nào trong {angle}?" if vi else f"Di bagian mana Devin bisa membantu tim Anda dalam {angle}?"
    detail = (f"Devin có thể hỗ trợ viết kiểm thử hồi quy để nhóm có thêm thời gian cho {angle}."
              if vi else f"Devin bisa membantu menulis pengujian regresi agar tim Anda punya lebih banyak waktu untuk {angle}.")
    if kind == "linkedin_note":
        note = " ".join(filter(None, [greeting, opening, result, ask]))
        if standard:
            longer = note.replace(ask, ("Theo kinh nghiệm của anh, " + ask[0].lower() + ask[1:])
                                  if vi else "Menurut pengalaman Anda, " + ask[0].lower() + ask[1:])
            if len(longer) <= 300:
                note = longer
        return "", note
    if row["day"] == 7:
        body = f"Liệu {angle} có phải là ưu tiên hiện tại của nhóm?" if vi else f"Apakah {angle} menjadi prioritas tim Anda saat ini?"
    elif row["day"] == 3:
        meeting = f"Tuần này anh có 15 phút để trao đổi về {angle} không?" if vi else f"Apakah Anda punya 15 menit minggu ini untuk membahas {angle}?"
        body = "\n".join(filter(None, [result, detail if standard or not result else "", meeting]))
    else:
        body = "\n\n".join(filter(None, [opening, detail if standard else "", result, ask]))
    return angle[:1].upper() + angle[1:], "\n\n".join([greeting, body, close])
