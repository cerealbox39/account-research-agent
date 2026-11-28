"""Run-history listing: core list_runs and the GET /api/runs endpoint."""
import json
import os
import time

import pytest
from fastapi.testclient import TestClient

from agent import core
from agent.run import scan_runs
from agent.web import create_app


def write_trace(root, run_id, *, mtime, name="Meridian Bank", domain="meridianbank.example", band="large",
                route="partner_or_warm_intro", evidence=3, contacts=5, drafts=4, mode="offline", view="ae"):
    run_dir = root / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    trace = {
        "run_id": run_id,
        "input": {"raw": name, "name": name, "domain": domain, "view": view},
        "mode": mode,
        "deal_size": {"band": band},
        "route": {"name": route},
        "evidence": [{"id": f"e_{n}"} for n in range(evidence)],
        "contacts": [{"id": f"c_{n}"} for n in range(contacts)],
        "drafts": [{"id": f"d_{n}"} for n in range(drafts)],
    }
    path = run_dir / "trace.json"
    path.write_text(json.dumps(trace), encoding="utf-8")
    os.utime(path, (mtime, mtime))
    return path


@pytest.fixture
def runs_root(monkeypatch, tmp_path):
    monkeypatch.setattr("agent.run.ROOT", tmp_path)
    return tmp_path


def test_scan_runs_newest_first_with_contract_fields(runs_root):
    write_trace(runs_root, "r_old", mtime=time.time() - 7200)
    write_trace(runs_root, "r_new", mtime=time.time() - 60, name="UOB", domain="uob.com.sg",
                band="medium", route="direct", evidence=2, contacts=3, drafts=6, view="sdr")
    rows = scan_runs()
    assert [row["run_id"] for row in rows] == ["r_new", "r_old"]
    row = rows[0]
    assert set(row) == {"run_id", "company", "domain", "mode", "view", "updated_at",
                        "deal_band", "route", "signal_count", "contact_count", "draft_count"}
    assert row["company"] == "UOB"
    assert row["domain"] == "uob.com.sg"
    assert row["mode"] == "offline"
    assert row["view"] == "sdr"
    assert row["updated_at"].endswith("Z")
    assert row["deal_band"] == "medium"
    assert row["route"] == "direct"
    assert row["signal_count"] == 2
    assert row["contact_count"] == 3
    assert row["draft_count"] == 6


def test_scan_runs_limit_caps_the_newest(runs_root):
    for index in range(4):
        write_trace(runs_root, f"r_{index}", mtime=time.time() - index * 100)
    assert len(scan_runs()) == 4
    rows = scan_runs(limit=2)
    assert [row["run_id"] for row in rows] == ["r_0", "r_1"]


def test_scan_runs_skips_unreadable_and_shapeless_traces(runs_root):
    write_trace(runs_root, "r_good", mtime=time.time())
    bad = runs_root / "runs" / "r_bad"
    bad.mkdir(parents=True)
    (bad / "trace.json").write_text("{not json", encoding="utf-8")
    shapeless = runs_root / "runs" / "r_shapeless"
    shapeless.mkdir(parents=True)
    (shapeless / "trace.json").write_text('{"no_run_id": true}', encoding="utf-8")
    (runs_root / "runs" / "r_empty").mkdir()
    assert [row["run_id"] for row in scan_runs()] == ["r_good"]


def test_scan_runs_defaults_for_older_traces(runs_root):
    run_dir = runs_root / "runs" / "r_legacy"
    run_dir.mkdir(parents=True)
    (run_dir / "trace.json").write_text(json.dumps({"run_id": "r_legacy", "input": {"raw": "Old Co"}}), encoding="utf-8")
    (row,) = scan_runs()
    assert row["company"] == "Old Co"
    assert row["domain"] is None
    assert row["mode"] == "live"
    assert row["view"] == "ae"
    assert row["deal_band"] == "unknown"
    assert row["route"] == "unrouted"
    assert row["signal_count"] == row["contact_count"] == row["draft_count"] == 0


def test_core_list_runs_validates_limit(runs_root):
    write_trace(runs_root, "r_one", mtime=time.time())
    assert len(core.list_runs()) == 1
    assert len(core.list_runs(limit=1)) == 1
    for bad in (0, -1, 1.5, "2"):
        with pytest.raises(ValueError, match="limit"):
            core.list_runs(limit=bad)


def test_get_api_runs_returns_history_rows(runs_root):
    write_trace(runs_root, "r_a", mtime=time.time() - 100)
    write_trace(runs_root, "r_b", mtime=time.time())
    client = TestClient(create_app(offline=True), base_url="http://localhost")
    response = client.get("/api/runs")
    assert response.status_code == 200
    rows = response.json()
    assert [row["run_id"] for row in rows] == ["r_b", "r_a"]
    assert rows[0]["company"] == "Meridian Bank"


def test_get_api_runs_limit_query_param(runs_root):
    for index in range(3):
        write_trace(runs_root, f"r_{index}", mtime=time.time() - index * 100)
    client = TestClient(create_app(offline=True), base_url="http://localhost")
    rows = client.get("/api/runs", params={"limit": 2}).json()
    assert len(rows) == 2
    assert rows[0]["run_id"] == "r_0"


def test_get_api_runs_does_not_conflict_with_run_detail(runs_root):
    write_trace(runs_root, "r_detail", mtime=time.time())
    client = TestClient(create_app(offline=True), base_url="http://localhost")
    assert client.get("/api/runs").status_code == 200
    # A missing run id still routes to the detail endpoint, not the list.
    assert client.get("/api/runs/r_missing").status_code == 404
