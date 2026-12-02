"""Replay the saved DBS research and outreach state in a fresh local run."""

import json

from .approval import save_sequence
from .config import ROOT, load_yaml
from .contacts import contact_record, hierarchy, name_key
from .report_people import include_reported_contacts
from .run import load_trace, save_trace, trace_path


def restore_verified_cio(trace):
    """Correct the saved DBS pilot's stale profile exclusion, including existing copies."""
    if trace.get("demo_fixture") != "dbs" or trace.get("source_run_id") != "r_040128_e232":
        return
    overview = trace["ai_overview"]
    name = "Eugene Huang"
    key = name_key(name)
    overview["excluded_profile_names"] = [
        person for person in overview.get("excluded_profile_names", []) if name_key(person) != key
    ]
    contacts = trace["contacts"]
    contact = next((row for row in contacts if name_key(row["name"]).removesuffix(" cio") == key), None)
    if contact is None:
        source = "https://www.dbs.com/Bod/gmc-eugene-huang"
        contact = contact_record(name, "Chief Information Officer", "confirmed",
                                 "Listed on the DBS Group Management Committee.", source,
                                 config=hierarchy(live=True))
        contact.update(rank=max((row["rank"] or 0 for row in contacts), default=0) + 1,
                       role_source=source, linkedin_url="https://www.linkedin.com/in/eugene-huang-4b88781a")
        contacts.append(contact)
    keys = overview.setdefault("key_contact_ids", [])
    if contact["id"] not in keys:
        keys.append(contact["id"])


def open_demo(trace):
    run_id = trace["run_id"]
    snapshot = json.loads((ROOT / "data/demos/dbs/trace.json").read_text(encoding="utf-8"))
    sequence = load_yaml("data/demos/dbs/sequence.yml")
    if snapshot["run_id"] != sequence["run_id"]:
        raise ValueError("The DBS demo sequence belongs to a different research run.")
    snapshot["source_run_id"] = snapshot["run_id"]
    snapshot.update(run_id=run_id, mode="offline", demo_fixture="dbs")
    snapshot["input"]["view"] = trace["input"]["view"]
    snapshot["ai_overview"]["sections"]["org"].append({
        "claim": "Sameer Gupta, formerly DBS Group Chief Analytics Officer, moved to Lloyds Banking Group as Chief Data and AI Officer in 2026.",
        "url": "https://www.lloydsbankinggroup.com/media/press-releases/2026/lloyds-banking-group/sameer-gupta-chief-data-ai-officer.html",
        "source_kind": "Lloyds Banking Group appointment announcement",
        "citations": ["https://www.linkedin.com/in/sameer-gupta-8782b7a/"],
    })
    include_reported_contacts(snapshot)
    profiles = load_yaml("data/demos/dbs/linkedin.yml")
    for contact in snapshot["contacts"]:
        if url := profiles.get(contact["name"]):
            contact.setdefault("linkedin_url", url)
    restore_verified_cio(snapshot)
    save_sequence(trace_path(run_id).with_name("sequence.yml"), snapshot, "dry_run", sequence["steps"])
    save_trace(snapshot)
    return run_id, load_trace(run_id)
