"""Chunk-01 tests: config parsing, trace write/reread with stable ordering."""
import json

from agent.config import load_run_config, load_routing_config, load_signals_config
from agent.run import start_trace, load_trace
from agent.trace import write_trace, read_trace, rules_hash


def test_run_config_two_mode_flags():
    cfg = load_run_config()
    assert cfg["mode"] in ("live", "offline")
    assert cfg["send_mode"] in ("dry_run", "live")
    # send defaults to dry run so reviewers deliver nothing
    assert cfg["send_mode"] == "dry_run"


def test_routing_config_is_labelled_placeholder():
    cfg = load_routing_config()
    assert "placeholder" in str(cfg.get("version", ""))


def test_signals_config_loads():
    cfg = load_signals_config()
    assert cfg is not None


def test_trace_write_reread_stable(tmp_path):
    trace = {
        "run_id": "r_test", "input": {"raw": "Meridian Bank"}, "mode": "offline",
        "versions": {}, "sources": [], "facts": [], "deal_size": {},
        "contacts": [{"id": "c2", "x": 1}, {"id": "c1", "x": 2}],
        "evidence": [], "dropped_evidence": [], "paths": {}, "route": {},
        "drafts": [], "checks": [], "approvals": [], "exports": [],
        "outcomes": [], "feedback": [], "rule_candidates": [], "totals": {},
    }
    path = tmp_path / "trace.json"
    write_trace(trace, path)
    back = read_trace(path)
    assert back["run_id"] == "r_test"
    # lists of dicts with ids are sorted by id for stable output
    assert [c["id"] for c in back["contacts"]] == ["c1", "c2"]
    # writing the same trace twice is byte-identical
    first = path.read_text()
    write_trace(trace, path)
    assert path.read_text() == first
    # rules_hash is stable and insensitive to input list order
    trace2 = dict(trace, contacts=list(reversed(trace["contacts"])))
    assert rules_hash(trace) == rules_hash(trace2)


def test_run_writes_full_shape_trace():
    run_id, trace = start_trace("Meridian Bank", offline=True)
    for key in ("run_id", "input", "mode", "versions", "sources", "facts",
                "deal_size", "contacts", "evidence", "dropped_evidence",
                "paths", "route", "drafts", "checks", "approvals", "exports",
                "outcomes", "feedback", "rule_candidates", "totals", "rules_hash"):
        assert key in trace, key
    assert trace["mode"] == "offline"
    assert trace["input"]["raw"] == "Meridian Bank"
    loaded = load_trace(run_id)
    assert loaded["run_id"] == run_id
    assert loaded["rules_hash"].startswith("sha256:")
