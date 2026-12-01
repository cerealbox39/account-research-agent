"""Deterministic buying centres, contact ranking, and rep actions."""
import re
from datetime import datetime, timezone

from .config import load_yaml
from .sources import profile_url, public_url, redact, stable_key

CENTRES = {
    "executive_sponsor": "Executive sponsor",
    "engineering_platform": "Engineering / platform",
    "modernisation_programme": "Modernisation programme",
    "security_risk": "Security / risk (supporting)",
    "connector": "Connectors",
}
ROLE_STATUS_ORDER = {"rep-confirmed": 0, "confirmed": 1, "predicted": 2}
NEXT_LEVEL_ROLES = {"engineering_manager", "technology_deputy", "change_manager"}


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


def contact_record(name, title, status, reason, url=None, *, connector=False, contact_id=None, config):
    name, title = clean_text(name), clean_text(title)
    if not name_key(name) or not title or status not in ROLE_STATUS_ORDER:
        return None
    role = title_role(title, config)
    if role is None and not connector:
        return None
    return {
        "id": contact_id or "c_" + stable_key(name_key(name))[:12],
        "name": name, "title": title, "role_status": status, "reason": redact(reason),
        "reports_to": None, "profile_url": profile_url(url), "rank": None,
        "centre": "connector" if connector else role["centre"], "include_in_plan": False,
    }


def rank_contacts(contacts, config, *, select_defaults=False, manual_order=False, live=False):
    if live and config.get("live_roles") and not config.get("group_policy"):
        config = {**config, "roles": [*config["live_roles"], *[role for role in config["roles"] if not role.get("live_only")]]}
    by_name = {}
    for contact in sorted(contacts, key=lambda row: (ROLE_STATUS_ORDER[row["role_status"]], row["id"], row["reason"])):
        by_name.setdefault(name_key(contact["name"]), contact)

    def role_for(row):
        return title_role(row["title"], config)

    def priority(row):
        if row["centre"] == "connector":
            return config["connector_priority"]
        role = role_for(row)
        if live and row["centre"] == "security_risk":
            return 90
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
            by_role.setdefault(role["id"], []).append(row["id"])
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
                    options = [candidate for candidate in by_role.get(parent, []) if candidate != row["id"]]
                    if len(options) == 1:
                        row["possible_reports_to"] = options[0]
                        break
            continue
        for parent in role["reports_to"] if role else []:
            options = [contact_id for contact_id in by_role.get(parent, []) if contact_id != row["id"]]
            if options:
                if len(options) == 1:
                    row["reports_to"] = options[0]
                break
    return ranked


def contact_summary(trace):
    config = hierarchy(live=trace.get("group_contact_priority", False))
    rows = sorted(trace["contacts"], key=lambda row: (row["rank"], row["id"]))
    groups = {label: [row for row in rows if row["centre"] == centre] for centre, label in CENTRES.items()}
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
                    or (title_role(row["title"], config) or {}).get("id") in NEXT_LEVEL_ROLES
                )
            ]} if trace.get("group_contact_priority") else {}),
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
    trace["contacts"] = rank_contacts([*trace["contacts"], row], config,
                                      live=trace.get("group_contact_priority", False),
                                      manual_order=trace.get("manual_contact_ranking", False))
    return row
