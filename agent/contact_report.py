"""Read-only contact planning fields; CRM context stays out of the trace."""
from .approval import current_route
from .contacts import contact_summary as buying_centre_summary, name_key
from .crm import proprietary_context
from .drafts import read_sequence
from .run import trace_path

BUYER_ROLES = {
    "executive_sponsor": "economic_buyer",
    "modernisation_programme": "champion",
    "engineering_platform": "champion",
    "connector": "connector",
}
LIKELY_CARES = {
    "executive_sponsor": ("Business impact and delivery risk", "Cost and scope of a pilot"),
    "modernisation_programme": ("Migration milestones and dependencies", "Continuity during rollout"),
    "engineering_platform": ("Developer workflow and review effort", "Test coverage and platform reliability"),
    "security_risk": ("Security controls and auditability",),
}


def contact_channels(trace):
    channels = {}
    drafts = (row for row in trace.get("drafts", ()) if current_route(trace, row))
    for draft in sorted(drafts, key=lambda row: (row.get("collapsed", False), row["touch"], row["id"])):
        channel = draft["channel"]
        if draft.get("kind") == "intro_note" and draft.get("route") in {"warm_intro", "partner"}:
            channels.setdefault(("recipient", name_key(draft["recipient"])), channel)
            channel = "warm_intro" if draft["route"] == "warm_intro" else "partner_intro"
        channels.setdefault(("contact", draft["contact"]), channel)
    return channels


def connector_intros(trace):
    names = {row["id"]: row["name"] for row in trace.get("contacts", ())}
    statuses = {}
    if run_id := trace.get("run_id"):
        seq_file = trace_path(run_id).with_name("sequence.yml")
        if seq_file.is_file():
            statuses = {row["id"]: row["status"] for row in read_sequence(seq_file)}
    intros = {}
    drafts = (row for row in trace.get("drafts", ())
              if row.get("kind") == "intro_note" and current_route(trace, row))
    for draft in sorted(drafts, key=lambda row: (row.get("collapsed", False), row["touch"], row["id"])):
        key = name_key(draft.get("recipient", ""))
        if not key or key in intros:
            continue
        default_status = "draft" if draft.get("day", 0) == 0 else "scheduled"
        intros[key] = {
            "draft_id": draft["id"],
            "target_contact_id": draft["contact"],
            "target_name": names.get(draft["contact"]),
            "channel": draft["channel"],
            "status": statuses.get(draft["id"], default_status),
            "day": draft.get("day", 0),
            "touch": draft["touch"],
        }
    return intros


def contact_summary(trace):
    summary = buying_centre_summary(trace)
    _, crm = proprietary_context(trace)
    relationships = {name_key(row["name"]): row for row in reversed(crm["relationships"])}
    last_touches = {}
    for touch in crm["prior_touches"]:
        if touch["contact"]:
            last_touches.setdefault(name_key(touch["contact"]), touch)
    channels = contact_channels(trace)
    intros = connector_intros(trace)

    def enrich(row):
        key, centre = name_key(row["name"]), row["centre"]
        relationship = relationships.get(key, {})
        enriched = {
            **row,
            "reach_out_rank": row["rank"],
            "buyer_role": BUYER_ROLES.get(centre),
            "likely_cares": list(LIKELY_CARES.get(centre, ())),
            "relationship": relationship.get("status"),
            "relationship_label": relationship.get("label"),
            "last_touch": last_touches.get(key),
            "channel": channels.get(("recipient", key) if centre == "connector" else ("contact", row["id"])),
        }
        if centre == "connector":
            enriched["linked_intro"] = intros.get(key)
        return enriched

    return {**summary, "buying_centres": {
        centre: [enrich(row) for row in rows] for centre, rows in summary["buying_centres"].items()
    }}
