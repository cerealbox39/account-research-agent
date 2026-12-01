"""Fixed non-claim text shared by draft rendering and send checks."""
import re
from unicodedata import category

from .evidence_sources import iso_day
from .contacts import greeting_name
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
FIRST_EMAIL_OFFER = "Devin's an AI engineer that takes legacy migration work off your team's plate."
FIRST_EMAIL_CTA = "Would you be open to a quick intro call?"
ROLE_LED_FIRST_EMAIL = "role_led_first_email"
MIGRATION_FOLLOW_UP = "migration_follow_up"
MODERNISATION_VALUE = "Devin is an AI software engineer that helps take legacy migration work off your team’s plate, from updating code to running tests."
FIRST_EMAIL_SIGNATURE = "Brie"
FOLLOW_UP_OPENER = ("Hey {first_name} - I'm not sure if you've ever looked into autonomous AI engineering workflows "
                    "but I thought you might find Devin, our AI software engineer, interesting.")
FOLLOW_UP_CALL = "If so, let me know and we can set up a quick call!"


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

# Only these exact, non-claim lines may be added by the template renderer.
TEMPLATE_LINES = {
    "T01_email1_offer_signal": {"cta": "Would a short look at that slice be useful?"},
    "T02_email2_new_angle": {"offer": "Could we try a smaller slice of that work?"},
    "T03_email3_better_offer": {"offer": "Would a short task list be more useful?"},
    "T04_email1_poke_the_bear": {"cta": "How are you handling that work today?"},
    "T05_email1_offer_test": {"offer": "Could we try a pilot on one piece of that work?"},
    "T06_last_touch_referral": {"offer": "Is there someone else who owns that work?"},
    "T07_email1_pvp": {"cta": "I can share the sources and a pilot scope without a call."},
    "T08_linkedin_pvp": {"cta": "Happy to share the source and a pilot scope."},
    "T09_email_give_first": {"offer": "I can share the public sources and a starter task list.", "cta": "No call needed."},
    "T10_warm_intro_ask": {"easy_out": "No pressure if you would rather check with them first."},
    "T11_champion_moved": {"cta": "If someone else owns this work, a pointer would help."},
    "T12_linkedin_connect_signal": {"cta": "Open to comparing notes?"},
}
LIGHT_TOUCH_FOLLOW_UP_LINES = {
    "T02_email2_new_angle": {"offer": "Could I share a few questions to help scope that work?"},
    "T09_email_give_first": {"offer": "I can send the public sources I found.", "cta": "No call needed."},
}
NEW_THREAD_TEMPLATES = {"T03_email3_better_offer", "T06_last_touch_referral"}
PILOT_TASKS = {
    "named_migration": "one part of the migration",
    "legacy_stack_hiring": "one legacy upgrade",
    "dependency_maintenance": "one dependency update",
}
PILOT_TEMPLATES = {"T01_email1_offer_signal", "T04_email1_poke_the_bear", "T05_email1_offer_test",
                   "T07_email1_pvp", "T10_warm_intro_ask"}
DATE_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2}(?:T\d\d:\d\d)?\s*[—–:-]\s*")
JOB_HEADING_DUTY = re.compile(
    r"^[A-Z][A-Za-z0-9 &/\-]{2,60}:\s+(?:Own|Drive|Lead|Manage|Build|Design|Develop|Support|Maintain|Architect|Deliver|Establish|Oversee)\b",
)
OPENER_LEGACY_SYSTEMS = (
    ("JBoss", re.compile(r"\bjboss(?:\s+eap)?\b", re.I)),
    ("WebSphere", re.compile(r"\bwebsphere\b", re.I)),
    ("WebLogic", re.compile(r"\bweblogic\b", re.I)),
    ("COBOL", re.compile(r"\bcobol\b", re.I)),
    ("mainframe", re.compile(r"\bmainframe\b", re.I)),
    ("Java 8", re.compile(r"\bjava\s*8\b", re.I)),
    ("Oracle Forms", re.compile(r"\boracle\s+forms\b", re.I)),
)
MODERN_TARGETS = (
    ("OpenShift", re.compile(r"\bopenshift\b", re.I)),
    ("Kubernetes", re.compile(r"\bkubernetes\b", re.I)),
)


JOB_MODERNISATION_CUE = re.compile(
    r"\b(?:moderni[sz](?:e|ation|ing)|migrat(?:e|ion|ing)|rewrit(?:e|ing)|decommission(?:ing)?|sunset(?:ting)?|roadmap|upgrad(?:e|ing)|replac(?:e|ing)|transform(?:ation|ing)|re-?platform(?:ing)?)\b",
    re.I,
)
PUBLIC_MODERNISATION_DUTY = re.compile(
    r"^(?:drive|lead|support|oversee)\s+(?:the\s+)?moderni[sz]ation of "
    r"((?:(?:consumer|retail|commercial|digital|core|business)\s+)?(?:banking|payments?|application|software|data) "
    r"(?:platforms?|systems?|applications?))\b",
    re.I,
)


def public_modernisation_topic(fact):
    if not fact or not public_url(fact.get("url")) or not iso_day(fact.get("event_date")):
        return None
    claim = DATE_PREFIX.sub("", fact.get("claim", "")).strip()
    match = PUBLIC_MODERNISATION_DUTY.match(claim)
    return f"modernising {match[1].lower()}" if match else None


PHOTO_POSITION_NOTE = re.compile(
    r"\s*\((?=[^()]*\b(?:seated|standing|pictured|left|right|centre|center|middle)\b)"
    r"(?:(?:seated|standing|pictured|photo|far|second|third|fourth|from|the|front|back|row|"
    r"left|right|centre|center|middle|top|bottom|above|below)[\s,–-]*)+\)",
    re.I,
)


WEBPAGE_ARTIFACT = re.compile(
    r"data:image/|\]\\?\(|(?:^|\s)#{1,6}\s"
    r"|</?[a-z][\w:-]*(?:\s+[^<>]*|/?)>"
    r"|(?:[a-z0-9]+-){5,}[a-z0-9]+[/)]"
    r"|\b(?:skip to (?:main )?content|view all (?:jobs|open roles)|featured jobs\s+(?:find|explore))\b",
    re.I,
)


def has_webpage_artifacts(text):
    return bool(WEBPAGE_ARTIFACT.search(text))


def draftable_fact(claim):
    """Use short prose as evidence for copy. Whole page extracts stay in research."""
    claim = DATE_PREFIX.sub("", claim).strip()
    return (bool(re.search(r"[^\W\d_]", claim)) and len(claim) <= 320 and len(claim.split()) <= 40
            and not claim.endswith(("...", "…")) and not re.search(r"https?://|www\.", claim, re.I)
            and not has_webpage_artifacts(claim))


def plain_fact_opener(fact, company_name=""):
    raw = DATE_PREFIX.sub("", (fact or {}).get("claim", "")).strip()
    claim = PHOTO_POSITION_NOTE.sub("", re.sub(r"^[-•*]\s*", "", raw).replace("**", "")).strip()
    if not claim or has_webpage_artifacts(claim):
        return ""
    if topic := public_modernisation_topic({**fact, "claim": claim}):
        return f"I saw a public reference to {topic} at {company_name}." if company_name else f"I saw a public reference to {topic}."
    if JOB_HEADING_DUTY.match(claim) and JOB_MODERNISATION_CUE.search(claim) and company_name:
        systems = [label for label, pat in OPENER_LEGACY_SYSTEMS if pat.search(claim)]
        if systems:
            systems_label = (
                systems[0] if len(systems) == 1
                else f"{systems[0]} and {systems[1]}" if len(systems) == 2
                else f"{', '.join(systems[:-1])} and {systems[-1]}"
            )
            url_and_claim = f"{(fact or {}).get('url', '')} {claim}"
            role_noun = "a lead" if re.search(r"\b(?:lead|head|vp|director|architect|manager)\b", url_and_claim, re.I) else "engineers"
            day = iso_day((fact or {}).get("event_date"))
            suffix = f" (job post, {day.day} {day.strftime('%b %Y')})" if day else " (job post)"
            return f"{company_name} is hiring {role_noun} to modernise its {systems_label} application platforms{suffix}."
    if claim[-1] not in ".!?":
        sentence_end = max(claim.rfind("."), claim.rfind("?"), claim.rfind("!"))
        if sentence_end >= 25:
            return claim[:sentence_end + 1].strip()
        return claim.rstrip(",;: ") + "."
    return claim


MIGRATION_NOUN = re.compile(
    r"\b(?:names?|announced?|approved?|started?|launched?|began|underway(?:\s+with)?|committed to)\s+(?:a\s+|an\s+|its\s+|the\s+)?(?:multi-year\s+)?([\w][\w-]*(?:\s+[\w][\w-]*){0,3}?)\s+migration\b",
    re.I,
)
MIGRATION_FROM_TO = re.compile(
    r"\b(?:announced?|approved?|started?|launched?|began|committed to)\s+(?:a |an |the |its )?"
    r"migration from ([^.!?;,:]+?) to ([^.!?;,:]+)",
    re.I,
)
ORIGIN_QUALIFIER = re.compile(r"^(?:(?:a|an|the|existing|current)\s+)*(?:(?:IBM(?=\s+WebSphere)|Oracle(?=\s+WebLogic))\s+)?", re.I)
DESTINATION_QUALIFIER = re.compile(r"^(?:(?:a|an|the|new|managed|existing|Red Hat)\s+)*", re.I)


def objective_phrase(fact):
    """An objective phrase drawn from migration evidence, for the first-email template.

    Returns None when the claim yields nothing, so callers fall back rather than
    inventing an objective."""
    claim = (fact or {}).get("claim", "")
    if JOB_HEADING_DUTY.match(claim) and JOB_MODERNISATION_CUE.search(claim):
        systems = [label for label, pat in OPENER_LEGACY_SYSTEMS if pat.search(claim)]
        if systems:
            systems_label = (
                systems[0] if len(systems) == 1
                else f"{systems[0]} and {systems[1]}" if len(systems) == 2
                else f"{', '.join(systems[:-1])} and {systems[-1]}"
            )
            return f"modernising your {systems_label} application platforms"
    match = MIGRATION_NOUN.search(claim)
    if match and match.group(1).strip().casefold() not in {"", "a", "the", "its"}:
        return f"the {match.group(1).strip()} migration"
    return None


def account_objective(facts, ordered_ids):
    """The first objective any of the account's ordered evidence yields, or None."""
    return _account_objective(facts, ordered_ids)[1]


def _account_objective(facts, ordered_ids):
    for fact_id in ordered_ids:
        if fact_id in facts and (phrase := objective_phrase(facts[fact_id])):
            return fact_id, phrase
    for fact_id, row in facts.items():
        if phrase := objective_phrase(row):
            return fact_id, phrase
    return None, None


def _modernisation_email_lines(trace, draft, target, grounded):
    from .evidence import evidence_facts

    company = trace["input"]["name"]
    if not company or "\n" in company or "\r" in company:
        return {}
    facts = evidence_facts(trace)
    duty_topic = None
    for key in draft["facts_used"]:
        if key.startswith("f_proof_"):
            continue
        fact = facts.get(key)
        if not fact or not (public_url(fact["url"]) and iso_day(fact["event_date"])):
            continue
        claim = fact["claim"]
        if re.search(r"\b(?:no|not|never|denied|cancelled|canceled)\b", claim, re.I):
            continue
        if duty_topic := public_modernisation_topic(fact):
            roadmap = topic = duty_topic
            plans = f"work on {duty_topic}"
            break
        _, _, duty = claim.partition(": ")
        if JOB_HEADING_DUTY.match(claim) and any(
            cue[0].casefold() not in {"roadmap", "transformation"} for cue in JOB_MODERNISATION_CUE.finditer(duty)
        ):
            systems = [label for label, pattern in OPENER_LEGACY_SYSTEMS if pattern.search(claim)]
            if not systems:
                continue
            systems = systems[:2]
            work = " and ".join("Websphere" if name == "WebSphere" else name for name in systems)
            plans = f"{work} application modernisation plans"
            roadmap = f"{' or '.join(systems)} modernisation"
            topic = "Legacy application modernisation"
            break
        if transition := MIGRATION_FROM_TO.search(claim):
            origin_text = ORIGIN_QUALIFIER.sub("", transition[1].strip(), count=1)
            destination_text = DESTINATION_QUALIFIER.sub("", transition[2].strip(), count=1)
            origin = next((label for label, pattern in OPENER_LEGACY_SYSTEMS if pattern.fullmatch(origin_text)), None)
            destination = next((label for label, pattern in MODERN_TARGETS if pattern.match(destination_text)), None)
            if origin and destination:
                topic = f"Migration from {origin} to {destination}"
                roadmap = f"the migration from {origin} to {destination}"
                plans = f"plans to migrate from {origin} to {destination}"
                break
        if (match := MIGRATION_NOUN.search(claim)) and match[1].casefold() not in {"a", "an", "the", "its"}:
            roadmap = topic = f"{match[1]} migration"
            plans = f"{topic} plans"
            break
    else:
        return {}

    if grounded is not None:
        keys = ("cold_opener",) if draft.get("cold_template") == MIGRATION_FOLLOW_UP else (
            "cold_opener", "cold_account_opener", "cold_cta"
        )
        grounded.update(dict.fromkeys(keys, key))
    if draft.get("cold_template") == MIGRATION_FOLLOW_UP:
        return {
            "cold_subject": f"A small Devin pilot at {company}",
            "cold_opener": f"For {roadmap}, Devin could start with one small change and open a pull request for your engineers to review.",
            "cold_cta": (TEMPLATE_LINES["T06_last_touch_referral"]["offer"]
                         if draft.get("template_id") == "T06_last_touch_referral"
                         else "Would it help if I sent a short pilot scope for your team?"),
            "cold_signature": FIRST_EMAIL_SIGNATURE,
        }

    account_opener = (f"I saw a public reference to {duty_topic} at {company} and thought Devin could help."
                      if duty_topic else f"I thought Devin might be relevant to {company}’s {plans}.")
    opener = account_opener
    title = " ".join((target.get("title") or "").split())
    if title and target.get("role_status") in {"confirmed", "rep-confirmed"}:
        head = re.fullmatch(r"Head(?:,\s*| of )(.+)", title)
        role = f"leading {head[1]}" if head else f"as {title}"
        opener = (f"Given your role {role} at {company}, I thought Devin could help with {duty_topic}."
                  if duty_topic else f"Given your role {role} at {company}, I thought Devin might be relevant to your {plans}.")
    return {
        "cold_opener": opener,
        "cold_account_opener": account_opener,
        "cold_subject": f"{topic[0].upper()}{topic[1:]} at {company}",
        "cold_offer": ("Devin could take on one scoped application change, update the code and tests, "
                       "and open a pull request for your engineers to review." if duty_topic else MODERNISATION_VALUE),
        "cold_cta": f"If {roadmap} is on your roadmap, would you be open to a 15-minute intro?",
        "cold_signature": FIRST_EMAIL_SIGNATURE,
    }


def _concrete_migration_pilot(trace, cited_ids):
    facts = {row["id"]: row for row in trace.get("facts", ())}
    cited_text = " ".join(facts[key].get("claim", "") for key in cited_ids if key in facts)
    legacy = [label for label, pat in OPENER_LEGACY_SYSTEMS if pat.search(cited_text)]
    if not legacy:
        return None, None
    stack_text = " ".join(
        f"{row.get('name', '')} {row.get('claim', '')}"
        for row in (trace.get("tech_stack") or ())
        if isinstance(row, dict)
    )
    target = next((label for label, pat in MODERN_TARGETS if pat.search(stack_text)), None)
    if not target:
        return None, None
    legacy_short = "/".join(legacy[:2])
    return f"moving one {legacy_short} app to {target}", f"{legacy_short} to {target} pilot"


def pick_template(slot, *, stage, icp, matched_proof=False, pvp=False, champion=False, referral=False, smaller_deal=False):
    if slot["kind"] == "intro_note":
        return "T10_warm_intro_ask"
    if slot["channel"] == "linkedin":
        return "T08_linkedin_pvp" if pvp else "T12_linkedin_connect_signal"
    if referral and slot["route"] == "direct":
        return "T06_last_touch_referral"
    if stage == 2:
        return "T03_email3_better_offer"
    if stage == 1:
        return "T09_email_give_first" if pvp else "T02_email2_new_angle"
    if champion:
        return "T11_champion_moved"
    if icp == "strong" and matched_proof:
        return "T05_email1_offer_test" if smaller_deal and pvp else "T01_email1_offer_signal"
    if pvp:
        return "T07_email1_pvp"
    if icp != "strong" and slot["kind"] == "first_email" and slot.get("fact") and smaller_deal:
        return "T04_email1_poke_the_bear"
    return "T01_email1_offer_signal"


def email_word_limit(draft):
    if draft.get("template_id") == "T06_last_touch_referral":
        return 80
    return 99 if draft.get("template_id") else None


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


def named_engineering_platform(claim):
    if not re.search(r"\b(?:internal (?:AI|coding|developer|software)|production code|coding agents?)\b", claim, re.I):
        return None
    match = re.search(r"\b([A-Z][a-z]+(?:[A-Z][A-Za-z]*)+)\s+(?:is|had|has|lets|helps|enables|ships|supports)\b", claim)
    return match[1] if match else None


def outreach_lines(trace, draft, *, language="en", grounded=None):
    from .crm import outreach_case_examples, social_proof_line
    angle = draft.get("outreach_angle") or "pilot"
    peer_examples = (trace.get("mode") == "live" and language == "en" and draft.get("channel") == "email"
                     and draft.get("route") == "direct" and draft.get("kind") == "first_email")
    templates = {**BOILERPLATE, **LOCALIZED_LINES.get(language, {})}
    if angle in ANGLE_BOILERPLATE:
        templates.update(ANGLE_BOILERPLATE[angle])
        templates.update(ANGLE_LOCALIZED_LINES.get(language, {}).get(angle, {}))
    template_id = draft.get("template_id")
    if language == "en":
        if angle == "pilot" or template_id in NEW_THREAD_TEMPLATES | {
            "T10_warm_intro_ask", "T11_champion_moved", "T12_linkedin_connect_signal"
        }:
            templates.update(TEMPLATE_LINES.get(template_id, {}))
        else:
            templates.update(LIGHT_TOUCH_FOLLOW_UP_LINES.get(template_id, {}))
    if language == "en" and angle == "pilot" and template_id in PILOT_TEMPLATES:
        cited = set(draft.get("facts_used", ()))
        focus_card = next((card for card in trace.get("evidence", ())
                           if card["id"] == draft.get("focus_signal") and card["signal"] in PILOT_TASKS
                           and cited.intersection(card["facts"])), None)
        if focus_card:
            concrete_task, concrete_subject = (
                _concrete_migration_pilot(trace, cited)
                if focus_card["signal"] == "named_migration" else (None, None)
            )
            if concrete_task:
                templates["offer"] = f"Could we scope a pilot on {concrete_task}?"
                templates["subject"] = concrete_subject
            else:
                templates["offer"] = f"Could we scope a pilot for {PILOT_TASKS[focus_card['signal']]}?"
    if language == "en" and draft.get("kind") == "first_email" and not peer_examples:
        cards = [card for card in trace.get("evidence", ()) if card["id"] == draft.get("focus_signal")]
        if social := social_proof_line(trace, cards):
            templates["social_proof"] = social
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
    if "social_proof" in templates:
        lines["social_proof"] = templates["social_proof"]
    if "subject" in templates:
        lines["subject"] = templates["subject"]
    if "congrats" in templates and draft.get("facts_used"):
        cited = set(draft["facts_used"])
        if angle == "funding" and cited & _signal_fact_ids(trace, "funding"):
            lines["congrats"] = templates["congrats"]
        elif angle == "new_role":
            role_cited = cited & _signal_fact_ids(trace, "new_tech_eng_leader")
            if target_sourced and _fact_mentions_person(trace, role_cited, target_name):
                lines["congrats"] = templates["congrats"]
    if recipient_sourced and person_name(recipient):
        lines["greeting"] = BOILERPLATE["greeting"].format(first_name=greeting_name(recipient, draft.get("given_name")))
    if peer_examples:
        cited = set(draft.get("facts_used", ()))
        fact = next((row for row in trace["facts"] if row["id"] in cited and not row["id"].startswith("f_proof_")
                     and not has_webpage_artifacts(row["claim"])), None)
        claim = fact["claim"] if fact else ""
        if examples := outreach_case_examples(trace, claim):
            lead, *rest = examples
            proof = f"{lead['name']} uses Devin to {lead['outreach_work']}"
            if rest:
                second = rest[0]
                proof += f", and {second['name']} uses it to {second['outreach_work']}"
            lines["social_proof"] = proof + "."
        if fact and draft.get("personalized_email"):
            technical = target.get("centre") in {"engineering_platform", "modernisation_programme", "executive_sponsor"}
            tool = named_engineering_platform(claim) if technical and fact["id"].startswith("f_outreach_report_") else None
            funding = re.search(r"\bseries ([A-Z])\b", claim, re.I) if re.search(
                r"\b(?:announced|raised|closed|secured|completed)\b", claim, re.I,
            ) and re.search(r"\b(?:funding|round|raised|financing)\b", claim, re.I) else None
            if tool:
                lines.update(personalized_opener=f"Which team runs {tool} day to day?",
                             subject=f"Who runs {tool} day to day?",
                             personalized_offer=f"We'd love to see where Devin could help alongside {tool}.")
            elif funding:
                round_name = f"Series {funding[1].upper()}"
                lines.update(personalized_opener=f"Congrats on the {round_name}.",
                             subject=f"Congrats on the {round_name}",
                             personalized_offer="Would it be useful to compare notes on recurring engineering work Devin could take on?")
            if grounded is not None and "personalized_opener" in lines:
                grounded["personalized_opener"] = fact["id"]
    if is_intro and not direct and recipient_sourced and target_sourced:
        lines["intro_ask"] = templates["intro_ask"].format(intro_person=target_name)
        lines["intro_ask_short"] = templates["intro_ask_short"].format(intro_person=target_name)
        lines["forward_ask"] = templates["forward_ask"]
        lines["easy_out"] = templates["easy_out"]
    cold = draft.get("cold_template")
    if ((cold, draft.get("kind")) in {(ROLE_LED_FIRST_EMAIL, "first_email"), (MIGRATION_FOLLOW_UP, "follow_up")}
            and language == "en" and direct and recipient_sourced and draft.get("channel") == "email" and angle == "pilot"):
        lines.update(_modernisation_email_lines(trace, draft, target, grounded))
    elif cold in {"first_email", "follow_up"} and language == "en" and recipient.split():
        first = greeting_name(recipient, draft.get("given_name"))
        fact_rows = {row["id"]: row for row in trace.get("facts", ())}
        fact_id, objective = _account_objective(fact_rows, draft.get("facts_used", ()))
        title = (target.get("title") or "").strip()
        if cold == "first_email" and title and objective:
            lines["cold_opener"] = (f"Hi {first} - I saw that you are the {title} and are likely focused on "
                                    f"{objective} so I wanted to send you a quick note about Devin.")
            if grounded is not None:
                grounded["cold_opener"] = fact_id
            lines["cold_offer"] = FIRST_EMAIL_OFFER
            lines["cold_cta"] = FIRST_EMAIL_CTA
        elif cold == "follow_up":
            from .crm import customer_case_line
            company = trace["input"]["name"] or trace["input"]["domain"]
            lines["cold2_opener"] = FOLLOW_UP_OPENER.format(first_name=first)
            if case := customer_case_line(trace, trace.get("evidence", ())):
                lines["cold2_case"] = case
            lines["cold2_interest"] = (
                f"Just wanted to send you a message and see if {company} might be interested in checking this out.")
            lines["cold2_call"] = FOLLOW_UP_CALL
    return lines
