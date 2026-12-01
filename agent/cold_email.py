"""Compose the live first email from a dated trigger and published Devin proof."""
import re

from .config import load_yaml
from .contacts import greeting_name, name_key
from .crm import OUTREACH_EXCLUDED_CUSTOMERS, SECTORS
from .evidence_sources import iso_day, recorded_research_date, signal_recency
from .sources import public_url, stable_key


STYLE = re.compile(r"!|\b(?:revolutioni[sz]\w*|unlock\w*|leverag\w*|game[- ]chang\w*)\b", re.I)
GATEKEEPER = re.compile(r"\b(?:ciso|chief information security officer|security|compliance|risk|architect(?:ure)?|procurement|vendor management)\b", re.I)
CHAMPION = re.compile(r"\b(?:transformation|digital strategy|innovation|(?:AI|GenAI) cent(?:er|re) of excellence|AI CoE)\b", re.I)
BUDGET = re.compile(r"\b(?:CEO|CFO|CIO|CTO|COO|chief (?:executive|financial|information|technology|operating|digital) officer)\b"
                    r"|\b(?:head|group head) (?:of )?(?:group technology|technology and operations)\b", re.I)
ENGINEERING = re.compile(r"\b(?:engineering|platform|core banking|applications?|developer experience|developer productivity|data)\b", re.I)
TRIGGER = re.compile(r"\b(?:announced?|launch\w*|appoint\w*|joined|rais(?:ed|es)|secured|closed|expand\w*"
                     r"|hiring|hire[sd]|open(?:ed|s)|began|started|is moving|plans? to|will migrat\w*)\b", re.I)
SECURITY_TOPIC = re.compile(r"\b(?:security|regulat\w*|compliance|audit)\b", re.I)

# Each topic supplies a subject, a question-framed work hypothesis and a matching case-study category.
TOPICS = {
    "migration": ("Migration tickets", "moving services off the old stack", r"\bmigrat\w*|\bmoderni[sz]\w*|\blegacy\b"),
    "integration": ("Integration maintenance", "keeping integrations working as APIs change", r"\bintegrat\w*|\bconnectors?\b|\bAPIs?\b"),
    "incident triage": ("Recurring incidents", "investigating repeat incidents on call", r"\bon.call\b|\bincident\w*|\boutage\w*|\btriage\b"),
    "bug triage": ("Recurring bug backlog", "reproducing bugs that keep coming back", r"\bbugs?\b|\bbugfix\w*"),
    "regression testing": ("Regression coverage", "adding regression tests for fragile workflows", r"\btests?\b|\bregression\b|\bflaky\b"),
    "technical debt": ("Maintenance backlog", "clearing dependency upgrades from the backlog", r"\btech(?:nical)? debt\b|\bupgrad\w*|\bdependenc\w*"),
    "backlog": ("Recurring engineering work", "working through recurring maintenance tickets", None),
}

ANGLE_COPY = {
    "budget_owner": (
        "The title points to engineering capacity and modernisation priorities.",
        "That may put more pressure on how you allocate engineering time.",
        "I work with technology leaders who want to make room for recurring maintenance without adding to the team's workload.",
        "Where would extra engineering capacity make the biggest difference?",
    ),
    "engineering_owner": (
        "The title suggests ownership of day-to-day engineering work.",
        "That may leave your team with more routine tickets to get through.",
        "I work with engineering teams on the repeat tickets that keep interrupting planned work and need a change someone can review.",
        "Is there a recurring ticket you'd want to see Devin take on first?",
    ),
    "champion": (
        "The title suggests ownership of change programmes and proposals for a pilot.",
        "That may make it a good time to test a pilot with an output you can share.",
        "I work with teams that need a small engineering pilot with tangible output they can show to the people deciding what to fund next.",
        "Would a one-ticket pilot give you something useful to share internally?",
    ),
    "gatekeeper": (
        "The title calls for a conversation about review and controls.",
        "",
        "I’m reaching out about how your team could review work from Devin. An engineering team can scope a ticket, review the proposed change and its test results, and decide whether to approve it.",
        "Would a sample pull request and its test results help with your review?",
    ),
}
ANGLE_LABELS = {"budget_owner": "Budget owner", "engineering_owner": "Engineering owner",
                "champion": "Champion", "gatekeeper": "Gatekeeper"}


def role_angle(contact):
    title = contact.get("title") or ""
    if GATEKEEPER.search(title) or contact.get("centre") == "security_risk":
        return "gatekeeper"
    if BUDGET.search(title) or contact.get("centre") == "executive_sponsor":
        return "budget_owner"
    if CHAMPION.search(title):
        return "champion"
    if ENGINEERING.search(title):
        return "engineering_owner"
    return "champion" if contact.get("centre") == "modernisation_programme" else "engineering_owner"


SPONSOR_IMPACT_RULE = (
    "For executive sponsors, follow the selected event starter with an outcome across teams, such as engineering capacity, "
    "delivery speed, cost or roadmap progress. Ask about that priority. Reject offers to run a "
    "scoped pilot or choose a single ticket. Use specific work to explain the outcome. "
    "Keep customer results attributed and distinguish achieved impact from projections."
)


def sponsor_impact_issue(text):
    # A customer's historical pilot can be evidence. Check the rep's offer and question.
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
        if re.search(r"\b(?:could|would|shall|should|let.s|try|start|propose|offer|can we|open to|which|want to|we can|devin can)\b", sentence, re.I):
            if re.search(r"\b(?:pilot|small test|(?:single|one|scoped) (?:ticket|change|task))\b", sentence, re.I):
                return SPONSOR_IMPACT_RULE
    return ""


def proof_catalog():
    for row in load_yaml("data/devin_case_studies.yml"):
        if (row.get("first_touch_result") and row["name"].casefold() not in OUTREACH_EXCLUDED_CUSTOMERS
                and re.fullmatch(r"https://devin\.ai/customers/[\w-]+", row.get("url", ""))):
            yield row


def matched_proof(trace, topic, context, *, industry_fallback=False):
    from .company import account_display_name, sourced_industry

    industry = (sourced_industry(trace) or {}).get("value") or ""
    sector = next((key for key, pattern in SECTORS.items() if re.search(rf"\b(?:{pattern})\b", industry, re.I)), None)
    if not sector and re.search(r"\b(?:financial platform|payments? (?:processing|providers?|integrations?))\b",
                                f"{industry} {context}", re.I):
        sector = "finance"
    bank = industry_fallback and bool(
        re.search(r"\bbank(?:s|ing)?\b", industry + " " + account_display_name(trace), re.I)
        or sector in (None, "finance") and re.search(r"\b(?:core banking|retail banking|credit[- ]assessment tool|credit risk managers)\b", context, re.I))
    if bank:
        sector = "finance"
    company = trace["input"]
    names = {name_key(company.get("name") or ""), name_key(account_display_name(trace)),
             name_key((company.get("domain") or "").partition(".")[0])}
    eligible = [row for row in proof_catalog() if name_key(row["name"]) not in names]
    if bank:
        bank_cases = [row for row in eligible if row.get("subsector") == "banking"]
        eligible = bank_cases or eligible
    matches = [row for row in eligible if topic in row["first_touch_topics"]]
    if not matches and industry_fallback and sector:
        matches = [row for row in eligible if row["industry"] == sector]
    def rank(row):
        overlap = sum(bool(re.search(rf"(?<!\w){re.escape(term)}(?!\w)", context, re.I))
                      for term in row.get("first_touch_cues", ()))
        return row["industry"] != sector, -overlap, row["name"]

    return min(matches, key=rank, default=None)


def proof_record(case):
    url, result = case["url"], case["first_touch_result"]
    return {"name": case["name"], "published_metric": result, "url": url,
            "fact_id": "f_outreach_case_" + stable_key(url, result)[:12],
            "label": "Published Devin customer story"}


def register_proof(trace, proof):
    from .contact_research import add_source

    url, result, ident = proof["url"], proof["published_metric"], proof["fact_id"]
    if any(row["id"] == ident for row in trace["facts"]):
        return
    source = next((row for row in trace["sources"] if row.get("url") == url and row.get("type") == "devin_customer_proof"), None)
    if not source:
        source = add_source(trace, "devin_customer_proof", url, {"status": "ok", "reason": "Official Devin customer story"})
    trace["facts"].append({"id": ident, "source": source["id"], "claim": result, "quote": result,
                           "event_date": None, "extracted_by": "rules"})


def verified_proof(fact_id, fact):
    if not fact_id.startswith("f_outreach_case_"):
        return None
    for row in proof_catalog():
        if row["url"] != fact.get("url"):
            continue
        for result in (row["first_touch_result"], row.get("sponsor_result")):
            if result and result == fact.get("claim") and fact_id == "f_outreach_case_" + stable_key(row["url"], result)[:12]:
                return {**row, "first_touch_result": result}
    return None


def choose_trigger(trace, candidates, facts):
    from .outreach_copy import plain_fact_opener

    reference = recorded_research_date(trace)
    if not reference:
        return None
    company = trace["input"]["name"]
    for key in dict.fromkeys(candidates):
        fact = facts.get(key)
        if (not fact or not public_url(fact.get("url"))
                or signal_recency(iso_day(fact.get("event_date")), reference) != "current"):
            continue
        line = plain_fact_opener(fact, company)
        if (line and len(line.split()) <= 25 and "?" not in line and not STYLE.search(line)
                and not SECURITY_TOPIC.search(line) and TRIGGER.search(line)):
            return key
    return None


def first_touch_lines(trace, draft, facts):
    from .outreach_copy import plain_fact_opener

    spec = draft["first_touch"]
    role, topic = spec["role"], spec["topic"]
    _, impact, introduction, ask = ANGLE_COPY[role]
    subject, work, _ = TOPICS[topic]
    keys = draft["facts_used"]
    trigger = spec["trigger_id"]
    proof = (draft.get("proof") or {}).get("fact_id")
    trigger_text = plain_fact_opener(facts[trigger], trace["input"]["name"]) if trigger in keys and trigger in facts else ""
    case = verified_proof(proof, facts[proof]) if proof in keys and proof in facts else None
    if spec.get("compact"):
        impact = "That may put more work in your queue."
        ask = {"budget_owner": "Which priority needs more engineering capacity?",
               "engineering_owner": "Which repeat ticket would you start with?",
               "champion": "Would one example help you pitch a pilot?",
               "gatekeeper": "Would a reviewed sample change be useful?"}[role]
    if role == "gatekeeper":
        subject = "Reviewing Devin's changes"
        work_line = ("I'd guess the first question is what your reviewers would see. "
                     "We could start with one test change and its review record.")
    else:
        fit = {
            "budget_owner": "Devin could free up engineering capacity for roadmap priorities by automating recurring work.",
            "engineering_owner": "Devin can take one ticket and leave a tested pull request for your engineers to review.",
            "champion": "A small pilot with Devin could give you one tested change to share internally in a few weeks.",
        }[role]
        if spec.get("compact") and role != "budget_owner":
            fit = "Devin can take one ticket and leave a tested change for review."
        work_line = f"I'd guess {work} sometimes gets pushed down the queue. {fit}"
    proof_line = f"{case['name']} reports “{case['first_touch_result']}” in its Devin case study." if case else ""
    first_name = greeting_name(draft.get("recipient"), draft.get("given_name"))
    lines = {
        "subject": subject, "greeting": f"Hi {first_name}," if first_name else "Hi,",
        "opening": "" if trigger_text else introduction,
        "trigger_line": f"{trigger_text} {impact}" if trigger_text else "",
        "work_line": work_line,
        "review_line": ("The review would start with the code change and its test results, so the team can decide whether to try another."
                        if spec.get("extra_review") else ""),
        "proof_line": proof_line,
        "cta": ask, "short_cta": ask, "signoff": "Best,",
    }
    return lines


def compose_first_touch(trace, row, contact, facts, trigger_candidates, context, maximum, banned):
    role = role_angle(contact)
    topic = next((key for key, (_, _, pattern) in TOPICS.items() if pattern and re.search(pattern, context, re.I)), "backlog")
    trigger = choose_trigger(trace, trigger_candidates, facts) if role != "gatekeeper" else None
    if role == "gatekeeper":
        topic = "backlog"
    case = matched_proof(trace, topic, context) if topic != "backlog" else None
    proof = proof_record(case) if case else None
    record = {"role": role, "angle": ANGLE_LABELS[role], "why": ANGLE_COPY[role][0], "topic": topic, "trigger_id": trigger}
    if proof:
        facts = {**facts, proof["fact_id"]: {"url": proof["url"], "claim": proof["published_metric"], "event_date": None}}

    def render(proof_used, compact, extra_review):
        row["proof"] = proof_used
        row["facts_used"] = ([trigger] if trigger else []) + ([proof_used["fact_id"]] if proof_used else [])
        row["first_touch"] = {**record, "compact": compact, "extra_review": extra_review}
        lines = first_touch_lines(trace, row, facts)
        body = "\n\n".join(filter(None, (lines[key] for key in
                          ("greeting", "trigger_line", "opening", "work_line", "review_line", "proof_line", "cta", "signoff"))))
        return lines["subject"], body

    for case in (proof, None) if proof else (None,):
        for compact, extra_review in ((False, False), (False, True), (True, False), (True, True)):
            subject, body = render(case, compact, extra_review)
            if (60 <= len(body.split()) <= min(maximum, 90) and not STYLE.search(subject + "\n" + body)
                    and not any(phrase.casefold() in (subject + "\n" + body).casefold() for phrase in banned)):
                if case:
                    register_proof(trace, case)
                return subject, body
    return None
