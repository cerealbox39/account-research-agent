"""Local CRM notes and deterministic comparison to confirmed public customers."""
import logging
import re
from urllib.parse import urlsplit

import yaml

from .config import ROOT, load_yaml
from .evidence_sources import iso_day
from .sources import host, public_url, scope, stable_key

CASE_LABEL = "example — verify before use"
MOCK_LABEL = "Mock fixture"
LOCAL_LABEL = "Local CRM"
LOG = logging.getLogger(__name__)
RELATIONSHIP_STATUSES = {"past_champion", "current_user", "replied"}
OFFICIAL_HOSTS = {"devin.ai", "cognition.com", "www.citigroup.com", "news.cognizant.com"}
OUTREACH_EXCLUDED_CUSTOMERS = {"crossmint", "exa"}
WORK = {
    "named_migration": "bounded_migration",
    "legacy_stack_hiring": "tech_debt",
    "dependency_maintenance": "tech_debt",
}
SECTORS = {
    "finance": r"bank(?:ing|s)?|fintech|financial (?:services|technology|platform)|insurance|payments",
    "technology": r"software|tech(?:nology)?|artificial intelligence",
    "retail": r"retail|e[- ]?commerce",
    "logistics": r"logistics|freight|shipping",
    "healthcare": r"health(?:care|tech)?|biotech|pharma(?:ceuticals)?",
    "automotive": r"automotive|automaker",
    "industrials": r"aerospace|industrials?|manufacturing",
    "legal": r"legal|law",
    "consumer": r"consumer goods|consumer hardware|consumer electronics",
    "professional services": r"professional services|consulting",
}


def _domain(trace):
    return (trace.get("input", {}).get("domain") or "").strip().casefold().rstrip(".").removeprefix("www.")


def _account(fixture, trace):
    accounts = fixture.get("accounts", {})
    if not isinstance(accounts, dict):
        raise ValueError("Expected a CRM accounts mapping")
    account = accounts.get(_domain(trace), {})
    if not isinstance(account, dict):
        raise ValueError("Expected an account mapping")
    return account


def _read_fixture(name):
    try:
        data = yaml.safe_load((ROOT / "data" / name).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (UnicodeError, yaml.YAMLError):
        raise ValueError(f"Cannot read data/{name}; check that it is readable YAML.") from None
    if data is not None and not isinstance(data, dict):
        raise ValueError(f"Expected a YAML mapping in data/{name}")
    return data or {}


def text_value(value):
    return value.strip() or None if isinstance(value, str) else None


def text_list(value):
    return [text for item in value if (text := text_value(item))] if isinstance(value, list) else []


def proprietary_context(trace):
    try:
        local = {} if trace.get("demo_fixture") else _account(_read_fixture("crm.local.yml"), trace)
    except (OSError, ValueError):
        LOG.warning("Ignoring data/crm.local.yml: check that it is readable and contains an accounts mapping.")
        local = {}
    fixture_account = _account(_read_fixture("crm.yml"), trace)
    account = {**fixture_account, **local}
    value = account.get("proprietary_info")
    notes = text_value(value)
    notes_label = LOCAL_LABEL if "proprietary_info" in local else MOCK_LABEL if "proprietary_info" in fixture_account else None
    relationships = []
    rows = account.get("relationships")
    fields = ("name", "role", "status", "owner")
    for row in rows if isinstance(rows, list) else ():
        if not isinstance(row, dict) or not all(isinstance(row.get(key), str) and row[key].strip() for key in fields):
            continue
        relationship = {key: row[key].strip() for key in fields}
        if relationship["status"] in RELATIONSHIP_STATUSES:
            relationship.update(
                flags=text_list(row.get("flags")),
                event_attendance=text_list(row.get("event_attendance")),
                trials=text_list(row.get("trials")),
                product_usage=text_value(row.get("product_usage")),
                rep_notes=text_list(row.get("rep_notes")),
                label=LOCAL_LABEL if "relationships" in local else MOCK_LABEL,
            )
            relationships.append(relationship)
    touches = []
    rows = account.get("prior_touches")
    for row in rows if isinstance(rows, list) else ():
        if not isinstance(row, dict) or not (day := iso_day(row.get("date"))):
            continue
        touch = {key: text_value(row.get(key)) for key in ("type", "owner", "what", "outcome")}
        if all(touch.values()):
            touches.append({
                **touch, "date": day.isoformat(), "contact": text_value(row.get("contact")),
                "label": LOCAL_LABEL if "prior_touches" in local else MOCK_LABEL,
            })
    touches.sort(key=lambda row: (-iso_day(row["date"]).toordinal(), row["type"], row["what"]))
    crm = {"label": "proprietary", "relationships": relationships, "prior_touches": touches}
    if ae := text_value(account.get("account_ae")):
        crm["account_ae"] = ae
    partner_contacts = []
    for row in account.get("partner_contacts") or []:
        if isinstance(row, dict) and all(text_value(row.get(key)) for key in ("company", "name", "role")):
            partner = {key: text_value(row.get(key)) for key in ("company", "name", "role", "given_name")}
            partner["id"] = "crm_partner_" + stable_key(partner["company"].casefold(), partner["name"].casefold())[:16]
            partner["deprioritised_reason"] = trace.get("crm_partner_priorities", {}).get(partner["id"])
            partner_contacts.append(partner)
    if partner_contacts:
        crm["partner_contacts"] = partner_contacts
        crm["partner_contacts_label"] = LOCAL_LABEL if "partner_contacts" in local else MOCK_LABEL
    if notes_label:
        crm["notes_label"] = notes_label
    return notes, crm


def official_customer_url(value):
    url = public_url(value)
    return url if url and urlsplit(url).scheme == "https" and host(url) in OFFICIAL_HOSTS else None


def match_customer(trace, cards, *, for_outreach=False):
    fixture = _read_fixture("crm.yml")
    customers = fixture.get("customers", ())
    profile = _account(fixture, trace).get("profile", {})
    if not public_url(profile.get("source")) or not iso_day(profile.get("event_date")):
        profile = {}

    sources = {row["id"]: row.get("url") for row in trace.get("sources", ())}
    details = {}
    for kind in ("industry", "hq"):
        rows = (row for row in trace.get("facts", ()) if row.get("id", "").startswith(f"f_{kind}_")
                and iso_day(row.get("event_date")) and public_url(sources.get(row.get("source")))
                and scope(sources[row["source"]], _domain(trace))
                and isinstance(row.get("value"), str))
        latest = max(rows, key=lambda row: (row["event_date"], row["id"]), default={})
        details[kind] = latest.get("value", "").casefold()
    industry = next((key for key, pattern in SECTORS.items() if re.search(rf"\b(?:{pattern})\b", details["industry"])),
                    None) if details["industry"] else profile.get("industry")
    regions = {customer.get("region") for customer in customers} - {None}
    region = next((key for key in sorted(regions) if re.search(rf"\b{re.escape(key)}\b", details["hq"])),
                  None) if details["hq"] else profile.get("region")
    work = {WORK[card["signal"]] for card in cards if card.get("signal") in WORK}
    account = trace.get("input", {}).get("name") or ""

    def name_key(name):
        return " ".join(re.findall(r"\w+", name.casefold()))

    best = None
    score = 0
    for customer in customers:
        url = official_customer_url(customer.get("source"))
        if (not url or (for_outreach and customer["name"].casefold() in OUTREACH_EXCLUDED_CUSTOMERS)
                or name_key(account) in {name_key(name) for name in [customer["name"], *customer.get("aliases", [])]}):
            continue
        same_industry = industry is not None and customer.get("industry") == industry
        same_region = region is not None and customer.get("region") == region
        same_work = customer.get("work") in work
        rank = 4 if same_industry and same_work else 3 if same_industry and same_region else 2 if same_work else int(same_industry)
        if rank > score:
            score = rank
            best = {
                **customer, "url": url, "label": CASE_LABEL, "strength": "strong" if rank >= 3 else "mid",
                "mock_why": customer.get("why"),
                "why": "Similarity based on " + " and ".join(
                    label for matched, label in ((same_industry, "industry"), (same_region, "region"), (same_work, "engineering work"))
                    if matched
                ) + "; not evidence of a relationship.",
                "same_work": same_work,
            }
    return best


def lookalike_summary(match):
    if not match:
        return None
    result = {key: match[key] for key in ("name", "url", "why", "label", "strength")}
    for key in ("mock_why", "work_summary", "impact", "deal_size"):
        result[key] = text_value(match.get(key))
    day = iso_day(match.get("work_date"))
    result["work_date"] = day.isoformat() if day else None
    result["status"] = match["status"] if match.get("status") in ("ongoing", "paused") else None
    result["mock_label"] = MOCK_LABEL if any(result[key] is not None for key in (
        "mock_why", "work_summary", "work_date", "impact", "deal_size", "status",
    )) else None
    return result


def champion_moved(claim, name):
    if not name or not re.search(rf"(?<!\w){re.escape(name)}(?!\w)", claim, re.I):
        return False
    for customer in _read_fixture("crm.yml").get("customers", ()):
        if not official_customer_url(customer.get("source")):
            continue
        previous = re.escape(customer["name"])
        if re.search(rf"\b(?:joins?|joined|moves?|moved)\b[^.!?]{{0,100}}\bfrom\s+{previous}(?!\w)", claim, re.I):
            return True
    return False


def ranked_customer_rows(trace, cards):
    """Verified customers ordered by relevance to the account, best first, with ranks."""
    fixture = _read_fixture("crm.yml")
    customers = fixture.get("customers", ())
    profile = _account(fixture, trace).get("profile", {})
    if not public_url(profile.get("source")) or not iso_day(profile.get("event_date")):
        profile = {}
    sources = {row["id"]: row.get("url") for row in trace.get("sources", ())}
    details = {}
    for kind in ("industry", "hq"):
        rows = (row for row in trace.get("facts", ()) if row.get("id", "").startswith(f"f_{kind}_")
                and iso_day(row.get("event_date")) and public_url(sources.get(row.get("source")))
                and scope(sources[row["source"]], _domain(trace))
                and isinstance(row.get("value"), str))
        latest = max(rows, key=lambda row: (row["event_date"], row["id"]), default={})
        details[kind] = latest.get("value", "").casefold()
    industry = next((key for key, pattern in SECTORS.items() if re.search(rf"\b(?:{pattern})\b", details["industry"])),
                    None) if details["industry"] else profile.get("industry")
    regions = {customer.get("region") for customer in customers} - {None}
    region = next((key for key in sorted(regions) if re.search(rf"\b{re.escape(key)}\b", details["hq"])),
                  None) if details["hq"] else profile.get("region")
    work = {WORK[card["signal"]] for card in cards if card and card.get("signal") in WORK}
    account = trace.get("input", {}).get("name") or ""

    def name_key(name):
        return " ".join(re.findall(r"\w+", name.casefold()))

    scored = []
    for customer in customers:
        url = official_customer_url(customer.get("source"))
        if (not url or customer["name"].casefold() in OUTREACH_EXCLUDED_CUSTOMERS
                or name_key(account) in {name_key(name) for name in [customer["name"], *customer.get("aliases", [])]}):
            continue
        same_industry = industry is not None and customer.get("industry") == industry
        same_region = region is not None and customer.get("region") == region
        same_work = customer.get("work") in work
        rank = (5 if same_industry and same_region and same_work else 4 if same_industry and same_region
                else 3 if same_industry and same_work else 2 if same_work else int(same_industry))
        scored.append((rank, customer))
    scored.sort(key=lambda row: (-row[0], row[1]["name"]))
    return scored


def ranked_customers(trace, cards):
    return [customer["name"] for _, customer in ranked_customer_rows(trace, cards)]


def migration_cases(trace):
    """Only hand-checked migration examples from dated public customer stories."""
    for _, customer in ranked_customer_rows(trace, [{"signal": "named_migration"}]):
        if (customer.get("work") == "bounded_migration" and text_value(customer.get("migration_case"))
                and iso_day(customer.get("event_date")) and customer["source"].startswith("https://devin.ai/customers/")):
            yield customer


def social_proof_line(trace, cards):
    """One plain sentence naming the two most relevant verified customers."""
    names = ranked_customers(trace, cards)
    if not names:
        return None
    if len(names) == 1:
        return f"{names[0]} already uses Devin. Would you be open to joining them?"
    return f"{names[0]} and {names[1]} already use Devin. Would you be open to joining them?"


def outreach_case_examples(trace, claim):
    """Prefer industry peers and use relevant engineering work to fill gaps."""
    return [row for row, _, _ in matching_customer_cases(trace, claim)]


def matching_customer_cases(trace, claim):
    from .company import account_display_name, sourced_industry
    from .contacts import name_key
    from .report_synthesis import work_matches

    work = work_matches(claim)
    if re.search(r"\b(?:production code|coding agents?|software.development)\b", claim, re.I):
        work.add("software delivery")
    industry = (sourced_industry(trace) or {}).get("value") or ""
    sector = next((key for key, pattern in SECTORS.items()
                   if re.search(rf"\b(?:{pattern})\b", industry, re.I)), None)
    intro = ((trace.get("ai_overview") or {}).get("sections") or {}).get("intro", [])
    domain = _domain(trace)
    company_rows = ((trace.get("business_report") or {}).get("sections") or {}).get("company", [])
    profile_url = (trace.get("ai_overview") or {}).get("imagine_url")
    identity = " ".join(row["claim"] for row in [*intro, *company_rows] if row.get("claim")
                        and (url := public_url(row.get("url")))
                        and ((domain and scope(url, domain)) or url.split("#")[0] == profile_url))
    bank = bool(re.search(r"\bbank(?:ing)?\b", industry + " " + account_display_name(trace), re.I)
                or re.search(r"\b(?:is (?:an? |the )(?:[\w-]+ ){0,3}bank|provides (?:retail|commercial) banking)\b", identity, re.I))
    why_now = (trace.get("report_summary") or {}).get("why_now") or []
    if not bank and sector in {None, "finance"}:
        bank = any(public_url(row.get("url")) and re.search(
            r"\b(?:core banking|retail banking|credit[- ]assessment tool|credit risk managers)\b",
            row.get("reason") or row.get("claim") or "", re.I) for row in why_now)
    if bank and not sector:
        sector = "finance"
    excluded = OUTREACH_EXCLUDED_CUSTOMERS | {
        name_key(trace["input"].get("name") or ""), name_key(account_display_name(trace)),
        name_key(_domain(trace).partition(".")[0]),
    }
    candidates = []
    for row in load_yaml("data/devin_case_studies.yml"):
        if (not row.get("outreach_work") or not official_customer_url(row.get("url"))
                or name_key(row["name"]) in excluded):
            continue
        same_sector = row["industry"] == sector
        shared_work = len(work.intersection(row["use_cases"]))
        if same_sector or shared_work:
            candidates.append((not same_sector, bank and row.get("subsector") != "banking", -shared_work, row["name"].casefold(), row))
    examples = {}
    for other_sector, _, negative_matches, _, row in sorted(candidates, key=lambda match: match[:4]):
        examples.setdefault(row["name"], (row, not other_sector, bool(negative_matches)))
        if len(examples) == 2:
            break
    return list(examples.values())


def customer_case_line(trace, cards):
    """Legacy second-email copy names relevant public clients without asserting results."""
    relevant = [customer for rank, customer in ranked_customer_rows(trace, cards) if rank >= 2]
    if not relevant:
        return None
    names = [row["name"] for row in relevant[:2]]
    if len(names) == 1:
        return f"Teams at {names[0]} already use Devin."
    return f"Teams at {names[0]} and {names[1]} already use Devin."
