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


def lint_people(people, claims):
    errors = []
    by_id = {row["id"]: row for row in claims}
    for person in people:
        if person.get("left_company"):
            errors.append(f"{person['id']} has left the company and cannot be an outreach recipient")
            continue
        if lint_person_card(person):
            errors.append(f"{person['id']} is not a usable name and title card")
        status = person.get("role_status")
        if status not in {"confirmed", "rep-confirmed", "inferred"}:
            errors.append(f"{person['id']} needs role_status confirmed, rep-confirmed, or inferred")
        if status in {"confirmed", "rep-confirmed"}:
            fact = by_id.get(person.get("remit_fact_id"))
            if not fact or fact.get("inference") or not str(fact.get("url") or "").startswith("https://"):
                errors.append(f"{person['id']} confirmed remit needs a sourced, non-inference fact")
        if status == "inferred" and not person.get("inference_reason"):
            errors.append(f"{person['id']} inferred ownership needs an inference_reason")
        if person.get("budget") not in {None, "not_verified", "verified"}:
            errors.append(f"{person['id']} budget must be verified, not_verified, or omitted")
        if person.get("budget") == "verified" and not person.get("budget_fact_id"):
            errors.append(f"{person['id']} verified budget needs a fact")
        if re.search(r"@", str(person)) or re.search(r"\bphone\b", str(person), re.I):
            errors.append(f"{person['id']} must not carry an email address or phone number")
    return errors
