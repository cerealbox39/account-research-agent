"""Deterministic approval checks and local-only delivery simulation."""
import csv
import io
import re
from textwrap import shorten

import yaml

from . import outreach_guide, outreach_writer
from .outreach_feedback import disputed, disputed_research
from .cold_email import STYLE as FIRST_TOUCH_STYLE, first_touch_lines, verified_proof, role_angle, sponsor_impact_issue
from .config import ROOT
from .contacts import name_key
from .draft_format import draft_bodies
from .drafts import active_rules, unverified_numbers
from .evidence import evidence_facts
from .evidence_sources import iso_day
from .exports import markdown, spreadsheet_cell
from .outreach_copy import (
    BLURB_WORD_LIMIT, LOCALIZED_LINES, MIGRATION_FOLLOW_UP, ROLE_LED_FIRST_EMAIL, email_word_limit, has_webpage_artifacts, outreach_lines,
    plain_fact_opener, split_intro,
)
from .rep_rules import banned_phrases, word_limit
from .sources import public_url, redact, scope, stable_key

OPEN = {"draft", "scheduled"}
REPLY_TAGS = {"interested": "Interested", "not now": "Not now", "wrong person": "Wrong person",
              "unsubscribe": "Unsubscribe", "reply received": "Reply received"}
DATE_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2}(?:T\d\d:\d\d)?\s*[—–:-]\s*")
SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
EMAIL = re.compile(r"[^\s@]+@((?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,})", re.I)
EXCERPT = re.compile(r"“(.+?)…”")


def select_steps(trace, steps, contact_ids, touch):
    contacts = {row["id"]: row for row in trace["contacts"]}
    explicit = contact_ids is not None
    selected = set(contact_ids) if explicit else {key for key, row in contacts.items() if row["include_in_plan"]}
    if not selected <= contacts.keys():
        raise ValueError("Select known outreach contacts")
    if touch is not None and (type(touch) is not int or touch < 1):
        raise ValueError("Touch must be a positive integer")
    steps_by_id = {row["id"]: row for row in steps}
    drafts = []
    seen_ids = set()
    for contact in sorted(selected):
        row_contact = contacts[contact]
        if row_contact["centre"] == "connector":
            contact_rows = [
                row for row in trace["drafts"]
                if row["kind"] == "intro_note"
                and name_key(row.get("recipient", "")) == name_key(row_contact["name"])
                and current_route(trace, row)
            ]
        else:
            contact_rows = [row for row in trace["drafts"] if row["contact"] == contact and row["kind"] != "forwardable"]
        relevant = [row for row in contact_rows
                    if (row["touch"] == touch if touch is not None else not row["collapsed"] or explicit)]
        if touch is None and relevant:
            primary = [row for row in relevant if not row["collapsed"]] or relevant
            open_rows = [row for row in primary if steps_by_id.get(row["id"], {}).get("status") in OPEN]
            eligible = [row for row in open_rows if not awaits_warm_intro(row, steps)]
            failed_intro = any(
                intro["kind"] == "intro_note" and intro["route"] == "warm_intro" and intro["status"] == "bounced"
                and any(row["contact"] == intro["contact"] and row["recipient"] == intro["recipient"]
                        for row in open_rows) for intro in steps
            )
            if open_rows and not eligible and failed_intro:
                eligible = [row for row in contact_rows if row["collapsed"]
                            and steps_by_id.get(row["id"], {}).get("status") in OPEN
                            and not awaits_warm_intro(row, steps)]
            open_rows = eligible
            day = min((row["day"] for row in open_rows), default=None)
            relevant = [row for row in open_rows if row["day"] == day]
        for item in relevant:
            if item["id"] not in seen_ids:
                seen_ids.add(item["id"])
                drafts.append(item)
    return sorted(drafts, key=lambda row: (row["contact"], row["touch"])), contacts, steps_by_id


def supported_text(draft, facts, company_name=""):
    quotes = {}
    for key in draft["facts_used"]:
        if key in facts:
            raw = DATE_PREFIX.sub("", facts[key]["claim"]).strip()
            if raw:
                quotes.setdefault(raw, set()).add(key)
            plain = plain_fact_opener(facts[key], company_name)
            if plain:
                quotes.setdefault(plain, set()).add(key)
    if draft["channel"] == "linkedin":
        for match in EXCERPT.finditer(draft["text"]):
            keys = {key for quote, ids in quotes.items() if quote.startswith(match[1] + " ") for key in ids}
            if keys:
                quotes.setdefault(match[0], set()).update(keys)
    return {quote: quotes[quote] for quote in sorted(quotes, key=lambda quote: (-len(quote), quote))}


def draft_specificity(draft, contact, quotes, fixed, grounded):
    boilerplate = {fixed.get(key) for key in ("greeting", "signoff", "cold_signature")}
    specific_keys = ["cold_opener", "cold_account_opener", "personalized_opener"]
    if draft.get("cold_template") == ROLE_LED_FIRST_EMAIL:
        specific_keys.append("cold_cta")
    specific_lines = {fixed[key]: key for key in reversed(specific_keys) if fixed.get(key)}
    title = (name_key(contact.get("title") or "")
             if draft["route"] == "direct" and draft["recipient"] == contact["name"] else "")
    normalized_quotes = [(name_key(quote), ids) for quote, ids in quotes.items()]
    text = draft["text"]
    role_used = False
    matched_facts = set()
    for line in sorted(filter(None, boilerplate | specific_lines.keys()), key=lambda line: (-len(line), line)):
        text, count = re.subn(r"(?<!\w)" + re.escape(line) + r"(?!\w)", "\n", text)
        if count and (key := specific_lines.get(line)):
            if fact_id := grounded.get(key):
                matched_facts.add(fact_id)
            if title and (f" {title} " in f" {name_key(line)} "
                          or key == "cold_opener" and fixed.get("cold_account_opener")
                          and line != fixed["cold_account_opener"]):
                role_used = True
    for sentence in SENTENCE.split(text):
        sentence = sentence.strip()
        if not sentence:
            continue
        normalized = f" {name_key(sentence)} "
        matches_role = bool(title and f" {title} " in normalized)
        matches_facts = {key for quote, ids in normalized_quotes if quote and f" {quote} " in normalized for key in ids}
        role_used |= matches_role
        matched_facts.update(matches_facts)
    return role_used, matched_facts


def specificity_detail(roles, claims):
    titles = list(roles)
    claims = list(claims)
    details = [*titles[:1], *claims[:1], *titles[1:], *claims[1:]]
    details = list(dict.fromkeys(shorten(redact(detail), width=125, placeholder="…") for detail in details if detail))
    if not details:
        return None
    summary = "Tailored to: " + "; ".join(details[:2])
    return summary + (f"; +{len(details) - 2} more" if len(details) > 2 else "")


def mapped_line(line, quotes):
    matched = False
    rest = line.strip()
    while rest:
        for quote in quotes:
            tail = rest[len(quote):]
            if rest.startswith(quote) and (not tail or quote[-1] in ".!?" and tail[0].isspace()):
                rest = tail.lstrip()
                matched = True
                break
        else:
            return False
    return matched


def canonical_domain(value):
    return value.strip().casefold().rstrip(".").removeprefix("www.")


def domain_issue(trace, facts, emails, recipient_ids, aliases):
    account = trace["input"]
    domain = canonical_domain(account.get("domain") or "")
    if not domain or account.get("domain_source") not in {"resolved", "given", "picked"}:
        return "Choose the company’s website so its domain can be verified."
    known = any(scope(row["url"], domain) for row in facts.values())
    name = " ".join(re.findall(r"\w+", account.get("name", "").casefold()))
    names = {" ".join(re.findall(r"\w+", row["claim"].casefold()))
             for row in facts.values() if scope(row["url"], domain)}
    match = (canonical_domain(account.get("name", "").casefold().removeprefix("https://").removeprefix("http://").rstrip("/")) == domain
             or any(name and f" {name} " in f" {value} " for value in names)
             or any(canonical_domain(row["domain"]) == domain and row["name"].casefold() == account.get("name", "").casefold()
                    for row in account.get("candidates", [])))
    identity = trace.get("company_identity") or {}
    official_identity = (public_url(identity.get("legal_name_url")) and scope(identity["legal_name_url"], domain)
                         and name in {name_key(identity.get(field) or "") for field in
                                      ("legal_name", "abbreviation", "display_name")} - {""})
    if not ((known and match) or official_identity):
        return f"The research does not verify {domain} as the company’s website."
    allowed = {domain, *(canonical_domain(value) for value in aliases)}
    for key, address in emails.items():
        if key not in recipient_ids:
            return "The email address is associated with a contact outside this draft."
        email = EMAIL.fullmatch(address.strip()) if isinstance(address, str) else None
        if not email:
            return "Enter a valid email address for the recipient."
        if canonical_domain(email[1]) not in allowed:
            return f"The recipient’s email domain differs from {domain} and its configured aliases."


def warm_connectors(trace, contact_id):
    deprioritised = {row["id"] for row in trace.get("contacts", []) if row.get("deprioritised_reason")}
    return [row for row in trace["paths"]["connectors"]
            if row.get("intro_gate") and row["target_id"] == contact_id and row.get("id") not in deprioritised]


def warm_intro_recipient_id(trace, draft):
    if (draft["channel"], draft["kind"], draft["route"]) != ("email", "intro_note", "warm_intro"):
        return None
    ids = {row["id"] for row in warm_connectors(trace, draft["contact"])
           if row.get("id") and row["id"] != draft["contact"] and row["name"] == draft["recipient"]}
    return next(iter(ids)) if len(ids) == 1 else None


def current_route(trace, draft):
    if draft["kind"] == "forwardable":
        return False
    if draft["route"] not in {"warm_intro", "partner"}:
        return True
    if trace["route"]["name"] != "partner_or_warm_intro":
        return False
    if draft["route"] == "warm_intro":
        names = {row["name"] for row in warm_connectors(trace, draft["contact"])}
    else:
        names = {row["name"] for row in trace["paths"]["partners"] if row["status"] == "confirmed"}
    return draft.get("recipient") in names


def awaits_warm_intro(step, steps):
    return step["route"] == "warm_intro" and step["day"] > 0 and not any(
        intro["kind"] == "intro_note" and intro["route"] == "warm_intro"
        and intro["contact"] == step["contact"] and intro["recipient"] == step["recipient"]
        and intro["status"] in {"sent", "opened", "replied"} for intro in steps
    )


def check_plan(trace, steps, contact_ids, touch, recipient_emails, aliases, *, prefer_email=False):
    selected, contacts, by_id = select_steps(trace, steps, contact_ids, touch)
    emails = [row for row in selected if row["channel"] == "email"] if prefer_email else []
    drafts = emails or selected
    single_email = len(emails) == 1

    def with_drafts(detail, ids):
        return detail if single_email else detail + ": " + ", ".join(ids)

    recipient_ids = contacts.keys() | {
        cid for draft in drafts if (cid := warm_intro_recipient_id(trace, draft))
    }
    holds = disputed_research(trace)
    disputed_ids = []
    all_facts = evidence_facts(trace)
    facts = {key: fact for key, fact in all_facts.items()
             if public_url(fact["url"]) and (iso_day(fact["event_date"]) or verified_proof(key, fact))}
    role = [contacts[row["contact"]]["role_status"] for row in drafts]
    company_name = trace["input"].get("name", "")
    claim_errors, number_errors, long, long_blurbs, hard_errors = [], [], [], [], []
    duplicate_ids = []
    missing_case_ids = []
    pending_notes = []
    narrow_sponsor_ids = []
    cadence_errors = []
    roles, matched_claims, untailored = {}, {}, {}
    hard_rules = active_rules((ROOT / "rules" / "rep-rules.md").read_text(encoding="utf-8"))["hard"]
    limit = min((value for rule in hard_rules if (value := word_limit(rule)) is not None and value > 0), default=None)
    banned = [phrase.casefold() for rule in hard_rules for phrase in banned_phrases(rule)]
    for row in drafts:
        if disputed(holds, None, row["text"]) or any(disputed(holds, k, all_facts.get(k, {}).get("claim")) for k in row["facts_used"]):
            disputed_ids.append(row["id"])
        if (trace.get("mode") == "live" or row.get("guide")) and outreach_writer.duplicate_recipient_copy(row, row["text"], trace["drafts"]):
            duplicate_ids.append(row["id"])
        if outreach_writer.needs_linkedin_review(trace, row, all_facts):
            pending_notes.append(row["id"])
        quotes = supported_text(row, facts, company_name)
        text, subject = row["text"], row["subject"]
        if row.get("formatting"):
            text, _ = draft_bodies(row["formatting"], include_urls=False, proof_url=(row.get("proof") or {}).get("url"))
        grounded = {}
        first_touch = row.get("first_touch")
        fixed = first_touch_lines(trace, row, facts) if first_touch else outreach_lines(trace, row, grounded=grounded)
        translated = [] if first_touch else [outreach_lines(trace, row, language=language) for language in LOCALIZED_LINES]
        body = [line for line in text.replace("\r\n", "\n").split("\n") if line.strip()]
        role_led = row.get("cold_template") == ROLE_LED_FIRST_EMAIL
        sourced_openers = ({"cold_opener", "cold_account_opener"}
                           if role_led else {"cold_opener"} if row.get("cold_template") == MIGRATION_FOLLOW_UP else set())
        if "personalized_opener" in grounded:
            sourced_openers.add("personalized_opener")
        if first_touch:
            sourced_openers.update(key for key in ("trigger_line", "proof_line") if fixed.get(key))
        body_exclusions = {"subject", "cold_subject", "cold_signature"} | sourced_openers
        allowed = {value for variant in [fixed, *translated] for key, value in variant.items() if key not in body_exclusions}
        fixed_subjects = {variant[key] for variant in [fixed, *translated]
                          for key in ("subject", "offer", "cta", "short_cta", "cold_subject") if key in variant}
        intro_asks = {variant[key] for variant in [fixed, *translated]
                      for key in ("intro_ask", "intro_ask_short") if key in variant}
        guide = row.get("guide")
        approved = None
        guide_ask = None
        if guide:
            expected_subject, expected = outreach_guide.render(trace, row, facts)
            approved = outreach_writer.reviewed_copy(row, facts)
            if approved:
                expected_subject, expected = approved
            allowed = set(expected.splitlines())
            fixed_subjects = {expected_subject}
            guide_ask = next((line for line in expected.splitlines() if line.startswith("Open to 15 minutes")), None)
        greeting, signoff = fixed.get("greeting"), fixed["signoff"]
        is_intro = row["kind"] == "intro_note"
        intro = split_intro(text) if is_intro else None
        blurb_sourced = False
        if intro:
            body, blurb = intro
            blurb_mapped = [mapped_line(line, quotes) for line in blurb]
            congrats_lines = {variant["congrats"] for variant in [fixed, *translated] if "congrats" in variant}
            blurb_allowed = set(fixed_subjects) | congrats_lines
            blurb_sourced = any(blurb_mapped)
            for line, sourced in zip(blurb, blurb_mapped):
                if not sourced and line not in blurb_allowed:
                    blurb_sourced = False
                blurb_allowed.discard(line)
                if not sourced:
                    allowed.discard(line)
            if len(" ".join(blurb).split()) >= BLURB_WORD_LIMIT:
                long_blurbs.append(row["id"])
        signoff_at = None
        unsupported = False
        has_intro_ask = False
        mapped_openers = {fixed.get(key) for key in sourced_openers}
        mapped = [line in mapped_openers or mapped_line(line, quotes) for line in body]
        for i, (line, sourced) in enumerate(zip(body, mapped)):
            if signoff_at is None and line in allowed and (line != greeting or i == 0):
                allowed.remove(line)
                if line == signoff:
                    signoff_at = i
                has_intro_ask |= line in intro_asks
            elif line == fixed.get("cold_signature") and signoff_at == i - 1 and i == len(body) - 1:
                continue
            elif not sourced:
                unsupported = True
        is_generic = row.get("outreach_angle") == "generic_opener" and not row["facts_used"]
        # Fixed cold-outreach templates carry no account claims beyond their pre-approved
        # lines, so they satisfy the required-claim check the way generic openers do.
        legacy_cold = row.get("cold_template") in {"first_email", "follow_up"}
        has_required_claims = (True if guide or is_generic or legacy_cold and not is_intro
                               else (blurb_sourced if is_intro else any(mapped)))
        if guide and guide["event"] != outreach_guide.NEWS and not (guide.get("revision", 0) >= 12 and guide["block"] in outreach_guide.FOLLOWUP_BLOCKS):
            trigger = guide["trigger"]
            has_required_claims = (trigger in row["facts_used"] and trigger in facts and
                                   outreach_guide.event_for(facts[trigger]["claim"], row["recipient"]) == guide["event"])
        saved_proof = (row.get("proof") or {}).get("fact_id")
        missing_proof = first_touch and saved_proof in row["facts_used"] and fixed.get("proof_line") not in body
        if (guide and guide.get("revision", 0) >= 9
                and (trace.get("mode") == "live" or guide["revision"] >= 12)
                and guide.get("block") in outreach_guide.FOLLOWUP_BLOCKS
                and (guide["revision"] < 12 or guide["block"] == outreach_guide.DAY3 and saved_proof)):
            case = outreach_guide.verified_proof(saved_proof, facts[saved_proof]) if saved_proof in facts else None
            linked = False
            if case:
                linked = (f"{case['name']} ({case['url']})" in text and text.count(case['url']) == 1
                          if guide["revision"] >= 10 else case["url"] in text.split())
            missing_proof = (not linked or saved_proof not in row["facts_used"]
                             or case["name"].casefold() not in text.casefold()
                             or bool(unverified_numbers(case["first_touch_result"], "", text)))
            if missing_proof:
                missing_case_ids.append(row["id"])
        if ("greeting" not in fixed or is_intro and not has_intro_ask
                or missing_proof
                or any(key not in facts for key in row["facts_used"]) or not has_required_claims
                or redact(text) != text or redact(subject) != subject
                or has_webpage_artifacts(text) or has_webpage_artifacts(subject)
                or unsupported
                or subject and subject not in fixed_subjects and not mapped_line(subject, quotes)):
            claim_errors.append(row["id"])
        if unverified_numbers(outreach_guide.numeric_claim_text(row, text), subject, "\n".join(quotes), meeting_ask=fixed.get("cold_cta") if role_led else guide_ask):
            number_errors.append(row["id"])
        contact = contacts[row["contact"]]
        if row.get("route") == "direct" and role_angle(contact) == "budget_owner" and sponsor_impact_issue(text):
            narrow_sponsor_ids.append(row["id"])
        if issue := outreach_guide.cadence_issue(row, text):
            cadence_errors.append(issue)
        role_used, used_facts = draft_specificity({**row, "text": text}, contact, quotes, fixed, grounded)
        if approved == (subject, text) and row["route"] == "direct" and row["recipient"] == contact["name"]:
            # The writing review already checks role fit and grounded paraphrases for this exact copy.
            role_used = True
        if first_touch:
            role_used = fixed["work_line"] in body
            if fixed.get("trigger_line") in body:
                used_facts.add(first_touch["trigger_id"])
        claims = [plain_fact_opener(facts[key], company_name).rstrip(".!?")
                  for key in sorted(used_facts) if key in facts and not key.startswith("f_proof_")
                  and not verified_proof(key, facts[key])]
        claims = list(filter(None, claims))
        if not role_used and not claims:
            recipient = redact(row["recipient"] or contact["name"])
            untailored[recipient] = None
        if role_used:
            roles[f"{contact['name'].split()[0]}’s role ({contact['title']})"] = None
        matched_claims.update(dict.fromkeys(claims))
        first_email_words = len(text.split()) if row["kind"] == "first_email" else 0
        template_limit = email_word_limit(row)
        if (first_touch and (not 60 <= first_email_words <= 90 or not 1 <= len(subject.split()) < 6
                            or FIRST_TOUCH_STYLE.search(subject + "\n" + text))
                or limit is not None and first_email_words > limit
                or row["channel"] == "email" and not intro and template_limit is not None and len(text.split()) > template_limit
                or row["channel"] == "whatsapp" and is_intro and len(" ".join(body).split()) > 60
                or any(phrase in (text + "\n" + subject).casefold() for phrase in banned)):
            hard_errors.append(row["id"])
        if (limit is None and first_email_words > 90
                or is_intro and len(" ".join(body).split()) >= BLURB_WORD_LIMIT
                or row["channel"] == "linkedin" and len(text) > 300):
            long.append(row["id"])
    available = bool(drafts) and all(by_id.get(row["id"], {}).get("status") in OPEN for row in drafts)
    if contact_ids is not None:
        covered = {row["contact"] for row in selected}
        intro_recipients = {name_key(row.get("recipient", "")) for row in selected if row["kind"] == "intro_note"}
        for cid in contact_ids:
            if cid in contacts and contacts[cid]["centre"] == "connector":
                if name_key(contacts[cid]["name"]) in intro_recipients:
                    covered.add(cid)
        available &= set(contact_ids) <= covered
    waiting = [row["id"] for row in drafts if awaits_warm_intro(row, steps)]

    def result(key, status, detail):
        return {"id": key, "result": status, "detail": detail}

    specificity = specificity_detail(roles, matched_claims) if not untailored else None
    missing_specificity = "No account-specific detail found"
    if len(drafts) > 1 and untailored:
        missing_specificity += " for " + ", ".join(untailored)
    recipient_issue = domain_issue(trace, facts, recipient_emails, recipient_ids, aliases)
    return drafts, [
        *([result("disputed_fact", "fail", with_drafts("A source was flagged as wrong or outdated. Regenerate this draft.", disputed_ids))] if disputed_ids else []),
        *([result("linkedin_review", "fail", with_drafts("LinkedIn copy needs OpenAI approval", pending_notes))] if pending_notes else []),
        result("sourced_claims", "fail" if claim_errors else "pass",
               with_drafts("Follow-up needs a verified customer result and its case-study link", missing_case_ids) if missing_case_ids else
               with_drafts("Missing or unsupported claims", claim_errors) if claim_errors else "Claims mapped to verified sources"),
        result("verified_numbers", "fail" if number_errors else "pass",
               with_drafts("Unverified figures", number_errors) if number_errors else "Figures come from verified sources"),
        result("domain_match", "fail" if recipient_issue else "pass",
               recipient_issue or ("Recipient email domain matches the researched account"
                                   if recipient_emails else "Company domain verified")),
        result("role_status", "fail" if any(value not in {"confirmed", "rep-confirmed", "predicted"} for value in role)
               else "warn" if "predicted" in role else "pass", "Acknowledge any predicted roles before Send"),
        result("whatsapp_warm", "fail" if any(row["channel"] == "whatsapp"
               for row in drafts) else "pass",
               "WhatsApp outreach has been retired."),
        result("warm_path_checked", "pass" if trace["paths"]["warm_path_checked"] in {"found", "none_found", "public_only"} else "fail",
               "Warm-path research must be recorded"),
        result("swap_the_name", "fail" if duplicate_ids else "pass" if specificity else "warn",
               with_drafts("Another contact has the same message. Tailor the task and question to this recipient", duplicate_ids)
               if duplicate_ids else specificity or missing_specificity),
        result("length", "fail" if long_blurbs else "warn" if long else "pass",
               with_drafts("Forwardable blurb must be under 100 words", long_blurbs) if long_blurbs
               else with_drafts("Length limit exceeded", long) if long else "Within length limits"),
        result("hard_rules", "fail" if hard_errors or narrow_sponsor_ids or cadence_errors else "pass",
               cadence_errors[0] if cadence_errors else
               with_drafts("Ask the sponsor about business impact instead of a scoped pilot or ticket", narrow_sponsor_ids) if narrow_sponsor_ids else
               with_drafts("Active hard rule violated", hard_errors) if hard_errors else "Active hard rules satisfied"),
        result("sequence", "pass" if available and not waiting else "fail",
               with_drafts("Send the warm intro before later steps", waiting) if waiting
               else "Only open, unsent sequence steps can be sent"),
        result("route_current", "pass" if all(current_route(trace, row) for row in drafts) else "fail",
               "Warm drafts must use a current path; regenerate if routing changed"),
    ]


def write_dry_run(path, drafts, contacts):
    path.parent.mkdir(parents=True, exist_ok=True)
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(("contact", "channel", "subject", "body", "source_ids"))
    lines = ["# Dry-run outreach (nothing delivered)"]
    for row in drafts:
        contact = row.get("recipient") or contacts[row["contact"]]["name"]
        ids = ", ".join(row["facts_used"])
        writer.writerow([spreadsheet_cell(item) for item in (contact, row["channel"], row["subject"], row["text"], ids)])
        lines.extend(("", f"## {markdown(contact)} · {row['channel']}", f"**Subject:** {markdown(row['subject'])}",
                      "", markdown(row["text"]), "", f"**Source IDs:** {markdown(ids)}"))
    outputs = {format: path.with_suffix(f".{format}") for format in ("md", "csv")}
    outputs["md"].write_text("\n".join(lines) + "\n", encoding="utf-8")
    outputs["csv"].write_bytes(buffer.getvalue().encode("utf-8"))
    return {format: str(file) for format, file in outputs.items()}


def save_sequence(path, trace, send_mode, steps):
    path.write_text(yaml.safe_dump({"run_id": trace["run_id"], "send_mode": send_mode, "steps": steps},
                                   sort_keys=False, allow_unicode=True), encoding="utf-8")


def append_outcomes(path, outcomes):
    if not outcomes:
        return
    log = yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else []
    path.write_text(yaml.safe_dump(log + outcomes, sort_keys=False, allow_unicode=True), encoding="utf-8")


def outcome_entry(step, status, send_mode, *, approval_event=None):
    key = (step["id"], status) if approval_event is None else (step["id"], status, approval_event)
    return {"id": "o_" + stable_key(*key)[:12], "contact": step["contact"], "touch": step["touch"],
            "channel": step["channel"], "focus_signal": step["focus_signal"], "status": status, "send_mode": send_mode}


def outcome(trace, steps, contact, touch, status, reply_tag, send_mode):
    step = next((row for row in steps if (row["contact"], row["touch"]) == (contact, touch)), None)
    status = status.strip().casefold()
    tag = REPLY_TAGS.get(reply_tag.strip().casefold()) if reply_tag else None
    if step is None or status not in {"sent", "replied", "bounced"} or (status == "replied") != bool(tag):
        raise ValueError("Choose a known touch and a valid outcome; replies require a reply tag")
    if status == "sent" and step["kind"] == "forwardable" and step["status"] != "copy_ready":
        raise ValueError("This standalone forwardable step is retired")
    allowed = OPEN | {"copy_ready"} if status == "sent" else {"sent", "opened"}
    if step["status"] not in allowed:
        raise ValueError("That sequence step cannot transition to the requested outcome")
    if status == "sent" and awaits_warm_intro(step, steps):
        raise ValueError("Send the warm intro before later steps")
    step["status"] = status
    record = outcome_entry(step, status, send_mode)
    if status == "sent" and send_mode == "gmail_compose":
        step["send_mode"] = send_mode
        record["detail"] = "Gmail compose prepared. You send it in Gmail; the app can't confirm delivery."
    if tag:
        step["reply_tag"] = record["reply_tag"] = tag
        for other in steps:
            if other["contact"] == contact and other["status"] in OPEN | {"copy_ready"}:
                other["status"] = "stopped" if tag == "Unsubscribe" else "paused"
        if tag in {"Interested", "Wrong person"}:
            referral = min((row for row in trace["contacts"] if row["id"] != contact and row["centre"] != "connector"
                            and row["role_status"] in {"confirmed", "rep-confirmed"}),
                           key=lambda row: (row["rank"], row["id"]), default=None)
            if referral:
                record["suggested_referral"] = referral["id"]
    return record
