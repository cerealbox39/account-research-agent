"""Replay the saved DBS research and outreach state in a fresh local run."""

import json

from .approval import save_sequence
from .config import ROOT, load_yaml
from .report_people import include_reported_contacts
from .run import load_trace, save_trace, trace_path


def open_demo(trace):
    run_id = trace["run_id"]
    snapshot = json.loads((ROOT / "data/demos/dbs/trace.json").read_text(encoding="utf-8"))
    sequence = load_yaml("data/demos/dbs/sequence.yml")
    if snapshot["run_id"] != sequence["run_id"]:
        raise ValueError("The DBS demo sequence belongs to a different research run.")
    snapshot["source_run_id"] = snapshot["run_id"]
    snapshot.update(run_id=run_id, mode="offline", demo_fixture="dbs")
    snapshot["input"]["view"] = trace["input"]["view"]
    include_reported_contacts(snapshot)
    profiles = load_yaml("data/demos/dbs/linkedin.yml")
    for contact in snapshot["contacts"]:
        if url := profiles.get(contact["name"]):
            contact.setdefault("linkedin_url", url)
    save_sequence(trace_path(run_id).with_name("sequence.yml"), snapshot, "dry_run", sequence["steps"])
    save_trace(snapshot)
    return run_id, load_trace(run_id)
