"""Render the canonical outreach Markdown with sourced facts and verified customer proof."""
import calendar
import re

from .cold_email import ANGLE_COPY, role_angle, TOPICS, matched_proof, proof_record, register_proof, verified_proof
from .outreach_feedback import disputed, disputed_research, text_key
from .contacts import greeting_name, incorrect_greeting
from .config import ROOT
from .evidence_sources import iso_day, recorded_research_date, signal_recency
from .sources import public_url, stable_key
from .report_facts import why_now
from .outreach_copy import draftable_fact

DBS_EMAIL_REVISION = 2
DRAFT_REVISION = 14
DAY3 = "Day 3 · Email 2"
DAY7 = "Day 7 · Email 3"
FOLLOWUP_BLOCKS = {DAY3, "Day 4 · Email 2", "Day 7 · Email 3"}
LEGACY_FOLLOWUPS = {"T02_email2_new_angle", "T03_email3_better_offer"}
GUIDE = ROOT / "config/devin-outreach.md"
TOUCHES = ((0, "email", "first_email", "Day 0 · Email 1"),
           (0, "linkedin", "linkedin_note", "Day 0 · LinkedIn connection note"),
           (3, "email", "follow_up", DAY3),
           (7, "email", "follow_up", "Day 7 · Email 3"))
NEWS = "5. Recent Why Now news"


def bare_news_opener(row, text):
    guide = row.get("guide") or {}
    if row.get("kind") not in {"first_email", "linkedin_note"} or not guide.get("trigger") or guide.get("starter"):
        return False
    name = greeting_name(row["recipient"], row.get("given_name"))
    body = re.sub(rf"^Hi {re.escape(name)},\s*", "", text.strip(), flags=re.I)
    language = guide.get("language", "en")
    if language in {"id", "vi"}:
        body = re.sub(rf"^(?:Halo|Chào) {re.escape(name)},\s*", "", text.strip(), flags=re.I)
        first = re.split(r"(?<=[.!?])(?:\s|$)|\n", body, maxsplit=1)[0]
        observation = (r"^(?:Saya (?:baru(?: saja)? |sempat |telah )?(?:melihat|membaca|memperhatikan|menyimak|mengikuti|mencermati|mengetahui|mendengar)|"
                       r"Saya tertarik (?:melihat|membaca|dengan)|Dari yang saya (?:baca|lihat))\b|\bmenarik perhatian saya\b"
                       if language == "id" else r"^Tôi (?:thấy|nhận thấy|đọc)\b")
        return not re.search(observation, first, re.I) and not first.endswith("?")
    first = re.split(r"(?<=[.!?])(?:\s|$)|\n", body, maxsplit=1)[0]
    return not re.search(
        r"^(?:I(?:’ve|'ve)? (?:see|seen|saw|noticed|read|heard|was reading|came across)\b|"
        r"(?:Seeing|Reading|Hearing) about\b)|\b(?:caught my (?:eye|attention)|made me (?:think|wonder))\b",
        first, re.I,
    ) and not first.endswith("?")


def preference_stamp(prefs):
    defaults = {"email_signals": 1, "include_case_studies": True, "tone": "conversational",
                "length": "short", "language": "en", "subject_mode": "ai", "instructions": {}}
    overrides = {k: prefs[k] for k, v in defaults.items() if prefs.get(k, v) != v}
    if "language" in overrides or "length" in overrides:
        overrides["copy_revision"] = 2
    return stable_key(overrides) if overrides else None


def stale_openers(trace, steps, *, retry_note=None):
    """Only untouched, unsent opening touches from a previous guide are safe to replace on open."""
    dbs_demo = trace.get("demo_fixture") == "dbs" and trace.get("source_run_id") == "r_040128_e232"
    if (trace.get("mode") != "live" and not dbs_demo) or (trace.get("input") or {}).get("view") == "abm":
        return {}
    if not trace.get("drafts"):
        return {}
    from .drafts import settings_for
    stamp = preference_stamp(settings_for())
    holds = disputed_research(trace)
    facts = {r["id"]: r.get("claim") for r in trace.get("facts", [])}
    statuses = {s.get("id"): s.get("status") for s in steps}
    replied = {o.get("contact") for o in trace.get("outcomes", []) if o.get("status") == "replied"}
    result = {}
    for row in trace.get("drafts", []):
        guide, original = row.get("guide"), row.get("original")
        wrong_name = incorrect_greeting(row.get("text") or "", row.get("recipient"), row.get("given_name"))
        is_opener = row.get("kind") in {"first_email", "linkedin_note"}
        outdated = is_opener and (guide.get("revision", 0) < DRAFT_REVISION if guide else bool(row.get("first_touch")))
        if is_opener and guide and guide.get("event") == "4. New market expansion" and not expansion_market(facts.get(guide.get("trigger")) or ""):
            outdated = True
        if not guide and row.get("template_id") in LEGACY_FOLLOWUPS and row.get("kind") == "follow_up" and row.get("channel") == "email":
            outdated = True
        if guide and guide.get("block") in FOLLOWUP_BLOCKS:
            outdated = guide.get("revision", 0) < 12
        if dbs_demo:
            outdated = bool(guide and row.get("channel") == "email" and row.get("template_id") == "guide_sequence"
                            and (not guide.get("dbs_email_revision") or
                                 (row.get("recipient") == "Derrick Goh" and row.get("kind") == "first_email"
                                  and guide["dbs_email_revision"] < DBS_EMAIL_REVISION)))
            if guide and row.get("kind") == "linkedin_note":
                outdated = not guide.get("dbs_linkedin_revision")
        if guide and (row.get("preference_stamp") != stamp or disputed(holds, None, row.get("text"))
                      or any(disputed(holds, k, facts.get(k)) for k in row.get("facts_used", []))):
            outdated = True
        if (row.get("route") == "direct"
                and ((guide and wrong_name or outdated or bare_news_opener(row, row.get("text") or "")) if retry_note is None else
                               row["id"] == retry_note and row["kind"] == "linkedin_note")
                and statuses.get(row["id"]) in {"draft", "scheduled"} and row["contact"] not in replied
                and (retry_note or (original and not row.get("edit_diff") and not row.get("formatting")
                     and all(row.get(k) == original.get(k) for k in ("subject", "text", "facts_used"))))):
            result.setdefault(row["contact"], []).append(row["id"])
    return result


def templates(path=None):
    chapters = {}
    for chapter in re.split(r"^## ", (path or GUIDE).read_text(encoding="utf-8"), flags=re.M)[1:]:
        title, _, content = chapter.partition("\n")
        blocks = re.split(r"^### (.+)$", content, flags=re.M)
        chapters[title] = {key: body.strip() for key, body in zip(blocks[1::2], blocks[2::2])}
    return chapters


def expansion_market(claim):
    match = re.search(
        r"(?i:\b(?:expand(?:ed|s|ing)|expansion)\s+(?:its [^.!?]{1,35}? )?(?:into|in|to) |\benter(?:ed|s) )(?:the )?"
        r"([A-Z][a-z]+(?: [A-Z][a-z]+){0,2}|[A-Z]{2,4})(?![\w-])", claim)
    if not match:
        return None
    place = match[1]
    if (place in {"Singapore", "Malaysia", "Indonesia", "Vietnam", "Thailand", "Philippines", "India",
                  "Japan", "China", "Hong Kong", "Australia", "New Zealand", "US", "UK", "Europe",
                  "United States", "United Kingdom", "Canada", "Germany", "France", "APAC", "Asia"}
            or re.match(r" market\b", claim[match.end():], re.I)):
        return place
    return None


def event_for(claim, name):
    person = rf"(?<!\w){re.escape(name)}(?!\w)"
    if name and re.search(rf"{person}\s+(?:(?:has|recently)\s+)*(?:joined|became|(?:was |has been )(?:appointed|named|promoted))\b|"
                          rf"\b(?:appointed|named|promoted)\s+{person}", claim, re.I):
        return "1. New role"
    if re.search(r"\b(raised|secured|closed|announced)\b.{0,90}\b(funding|financing|series [a-z]|investment round)\b", claim, re.I):
        return "2. Funding round"
    if expansion_market(claim):
        return "4. New market expansion"
    if (re.search(r"\b(launched|launches|unveiled|released)\b", claim, re.I)
            and not re.search(r"\b(earnings|results|report|investigation|lawsuit|campaign)\b", claim, re.I)):
        return "3. New product launch"
    return NEWS


def why_now_rows(trace):
    summary = (trace.get("report_summary") or {}).get("why_now") or []
    return [*summary, *(trace.get("evidence_fallback") or []), *why_now(trace)]


def recipient_evidence(trace, contact):
    name = re.compile(rf"(?<!\w){re.escape(contact['name'])}(?!\w)", re.I)
    sections = (trace.get("ai_overview") or {}).get("sections") or {}
    rows = []
    for section in ("leadership", "org", "deploy", "use-cases"):
        for row in sections.get(section, []):
            claim = row.get("claim") or ""
            if name.search(claim) and draftable_fact(claim) and (url := public_url(row.get("url"))):
                rows.append({"claim": claim, "url": url})
    if contact.get("linkedin_role_checked") and contact.get("linkedin_url") and contact.get("profile_excerpt"):
        rows.insert(0, {"claim": contact["profile_excerpt"], "url": contact["linkedin_url"]})
    return rows[:4]


def event_starter(event, claim, company, contact):
    if event == NEWS:
        return ""
    template = templates()[event]["Day 0 · Email 1"]
    starter = next(line.partition("!")[0] for line in template.splitlines() if line.startswith("Congrats"))
    funding = re.search(r"\bseries\s+([a-z]\d?)\b", claim, re.I)
    product = re.search(r"(?i:\b(?:launched|launches|released|unveiled)\s+)([A-Z][\w-]*(?: [A-Z][\w-]*){0,2})", claim)
    market = expansion_market(claim)
    if event == "1. New role" and not contact.get("title"):
        return "Congrats on your new role!"
    if event == "3. New product launch" and not product:
        return "Congrats on the product launch!"
    if event == "4. New market expansion" and not market:
        return ""
    values = {"Company": company, "Role": contact.get("title"), "round": "Series " + funding[1].upper() if funding else "the funding round",
              "Product": product[1] if product else "", "Market": market or ""}
    return re.sub(r"\[([^]]+)\]", lambda m: values[m[1]], starter) + "!"


def select_context(trace, contact, ordered, facts, *, prefs=None, holds=((), ())):
    prefs = prefs or {}
    reference = recorded_research_date(trace)
    why = {(public_url(r.get("url")), iso_day(r.get("event_date"))) for r in why_now_rows(trace)}
    candidates = [(key, claim) for key, claim in ordered if key in facts and public_url(facts[key]["url"])
                  and reference and signal_recency(iso_day(facts[key]["event_date"]), reference) == "current"
                  and draftable_fact(facts[key]["claim"]) and not key.startswith("f_outreach_case_")]
    personal = [r for r in recipient_evidence(trace, contact) if not disputed(holds, None, r["claim"])]
    remit_sources = {item["url"] for item in personal}
    triggers = []
    for key, claim in candidates:
        fact = facts[key]
        day = iso_day(fact["event_date"])
        event = event_for(claim, contact["name"])
        in_why_now = (public_url(fact["url"]), day) in why
        if event != NEWS or in_why_now or key.startswith("f_pressure_"):
            names_recipient = bool(re.search(rf"(?<!\w){re.escape(contact['name'])}(?!\w)", claim, re.I))
            relevant = names_recipient or public_url(fact["url"]) in remit_sources
            triggers.append((relevant, day, event != NEWS, in_why_now, key, claim, event))
    key, claim, event = "", "", NEWS
    if triggers:
        # On the same event day, prefer a specific template, then a Why Now finding.
        _, _, _, _, key, claim, event = max(triggers, key=lambda trigger: trigger[:4])
    pilot = (trace.get("report_summary") or {}).get("devin_use_case") or {}
    context = claim + " " + (pilot.get("claim", "") if public_url(pilot.get("url")) and not disputed(holds, None, pilot.get("claim")) else "")
    pains = (trace.get("report_summary") or {}).get("pain_points") or []
    context += " " + " ".join(p.get("inference") or p.get("claim") or "" for p in pains if public_url(p.get("url")) and not disputed(holds, None, p.get("inference"), p.get("claim")) and p.get("devin_relevance") != "no")
    if not any(pattern and re.search(pattern, context, re.I) for _, _, pattern in TOPICS.values()):
        context += " " + " ".join(c for k, c in candidates if k != key)
    remit = contact.get("title", "") + " " + " ".join(r["claim"] for r in personal)
    topic = next((k for k, (_, _, pattern) in TOPICS.items() if pattern and re.search(pattern, context, re.I)), "backlog")
    topic = next((k for k, (_, _, pattern) in TOPICS.items() if pattern and re.search(pattern, remit, re.I)), topic)
    if topic == "backlog" and re.search(r"\b(?:rollout|rolled out)\b", context, re.I) and re.search(
            r"\b(?:tool|software|platform|workflow)\b", context, re.I):
        topic = "regression testing"
    followup_topic = next((key for key, (_, _, pattern) in TOPICS.items()
                           if key != topic and pattern and re.search(pattern, remit + " " + context, re.I)),
                          "incident triage" if topic == "migration" else "migration")
    case = matched_proof(trace, topic, context, industry_fallback=True) if prefs.get("include_case_studies", True) else None
    sponsor = role_angle(contact) == "budget_owner"
    if sponsor and case and case.get("sponsor_result"):
        case = {**case, "first_touch_result": case["sponsor_result"]}
    proof = proof_record(case) if case else None
    if proof:
        register_proof(trace, proof)
    options = {}
    if prefs.get("email_signals") == 2 and key:
        used = set(text_key(claim).split())
        for _, _, _, _, other, detail, _ in sorted(triggers, key=lambda item: item[:4], reverse=True):
            words = set(text_key(detail).split())
            if other != key and len(used & words) < .7 * min(len(used), len(words)):
                options["second_signal"] = other
                break
    if prefs.get("length") == "standard":
        options["length"] = "standard"
    if not prefs.get("include_case_studies", True):
        options["omit_cases"] = True
    question = ANGLE_COPY[role_angle(contact)][3]
    if options:
        title = contact.get("title", "")
        for pattern, ask, priority in (
            (r"chief operating|\bcoo\b", "Where could Devin free up capacity for operational changes?", "handoffs between operations and engineering"),
            (r"chief information|\bcio\b", "Which technology priority could move faster with more engineering capacity?", "capacity for platform modernisation"),
            (r"risk|\bcro\b", "What review evidence would your team need for a change built with Devin?", "review controls for engineering changes"),
            (r"transformation", "Which transformation initiative could benefit most from extra engineering capacity?", "adoption of changes across teams"),
        ):
            if re.search(pattern, title, re.I):
                question = ask
                options["role_priority"] = priority
                break
    return {**options, "starter": event_starter(event, claim, trace["input"]["name"], contact), "followup_topic": followup_topic, "sponsor": sponsor, "event": event, "trigger": key, "topic": topic, "work": TOPICS[topic][1],
            "role_question": question, "recipient_evidence": personal}, proof


def proof_sentence(name, result, guide):
    if result.startswith("10% immediate increase in engineering capacity") and name == "FE fundinfo":
        return f"{name} reported an immediate 10% increase in engineering capacity from automated test generation, security fixes, and modernization work with Devin."
    if guide.get("revision", 0) >= 3:
        migration = re.fullmatch(r"(\d+(?:\.\d+)?x) faster (\S+) -> (\S+) migration of (\d+) services", result)
        if migration:
            speed, old, new, count = migration.groups()
            return f"{name} migrated {count} services from {old} to {new} {speed} faster with Devin."
    if guide.get("prose_proof"):
        share = re.fullmatch(r"(\d+(?:\.\d+)?%) Share of (.+) authored by Devin", result)
        if share:
            return f"{name} reports that Devin authored {share[1]} of its {share[2]}."
    return f'{name} reports “{result}” with Devin.'


# Keep the dated source intact for evidence ranking. Format only the outbound copy.
_MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
_DAY = r"(?:0?[1-9]|[12]\d|3[01])(?:st|nd|rd|th)?"
_EVENT_DATE = re.compile(
    rf"\b(?:(?P<month>{_MONTH})\.?\s+{_DAY}(?:,?\s+\d{{4}})?|"
    rf"{_DAY}\s+(?P<day_month>{_MONTH})\.?(?:\s+\d{{4}})?|"
    r"\d{4}-(?P<iso_month>0[1-9]|1[0-2])-\d{2}|\d{1,2}/\d{1,2}/\d{4})\b", re.I)


def outreach_news(claim):
    def shorten(match):
        month = match["month"] or match["day_month"]
        if month:
            year = re.search(r"\b\d{4}$", match[0])
            return month.capitalize() + (" " + year[0] if year else "")
        if match["iso_month"]:
            return f'{calendar.month_name[int(match["iso_month"])]} {match[0][:4]}'
        return match[0][-4:]

    prefix = re.match(r"^(?:On\s+)?", claim, re.I)
    first = _EVENT_DATE.match(claim, prefix.end())
    if first and (prefix.end() or re.match(r"\s*[,–—:-]", claim[first.end():])):
        rest = claim[first.end():].lstrip(" ,:–—-")
        if rest:
            claim = rest[:1].upper() + rest[1:]
    # An embedded date can qualify a deadline. Preserve its month (or year for
    # ambiguous numeric dates) and use the appropriate preposition.
    claim = re.sub(rf"\bon\s+(?={_EVENT_DATE.pattern})", "in ", claim, flags=re.I)
    return _EVENT_DATE.sub(shorten, claim)


def numeric_claim_text(row, text):
    guide = row.get("guide") or {}
    if guide.get("block") == DAY3 and guide.get("revision", 0) >= 12:
        return re.sub(r"\b(?:15 min(?:ute)?s? this week|15 menit minggu ini|Tuần này.{0,30}15 phút)\b", "time this week", text, flags=re.I)
    return text


def cadence_issue(row, text):
    spec = row.get("guide") or {}
    if re.search(r"Congrats on expanding into ", text, re.I) and (
            spec.get("event") != "4. New market expansion" or not spec.get("starter") or spec["starter"] not in text):
        return "Only congratulate a sourced, named market expansion."
    if re.search(r"Congrats on expanding into [^!?.]*-(?:assisted|powered|based|enabled)[!?.]", text, re.I):
        return "Describe the complete product development in a conversational sentence."
    if bare_news_opener(row, text):
        example = {"id": "Saya melihat bahwa …", "vi": "Tôi thấy …"}.get(spec.get("language"), "I see that …")
        return f"After the greeting, introduce the news as a personal observation, such as ‘{example}’."
    if spec.get("revision", 0) >= 14 and row.get("kind") in {"first_email", "linkedin_note"} and _EVENT_DATE.search(text):
        return "Describe the event without its exact calendar date."
    if spec.get("revision", 0) >= 13 and row.get("kind") in {"first_email", "linkedin_note"}:
        name = greeting_name(row["recipient"], row.get("given_name"))
        opening = re.sub(rf"^Hi {re.escape(name)},\s*", "", text.strip(), flags=re.I)
        starter = spec.get("starter")
        if starter and spec.get("language", "en") == "en" and not re.match(re.escape(starter.rstrip("!")) + r"[!.](?:\s|$)", opening, re.I):
            return f"Start with the selected event: {starter}"
        if not starter and re.match(r"congrat(?:s|ulations)\b", opening, re.I):
            return "Open with the sourced news, or a work question when no news is available."
    if spec.get("revision", 0) < 12 or row.get("channel") != "email" or row.get("template_id") == "guide_extra":
        return ""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    name = greeting_name(row["recipient"], row.get("given_name"))
    hello, closing = {"id": ("Halo", "Salam,"), "vi": ("Chào", "Trân trọng,")}.get(spec.get("language"), ("Hi", "Best,"))
    if len(lines) < 3 or lines[0] != f"{hello} {name}," or closing not in lines[-2:]:
        return f"Start with {hello} {name}, and close with {closing} followed by your optional signature."
    body = lines[1:lines.index(closing)]
    if not body:
        return "Include the email body."
    if spec["block"] == DAY3:
        if not (2 <= len(body) <= 3 and re.search(r"\b(?:15 min(?:ute)?s? this week|15 menit minggu ini|Tuần này.{0,30}15 phút)\b", body[-1], re.I)
                and body[-1].endswith("?") and sum(line.count("?") for line in body) == 1):
            return "Day 3 needs two or three body lines ending with one ask for 15 minutes this week."
    elif spec["block"] == DAY7:
        if (len(body) != 1 or body[0].count("?") != 1 or not body[0].endswith("?")
                or len(body[0].split()) > 25 or not re.search(r"prioritas|ưu tiên|priority|priorities|right person|better person|question for|more of a|someone else|leave it|on your .{0,20}list", body[0], re.I)
                or re.search(r"https?://|minutes?|meeting|book a call", body[0], re.I)):
            return "Day 7 needs one short priority or referral question."
    return ""


def render(trace, row, facts):
    subject, text = render_template(trace, row, facts)
    spec = row["guide"]
    if spec.get("demo_alternate_ask"):
        priority = spec.get("role_priority") or spec["work"]
        if spec["block"] == DAY3:
            ask = f"Free for 15 minutes this week to discuss {priority}?"
        elif spec["block"] == DAY7:
            ask = f"Is {priority} a priority for your team?"
        else:
            ask = f"Where does {priority} fit on your roadmap?"
        text = re.sub(r"[^.!?\n]+\?(?=\s*(?:Best,)?\s*$)", lambda m: (" " if m[0].startswith(" ") else "") + ask, text)
    return subject, text


def render_template(trace, row, facts):
    spec = row["guide"]
    current = spec.get("revision", 0) >= 12
    archived = "outreach-v12.md" if current else "outreach-through-v11.md"
    guide = templates(None if spec.get("revision", 0) >= 13 else GUIDE.parent / "archive" / archived)
    event, block = spec["event"], spec["block"]
    chapter = "Additional emails" if block == "Follow-up" else event
    if current and block in {DAY3, DAY7}:
        chapter = "Cold email cadence"
    raw = guide[chapter][block]
    if spec.get("revision", 0) < 6 and block in {"Day 4 · Email 2", "Day 7 · Email 3"}:
        raw = templates(GUIDE.parent / "archive" / "followups-through-v5.md")[event][block]
    name = greeting_name(row["recipient"], row.get("given_name"))
    if not current and spec.get("revision", 0) >= 6 and block in {"Day 4 · Email 2", "Day 7 · Email 3"}:
        index = int(block.startswith("Day 7"))
        contact = next((c for c in trace["contacts"] if c["id"] == row["contact"]), {})
        angle = role_angle(contact)
        pair = guide["Follow-up role angles"].get(angle) or guide["Follow-up pain points"][spec["topic"]]
        body = pair.split("\n\n")[index]
        questions = {
            "budget_owner": ("Would that free up capacity for a higher priority?", "Is that where you would put engineering time?"),
            "engineering_owner": ("Which ticket would your team try first?", "Would that help your team review the next change?"),
            "champion": ("Would that make a useful first pilot?", "Would that give you enough evidence to assess a pilot?"),
            "gatekeeper": ("What would your reviewers need to see?", "Which check would you want before approving a change?"),
        }
        raw = raw.replace("[stakeholder pain and Devin action]", body).replace(
            "[role-specific question]", questions[angle][index])
    if spec.get("sponsor") and block.endswith("Email 1"):
        raw = guide["Personalisation rules"]["Sponsor first email"]
    elif spec.get("sponsor") and block == "Follow-up":
        raw = guide["Personalisation rules"]["Sponsor follow-up"]
    company = trace["input"].get("name") or trace["input"]["domain"]
    work = TOPICS[spec["topic"]][1]
    fact = facts.get(spec["trigger"], {})
    news = fact.get("claim", "") if spec["trigger"] in row["facts_used"] else ""
    if spec.get("revision", 0) >= 14:
        news = outreach_news(news)
    proof_id = (row.get("proof") or {}).get("fact_id")
    case = verified_proof(proof_id, facts[proof_id]) if proof_id in row["facts_used"] and proof_id in facts else None
    proof = proof_sentence(case["name"], case["first_touch_result"], spec) if case else ""
    case_example = ""
    if case and spec.get("revision", 0) >= 9 and block in FOLLOWUP_BLOCKS:
        work_example = case.get("outreach_work")
        work_line = f"{case['name']} used Devin to {work_example}. " if work_example else ""
        if spec["revision"] >= 10:
            linked_name = f"{case['name']} ({case['url']})"
            case_example = ("" if current else work_line) + proof.replace(case["name"], linked_name, 1)
        else:
            case_example = f"{work_line}{proof} {case['url']}"
    funding = re.search(r"\bSeries [A-Z](?:[0-9]+)?\b", news)
    market = re.search(r"\b(?:into|entered) (?:the )?([A-Z][\w-]*(?: [A-Z][\w-]*){0,2})", news)
    product = re.search(r"\b(?:launched|released|unveiled) ([A-Z][\w-]*(?: [A-Z][\w-]*){0,2})", news)
    if event == NEWS and row["kind"] in {"first_email", "linkedin_note"} and news:
        # Preserve company names and acronyms when embedding the sourced statement.
        clause = re.sub(r"^(The|A|An|Its|It|They|In|During|At)\b", lambda m: m[0].lower(), news)
        news = f"I see that {clause}"
    values = {
        "role-specific question": spec.get("role_question", ""), "Name":name, "Company":company, "Role": next((c.get("title") for c in trace["contacts"] if c["id"] == row["contact"]), None) or "a new role",
        "round": funding[0] if funding else "funding round", "Market":market[1] if market else "new market",
        "Product":product[1] if product else "your new product", "initiative":"this initiative",
        "specific engineering task":work, "specific engineering work":work, "specific rollout task":work,
        "proof":proof, "news":news,
        "customer result and case study": case_example,
    }
    values["Series B"] = values["round"]
    def fill(paragraph):
        def value(match):
            key = match[1]
            return work if "e.g." in key else values[key]
        return re.sub(r"\[([^]]+)\]", value, paragraph).strip()

    subject = fill(guide[event]["Day 0 · Email 1" if current else "Day 1 · Email 1"].splitlines()[0].removeprefix("**Subject — ").removesuffix("**"))
    if priority := spec.get("role_priority"):
        if block == DAY7:
            return spec.get("thread_subject") or subject, f"Hi {name},\n\nWould you put {priority} on your priority list, or is someone else closer to it?\n\nBest,"
        if block == DAY3 and not case:
            return spec.get("thread_subject") or subject, (
                f"Hi {name},\n\nIf {work} is competing with roadmap work, Devin could help free up capacity.\n\n"
                f"Would you have 15 minutes this week to discuss {priority}?\n\nBest,")
    if row["kind"] == "first_email" and (spec.get("second_signal") or spec.get("length") or spec.get("omit_cases")):
        opener = spec.get("starter") or news
        secondary = outreach_news(facts.get(spec.get("second_signal"), {}).get("claim", ""))
        question = spec["role_question"]
        detail = ""
        if spec.get("length") == "standard":
            detail = f"Devin could help with {work} while your engineers review the changes."
        elif not proof and "Devin" not in question:
            detail = f"Devin could help with {work}."
        return subject, "\n\n".join(filter(None, (f"Hi {name},", opener, secondary, detail, proof, question, "Best,")))
    if spec.get("starter") and row["kind"] in {"first_email", "linkedin_note"}:
        opening = spec["starter"]
        # Keep an explicitly attributed funding plan, without repeating the date and valuation.
        stated_plan = re.search(r"\b(?:said|says|stated) (?:that )?(?:the (?:funding|round)|it) (?:would|will) ([^.!?]+)", news, re.I)
        detail = f"{company} said the funding would {stated_plan[1].rstrip('.')}." if stated_plan and event == "2. Funding round" else ""
        if row["channel"] == "linkedin":
            return "", " ".join(filter(None, (f"Hi {name},", opening, proof, spec["role_question"])))
        hypothesis = guide["Personalisation rules"]["Sponsor work hypothesis" if spec["sponsor"] else "Work hypothesis"]
        return subject, "\n\n".join(filter(None, (f"Hi {name},", " ".join(filter(None, (opening, detail))), fill(hypothesis), proof, spec["role_question"], "Best,")))
    if row["channel"] == "linkedin":
        if spec.get("revision", 0) >= 3:
            # Keep both inputs for the writing pass even when the raw facts need compression.
            parts = [f"Hi {name},", news, proof, spec.get("role_question") or "Open to connecting?"]
            if not news and not proof:
                parts.insert(1, f"Is {work} a priority for your team?")
            note = " ".join(filter(None, parts))
            if len(note) > 300 and news and proof:
                note = f"{news} {proof}"
            return "", note
        if event == NEWS:
            opening, closing = "Hi [Name],", raw.split("[proof]")[-1].strip()
        else:
            opening, _, rest = raw.partition("!")
            opening += "!"
            closing = rest.rsplit(". ", 1)[-1]
        pieces = [fill(opening), news, proof, closing]
        for optional in (2, 1):
            note = " ".join(filter(None, pieces))
            if len(note) <= 300:
                return "", note
            pieces[optional] = ""
        return "", " ".join(filter(None, pieces))

    parts = []
    for paragraph in raw.split("\n\n"):
        if paragraph.startswith("**Subject"):
            continue
        if block.endswith("Email 1") and event != NEWS and not spec.get("sponsor"):
            if paragraph.startswith("Congrats"):
                parts.extend([fill(paragraph.partition("!")[0])+"!", news])
                continue
            if paragraph.startswith(("I saw", "If ")):
                fallback = guide["Personalisation rules"]["Work hypothesis"]
                parts.extend([fill(fallback), proof])
                continue
        if "[Customer]" in paragraph:
            parts.extend([proof, "Would a short example be useful?"])
            continue
        if paragraph.startswith("You mentioned [growth priority]"):
            paragraph = paragraph.partition(". ")[2]
        parts.append(fill(paragraph))
    if block.endswith("Email 1") and spec.get("role_question"):
        parts = [spec["role_question"] if part.endswith("?") else part for part in parts]
    return spec.get("thread_subject") or subject, "\n\n".join(filter(None, parts))
