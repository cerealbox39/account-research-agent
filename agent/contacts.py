"""Deterministic buying centres, contact ranking, and rep actions."""
import re
from datetime import datetime, timezone

from .config import load_yaml
from .sources import profile_url, public_url, redact, stable_key

# Confirmed forms of address take precedence over guesses based on word order.
_CONFIRMED_GIVEN_NAMES = {"soh kian tiong": "Kian Tiong"}
_AMBIGUOUS_LEADING_SURNAMES = frozenset(
    "chan chang chen cheng cheung chia chin chong chou chow chua dai goh guo ho hu huang koh kwan "
    "lam lau lee leong li lim lin liu loh ng ong pang phua quek seah shee soh tan tang tay teo "
    "toh wang wee wong wu xu yang yeo zhang zhao zhou".split()
)


def greeting_name(recipient, given_name=None):
    name = " ".join((recipient or "").split())
    if given_name and given_name.strip():
        return given_name.strip()
    if name.casefold() in _CONFIRMED_GIVEN_NAMES:
        return _CONFIRMED_GIVEN_NAMES[name.casefold()]
    first = name.partition(" ")[0]
    # An unstructured multi-part name may contain more than one given name.
    return name if len(name.split()) > 2 or first.casefold() in _AMBIGUOUS_LEADING_SURNAMES else first


def incorrect_greeting(text, recipient, given_name=None):
    greeting = re.match(r"^\s*(?:Hi|Hello|Hey|Dear)\s+([^,.!:;\n—–]+?)(?:[,.!:;\n—–]| +-|$)", text, re.I)
    if not greeting or not recipient:
        return False
    allowed = {greeting_name(recipient, given_name).casefold(), recipient.strip().casefold()}
    return greeting[1].strip().casefold() not in allowed


CENTRES = {
    "executive_sponsor": "Executive sponsor",
    "engineering_platform": "Engineering / platform",
    "modernisation_programme": "Modernisation programme",
    "security_risk": "Security / risk (supporting)",
    "connector": "Connectors",
}
ROLE_STATUS_ORDER = {"rep-confirmed": 0, "confirmed": 1, "predicted": 2}
NEXT_LEVEL_ROLES = {"engineering_manager", "technology_deputy", "change_manager"}
SCOPED_ENGINEERING = re.compile(
    r"\bhead of engineering\s*(?:[,:(–—-]|\bfor\b)\s*(?:data|ai|growth|payments|platform|infrastructure)\b", re.I,
)


def hierarchy(*, live=False):
    config = load_yaml("config/contact_hierarchy.yml")
    if live:
        config["roles"] = [*config["live_roles"], *[role for role in config["roles"] if not role.get("live_only")]]
        config["group_policy"] = True
    return config


def title_role(title, config):
    return next((role for role in config["roles"] if re.search(role["pattern"], title, re.I)
                 and not (role.get("exclude_pattern") and re.search(role["exclude_pattern"], title, re.I))), None)


def clean_text(value):
    if not isinstance(value, str) or redact(value) != value or "[redacted]" in value.lower():
        return ""
    return " ".join(value.split())


def name_key(name):
    return " ".join(re.findall(r"\w+", name.casefold()))


def contact_record(name, title, status, reason, url=None, *, connector=False, contact_id=None, config, fallback_centre=None):
    name, title = clean_text(name), clean_text(title)
    if not name_key(name) or not title or status not in ROLE_STATUS_ORDER:
        return None
    role = title_role(title, config)
    if role is None and not connector and not fallback_centre:
        return None
    return {
        "id": contact_id or "c_" + stable_key(name_key(name))[:12],
        "name": name, "title": title, "role_status": status, "reason": redact(reason),
        "reports_to": None, "profile_url": profile_url(url), "rank": None,
        "centre": "connector" if connector else (role["centre"] if role else fallback_centre), "include_in_plan": False,
    }


def next_level_contact(row, config):
    role = title_role(row["title"], config) or {}
    return (row.get("contact_level") == "report" or role.get("id") in NEXT_LEVEL_ROLES
            or bool(SCOPED_ENGINEERING.search(row["title"])))


def contact_priority(row, config):
    role = title_role(row["title"], config) or {}
    role_id = role.get("id")
    if row["centre"] == "connector":
        return (4, config["connector_priority"])
    if row["centre"] == "security_risk":
        return (3, 90)
    if role_id in {"budget_owner", "technology_executive", "risk_sponsor", "group_technology_owner"} and not next_level_contact(row, config):
        return (0, role["priority"])
    if role_id in {"engineering_owner", "engineering_executive", "platform_lead", "developer_productivity"} and not next_level_contact(row, config):
        return (1, role["priority"])
    return (2, role.get("priority", 100))


def rank_contacts(contacts, config, *, select_defaults=False, manual_order=False, live=False):
    if live and config.get("live_roles") and not config.get("group_policy"):
        config = {**config, "roles": [*config["live_roles"], *[role for role in config["roles"] if not role.get("live_only")]]}
    by_name = {}
    for contact in sorted(contacts, key=lambda row: (ROLE_STATUS_ORDER[row["role_status"]], row["id"], row["reason"])):
        by_name.setdefault(name_key(contact["name"]), contact)

    def role_for(row):
        return title_role(row["title"], config)

    def priority(row):
        if live:
            return contact_priority(row, config)
        if row["centre"] == "connector":
            return config["connector_priority"]
        role = role_for(row)
        return role["priority"] if role else 100

    ranked = sorted(by_name.values(), key=lambda row: (
        priority(row), bool(live and not re.search(r"\bgroup\b", row["title"], re.I)),
        ROLE_STATUS_ORDER[row["role_status"]], row["id"],
    ))
    if manual_order:
        ranked.sort(key=lambda row: row["rank"] if row["rank"] is not None else float("inf"))
    by_role = {}
    selected = 0
    for rank, row in enumerate(ranked, 1):
        if role := role_for(row):
            by_role.setdefault(role["id"], []).append(row)
        row["rank"] = rank
        if select_defaults:
            row["include_in_plan"] = selected < config["default_selected"] and not (live and row["centre"] == "security_risk")
            selected += int(row["include_in_plan"])
    for row in ranked:
        role = role_for(row)
        row["reports_to"] = None
        if live:
            row.pop("possible_reports_to", None)
            proof = row.get("reporting_evidence") or {}
            target = name_key(proof.get("target", "")) if public_url(proof.get("url")) else ""
            exact = [parent["id"] for parent in ranked if parent["id"] != row["id"] and target
                     and target in {name_key(parent["name"]), name_key(parent["title"])}]
            if len(exact) == 1:
                row["reports_to"] = exact[0]
            elif not target:
                for parent in role["reports_to"] if role else []:
                    options = [candidate["id"] for candidate in by_role.get(parent, []) if candidate is not row
                               and not next_level_contact(candidate, config)]
                    if len(options) == 1:
                        row["possible_reports_to"] = options[0]
                        break
            continue
        for parent in role["reports_to"] if role else []:
            options = [candidate["id"] for candidate in by_role.get(parent, []) if candidate is not row]
            if options:
                if len(options) == 1:
                    row["reports_to"] = options[0]
                break
    return ranked


def ordered_contacts(trace, config, *, live):
    rows = trace["contacts"]
    if live:
        rows = [dict(row) for row in rows]
        for row in rows:
            if row.get("centre") != "connector" and (role := title_role(row["title"], config)):
                row["centre"] = role["centre"]
            row["potential_sponsor"] = contact_priority(row, config)[0] == 0
        # Recalculate the default order when opening older saved reports as well.
        rows = rank_contacts(rows, config, manual_order=trace.get("manual_contact_ranking", False), live=True)
        # The report's inferred org tree can identify a better fit than title hierarchy alone.
        for row in rows:
            if row.get("org_possible_reports_to") and not row.get("reports_to"):
                row["possible_reports_to"] = row["org_possible_reports_to"]
    else:
        rows = sorted(rows, key=lambda row: (row["rank"], row["id"]))
    return rows


def contact_summary(trace):
    live = trace.get("mode") == "live" or trace.get("group_contact_priority", False)
    config = hierarchy(live=live)
    rows = ordered_contacts(trace, config, live=live)
    groups = {label: [row for row in rows if row["centre"] == centre] for centre, label in CENTRES.items()}
    if reported := [row for row in rows if row["centre"] == "profile_reported"]:
        groups["Other reported contacts"] = reported
    roles = {role["id"] for row in rows if row["centre"] != "connector" and (role := title_role(row["title"], config))}
    missing = [gap["title"] for gap in config["missing"].values() if roles.isdisjoint(gap["roles"])]
    return {
        "buying_centres": groups, "missing_roles": missing,
        "direct_reports": {row["id"]: [child["id"] for child in rows if child["reports_to"] == row["id"]] for row in rows},
        **({"possible_reports": {row["id"]: [child["id"] for child in rows if child.get("possible_reports_to") == row["id"]]
                                 for row in rows},
            "next_level_contacts": [
                row["id"] for row in rows if row["centre"] not in {"connector", "security_risk"} and (
                    row.get("reports_to") or row.get("possible_reports_to")
                    or row["id"] in trace.get("ai_overview", {}).get("next_level_contact_ids", ())
                    or next_level_contact(row, config)
                )
            ]} if live else {}),
        "partner_evidence": trace.get("partner_evidence", []),
    }


def set_included(trace, contact_id, included):
    if not isinstance(included, bool):
        raise ValueError("Contact inclusion must be true or false")
    row = find_contact(trace, contact_id)
    row["include_in_plan"] = included
    if included:
        row.pop("deprioritised_reason", None)
        row.pop("deprioritised_at", None)
    return row


def deprioritise_contact(trace, contact_id, reason):
    if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 1000:
        raise ValueError("Enter a reason of 1–1000 characters")
    row = set_included(trace, contact_id, False)
    row["deprioritised_reason"] = redact(reason.strip())
    row["deprioritised_at"] = datetime.now(timezone.utc).isoformat()
    return row


def restore_contact(trace, contact_id):
    return set_included(trace, contact_id, True)


def rank_contact(trace, contact_id, rank):
    if type(rank) is not int or not 1 <= rank <= len(trace["contacts"]):
        raise ValueError("Choose an existing reach-out rank")
    row = find_contact(trace, contact_id)
    if trace.get("mode") == "live" and not trace.get("manual_contact_ranking"):
        for contact in ordered_contacts(trace, hierarchy(live=True), live=True):
            find_contact(trace, contact["id"])["rank"] = contact["rank"]
    if row["rank"] == rank:
        return row
    rows = sorted((other for other in trace["contacts"] if other["id"] != contact_id),
                  key=lambda other: (other["rank"], other["id"]))
    rows.insert(rank - 1, row)
    for position, contact in enumerate(rows, 1):
        contact["rank"] = position
    trace["contacts"] = rows
    trace["manual_contact_ranking"] = True
    return row


def verify_contact(trace, contact_id):
    row = find_contact(trace, contact_id)
    if row["role_status"] != "rep-confirmed":
        row["role_status"] = "rep-confirmed"
        row["reason"] = f"Role verified by rep. {row['reason']}"
        trace["contacts"] = rank_contacts(trace["contacts"], hierarchy(),
                                          live=trace.get("group_contact_priority", False),
                                          manual_order=trace.get("manual_contact_ranking", False))
    return row


def find_contact(trace, contact_id):
    for row in trace["contacts"]:
        if row["id"] == contact_id:
            return row
    raise ValueError(f"Unknown contact id: {contact_id}")


def add_contact(trace, name, title, url=None, *, connector=False):
    config = hierarchy(live=trace.get("group_contact_priority", False))
    row = contact_record(
        name, title, "predicted", "Rep-added role, not yet verified.", url, connector=connector, config=config,
    )
    if not row or (url and not row["profile_url"]):
        raise ValueError("Provide a name, a buying-centre title, and only an optional public profile URL")
    if any(name_key(row["name"]) == name_key(other["name"]) for other in trace["contacts"]):
        raise ValueError("A contact with that name is already on this run")
    row["rep_added"] = True
    trace["contacts"] = rank_contacts([*trace["contacts"], row], config,
                                      live=trace.get("group_contact_priority", False),
                                      manual_order=trace.get("manual_contact_ranking", False))
    return row
