"""Materialize the bundled DBS scenario into an independent editable offline run."""

from .account_names import selected_identity
from .approval import outcome_entry, save_sequence
from .config import load_yaml
from .drafts import read_sequence, write_sequence
from .outreach_guide import TOUCHES
from .run import load_trace, save_trace, trace_path


def open_demo(trace, candidate):
    trace.update(load_yaml("data/demos/dbs.yml"))
    trace["input"].update(name=candidate["name"], domain=candidate["domain"], domain_source="resolved", candidates=[candidate])
    trace["company_identity"] = selected_identity(candidate["name"], candidate["domain"])
    run_id = trace["run_id"]
    path = trace_path(run_id).with_name("sequence.yml")
    if trace["input"]["view"] != "abm":
        copies = load_yaml("data/demos/dbs-drafts.yml")
        for contact in trace["contacts"]:
            copy = copies[contact["id"]]
            for touch, ((day, channel, kind, _), message) in enumerate(zip(TOUCHES, copy["messages"], strict=True), 1):
                original = {"subject": copy["subject"] if channel == "email" else "", "text": message.strip(), "facts_used": []}
                trace["drafts"].append({
                    **original, "original": original, "edit_diff": None, "word_count": len(message.split()),
                    "id": f"d_{contact['id']}_{touch:02}", "contact": contact["id"], "recipient": contact["name"],
                    "given_name": contact["given_name"], "touch": touch, "day": day, "kind": kind, "channel": channel,
                    "route": "direct", "label": "PRIMARY", "collapsed": False, "focus_signal": None,
                    "icp_badge": "mid", "icp_branch": "light_touch_opener", "signal_strength": "weak",
                    "signal_strength_label": "Demo scenario", "outreach_angle": "generic_opener", "offer": "",
                })
        # Morgan replied to the sample follow-up. Jamie's sequence is ready for the rep to try.
        sent = next(row for row in trace["drafts"] if row["contact"] == "c_demo_morgan" and row["touch"] == 1)
        trace["outcomes"] = [outcome_entry(sent, "sent", "dry_run"),
                             {**outcome_entry(sent, "replied", "dry_run"), "reply_tag": "Interested",
                              "text": "Could you show what happens when an older client receives the new payment status?"}]
    write_sequence(path, trace, "dry_run")
    if trace["outcomes"]:
        steps = read_sequence(path)
        next(row for row in steps if row["id"] == sent["id"])["status"] = "replied"
        save_sequence(path, trace, "dry_run", steps)
    save_trace(trace)
    return run_id, load_trace(run_id)
