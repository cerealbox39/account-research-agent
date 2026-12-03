"""Buying-centre card checks, adapted from agent/imagine_leadership.py."""
import re
import unicodedata

ROLE_WORDS = re.compile(
    r"\b(?:employees?|workforce|committee|staff|teams?|managers|workers|officers|roles)\b",
    re.I,
)
TITLE_BAD = re.compile(
    r"^(?:leads|runs|oversees|manages)\b|https?:|www\.|\]\(|[;%!?]|\b(?:announced|retired|rolled out|had started)\b|"
    r"\b\w{2,}\.\s+\w|\.$",
    re.I,
)


def lint_person_card(row):
    """Return an error string, or None when the card is a name plus a title."""
    name = row.get("name") or ""
    if not isinstance(name, str):
        return "name"
    name = re.sub(r",\s*(?:(?:group |global )?(?:C[A-Z]{1,3}O|chief\b.*))$", "", name, flags=re.I).strip()
    words = name.split()
    if not 1 <= len(words) <= 8 or not all(_word_ok(word) for word in words) or ROLE_WORDS.search(name):
        return "name"
    title = row.get("title") or ""
    if not isinstance(title, str) or not title.strip() or len(title) > 120 or len(title.split()) > 16 or TITLE_BAD.search(title):
        return "title"
    return None


def _word_ok(word):
    if len(word) == 2 and word[0].isalpha() and word[1] == ".":
        return True
    return all(char.isalpha() or unicodedata.category(char).startswith("M") or char in "-’'" for char in word)


BUDGET_TITLE = re.compile(
    r"\b(?:chief (?:information|technology|engineering) officer|C(?:I|T)O|chief engineering officer)\b",
    re.I,
)
CHAMPION_TITLE = re.compile(
    r"\b(?:chief (?:\w+ )?(?:and )?transformation officer|transformation|head of (?:ai|artificial intelligence)|chief ai officer|"
    r"ai (?:centre|center) of excellence|head of innovation|digital transformation)\b",
    re.I,
)
BUCKETS = ("budget_owner", "champion", "direct_report", "other")


def bucket_for_title(title):
    """Brie, 3 Dec: budget owners are the CIO, CTO, or Chief Engineering Officer.
    Champions are roles such as a Chief Transformation Officer or Head of AI."""
    title = title or ""
    if BUDGET_TITLE.search(title):
        return "budget_owner"
    if CHAMPION_TITLE.search(title):
        return "champion"
    return None


def contact_list(people):
    """One list for Brie to pick from: budget owners, champions, then each one's direct reports, then others.

    Nothing is auto-picked. The order is the grouping Brie asked for, not a recommendation.
    """
    live = [row for row in people if not row.get("left_company")]
    leaders = [row for row in live if row.get("bucket") == "budget_owner"] + [row for row in live if row.get("bucket") == "champion"]
    out = []
    for row in leaders:
        out.append({"id": row["id"], "group": row["bucket"], "name": row.get("name"), "title": row.get("title"),
                    "status": row.get("role_status"), "reason": row.get("inference_reason") or row.get("why")})
    for row in leaders:
        for report in (r for r in live if r.get("bucket") == "direct_report" and r.get("reports_to") == row["id"]):
            out.append({"id": report["id"], "group": f"direct_report of {row['id']}", "name": report.get("name") or "name not found",
                        "title": report.get("title"), "status": report.get("report_status"), "reason": report.get("report_reason")})
    for row in (r for r in live if r.get("bucket") == "other"):
        out.append({"id": row["id"], "group": "other", "name": row.get("name"), "title": row.get("title"),
                    "status": row.get("role_status"), "reason": row.get("why")})
    return out


def lint_people(people, claims):
    errors = []
    by_id = {row["id"]: row for row in claims}
    person_by_id = {row["id"]: row for row in people}
    for person in people:
        if person.get("left_company"):
            errors.append(f"{person['id']} has left the company and cannot be an outreach recipient")
            continue
        bucket = person.get("bucket")
        if bucket not in BUCKETS:
            errors.append(f"{person['id']} needs bucket budget_owner, champion, direct_report, or other")
            continue
        guessed = bucket_for_title(person.get("title"))
        if bucket in {"budget_owner", "champion"} and guessed != bucket and not person.get("bucket_reason"):
            errors.append(f"{person['id']} is listed as {bucket} but the title does not match; add bucket_reason")
        if bucket == "other" and guessed and not person.get("bucket_reason"):
            errors.append(f"{person['id']} has a {guessed} title; list it as {guessed} or add bucket_reason")
        if bucket in {"budget_owner", "champion"}:
            has_reports = any(r.get("bucket") == "direct_report" and r.get("reports_to") == person["id"] for r in people)
            if not has_reports and not (person.get("direct_reports_gap") or "").strip():
                errors.append(f"{person['id']} needs likely direct reports or a direct_reports_gap note")
        if bucket == "direct_report":
            parent = person_by_id.get(person.get("reports_to"))
            if not parent or parent.get("bucket") not in {"budget_owner", "champion"}:
                errors.append(f"{person['id']} reports_to must name a listed budget owner or champion")
            status = person.get("report_status")
            if status not in {"confirmed", "predicted"}:
                errors.append(f"{person['id']} needs report_status confirmed or predicted")
            if not (person.get("report_reason") or "").strip():
                errors.append(f"{person['id']} needs report_reason")
            if status == "confirmed":
                fact = by_id.get(person.get("reports_to_fact_id"))
                if not fact or fact.get("inference") or not str(fact.get("url") or "").startswith("https://"):
                    errors.append(f"{person['id']} confirmed reporting line needs a sourced, non-inference fact")
            if not person.get("name"):
                if person.get("name_status") != "not_found" or not (person.get("title") or "").strip():
                    errors.append(f"{person['id']} has no name: set name_status not_found and keep the predicted title")
                if re.search(r"@", str(person)) or re.search(r"\bphone\b", str(person), re.I):
                    errors.append(f"{person['id']} must not carry an email address or phone number")
                continue
            if lint_person_card(person):
                errors.append(f"{person['id']} is not a usable name and title card")
            if re.search(r"@", str(person)) or re.search(r"\bphone\b", str(person), re.I):
                errors.append(f"{person['id']} must not carry an email address or phone number")
            continue
        if lint_person_card(person):
            errors.append(f"{person['id']} is not a usable name and title card")
        status = person.get("role_status")
        if status not in {"confirmed", "rep-confirmed", "inferred", "predicted"}:
            errors.append(f"{person['id']} needs role_status confirmed, rep-confirmed, inferred, or predicted")
        if status in {"confirmed", "rep-confirmed"}:
            fact = by_id.get(person.get("remit_fact_id"))
            if not fact or fact.get("inference") or not str(fact.get("url") or "").startswith("https://"):
                errors.append(f"{person['id']} confirmed remit needs a sourced, non-inference fact")
        if status in {"inferred", "predicted"} and not person.get("inference_reason"):
            errors.append(f"{person['id']} inferred ownership needs an inference_reason")
        if person.get("budget") not in {None, "not_verified", "verified"}:
            errors.append(f"{person['id']} budget must be verified, not_verified, or omitted")
        if person.get("budget") == "verified" and not person.get("budget_fact_id"):
            errors.append(f"{person['id']} verified budget needs a fact")
        if re.search(r"@", str(person)) or re.search(r"\bphone\b", str(person), re.I):
            errors.append(f"{person['id']} must not carry an email address or phone number")
    return errors
