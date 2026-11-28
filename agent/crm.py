"""Mock CRM fixture heuristics: ICP/lookalike context from data/crm-accounts.yml.

The fixture is a plain-file mock CRM export. Customer rows are allowed only
with a public verified source; prospect rows are never proof. Nothing here
invents relationships — matching is by work type, industry, and region only.
"""
import yaml

from .config import ROOT
from .evidence import ranked
from .sources import public_url

WORK_TYPE_BY_SIGNAL = {
    "named_migration": "bounded_migration",
    "legacy_stack_hiring": "tech_debt",
    "dependency_maintenance": "tech_debt",
}
REQUIRED_CUSTOMER_FIELDS = ("work_type", "verified")


def load_crm(*, root=ROOT):
    path = root / "data" / "crm-accounts.yml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    accounts = data.get("accounts") if isinstance(data, dict) else None
    if not isinstance(accounts, list):
        raise ValueError("data/crm-accounts.yml must hold an accounts list")
    for row in accounts:
        if not isinstance(row, dict) or not row.get("name") or row.get("relationship") not in ("customer", "prospect"):
            raise ValueError("Each CRM account needs a name and a customer|prospect relationship")
        notes = row.get("notes")
        if not isinstance(notes, list) or any(not isinstance(note, str) for note in notes):
            raise ValueError(f"CRM account {row.get('name')} needs a list of note strings")
        if row["relationship"] == "customer":
            missing = [field for field in REQUIRED_CUSTOMER_FIELDS if not row.get(field)]
            verified = row.get("verified") or {}
            if missing or not public_url(verified.get("url")) or not verified.get("checked"):
                raise ValueError(f"CRM customer {row['name']} needs a work_type and a public verified source with a checked date")
        elif row.get("verified"):
            raise ValueError(f"CRM prospect {row['name']} must not carry a customer verification")
    return accounts


def account_row(trace, accounts):
    domain = (trace["input"].get("domain") or "").casefold()
    name = (trace["input"].get("name") or "").casefold()
    for row in accounts:
        if domain and (row.get("domain") or "").casefold() == domain:
            return row
    for row in accounts:
        if name and row["name"].casefold() == name:
            return row
    return None


def work_types_for(cards):
    types = []
    for card in cards:
        work = WORK_TYPE_BY_SIGNAL.get(card["signal"])
        if work and work not in types:
            types.append(work)
    return types


def crm_lookalikes(cards, row, accounts):
    """Verified customer rows matching the run's work types, same industry/region first."""
    types = work_types_for(cards)
    if not types:
        return []
    industry = (row or {}).get("industry")
    region = (row or {}).get("region")
    matches = []
    for account in accounts:
        if account["relationship"] != "customer" or account["work_type"] not in types:
            continue
        same_industry = bool(industry) and account.get("industry") == industry
        same_region = bool(region) and account.get("region") == region
        matches.append({
            "name": account["name"],
            "work_type": account["work_type"],
            "industry": account.get("industry"),
            "region": account.get("region"),
            "url": account["verified"]["url"],
            "why": f"Verified Devin customer doing {account['work_type'].replace('_', ' ')} work.",
            "label": "example — verify before use",
            "same_industry": same_industry,
            "same_region": same_region,
        })
    matches.sort(key=lambda row: (not row["same_industry"], not row["same_region"], row["name"]))
    return matches


def crm_context(trace, *, root=ROOT):
    """CRM view-model for one run: the matched account row plus ranked lookalikes."""
    accounts = load_crm(root=root)
    row = account_row(trace, accounts)
    cards = [card for card in ranked(trace.get("evidence", []))]
    notes = list(row["notes"]) if row else []
    return {
        "account": None if not row else {
            "name": row["name"], "relationship": row["relationship"],
            "industry": row.get("industry"), "region": row.get("region"),
            "notes": notes,
        },
        "matched": row is not None,
        "lookalikes": crm_lookalikes(cards, row, accounts),
        "mock": True,
    }
