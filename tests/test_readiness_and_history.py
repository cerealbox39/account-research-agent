import os
import shutil

from fastapi.testclient import TestClient

import agent.config
from agent import cli, core, run
from agent.config import ROOT
from agent.web import create_app


def test_doctor_status_only_and_optional_web(monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", "do-not-print-secret")
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    monkeypatch.setattr(cli, "key_status", lambda: {
        "GEMINI_API_KEY": {"present": True, "source": "env"},
        "EXA_API_KEY": {"present": False, "source": "missing"},
    })

    def missing(*args):
        raise ImportError

    monkeypatch.setattr(cli, "import_module", missing)
    assert cli.main(["doctor"]) == 0
    output = capsys.readouterr().out
    assert "do-not-print-secret" not in output
    assert "GEMINI_API_KEY: environment" in output
    assert "Config files: all 8 parse and load." in output
    assert "Offline fixture for DBS: found" in output
    assert "optional dependencies missing" in output
    assert "Live research: set" in output
    assert "Offline replay: ready" in output


def test_doctor_missing_fixtures(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    assert cli.main(["doctor"]) == 1
    output = capsys.readouterr().out
    assert "Offline fixture for DBS: missing" in output
    assert "Offline replay: not ready" in output


def test_doctor_broken_config_file_fails(tmp_path, monkeypatch, capsys):
    target = tmp_path / "config"
    shutil.copytree(ROOT / "config", target)
    (target / "drafts.yml").write_text("{ not yaml", encoding="utf-8")
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    assert cli.main(["doctor"]) == 1
    output = capsys.readouterr().out
    assert "Config files: config/drafts.yml is not readable YAML." in output
    assert "parse and load" not in output


def test_doctor_invalid_run_config_fails(tmp_path, monkeypatch, capsys):
    target = tmp_path / "config"
    shutil.copytree(ROOT / "config", target)
    run_yml = (target / "run.yml").read_text(encoding="utf-8")
    (target / "run.yml").write_text(run_yml.replace("dry_run", "send_everything"), encoding="utf-8")
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(agent.config, "ROOT", tmp_path)
    assert cli.main(["doctor"]) == 1
    output = capsys.readouterr().out
    assert "Config files: config/run.yml is invalid" in output


def test_doctor_negative_max_spend_fails(tmp_path, monkeypatch, capsys):
    target = tmp_path / "config"
    shutil.copytree(ROOT / "config", target)
    run_yml = (target / "run.yml").read_text(encoding="utf-8")
    (target / "run.yml").write_text(run_yml.replace("max_spend: 5.00", "max_spend: -1"), encoding="utf-8")
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(agent.config, "ROOT", tmp_path)
    assert cli.main(["doctor"]) == 1
    output = capsys.readouterr().out
    assert "Config files: config/run.yml is invalid" in output
    assert "max_spend" in output


def test_doctor_impossible_yaml_date_names_file(tmp_path, monkeypatch, capsys):
    target = tmp_path / "config"
    shutil.copytree(ROOT / "config", target)
    partners = (target / "partners.yml").read_text(encoding="utf-8")
    (target / "partners.yml").write_text(partners + "\nimpossible: 2026-02-30\n", encoding="utf-8")
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(agent.config, "ROOT", tmp_path)
    assert cli.main(["doctor"]) == 1
    output = capsys.readouterr().out
    assert "Config files: config/partners.yml is not readable YAML." in output


def test_load_run_config_spend_cap_validation(monkeypatch):
    valid = {"mode": "live", "send_mode": "dry_run", "max_spend": 5.0}

    def load_with(cap):
        monkeypatch.setattr(agent.config, "load_yaml", lambda relpath: dict(valid, max_spend=cap))
        return agent.config.load_run_config()

    assert load_with(0)["max_spend"] == 0
    assert load_with(2.5)["max_spend"] == 2.5
    for bad_cap in (-1, -0.01, float("nan"), float("inf"), "5", True, None):
        try:
            load_with(bad_cap)
        except ValueError as exc:
            assert "max_spend" in str(exc)
        else:
            raise AssertionError(f"{bad_cap!r} should be rejected")


def test_run_history_contract_and_limits(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    assert core.list_runs() == []
    for run_id, timestamp in (("first", 10), ("second", 20)):
        run.save_trace({
            "run_id": run_id, "input": {"name": "UOB", "domain": "uob.com.sg", "view": "ae"},
            "mode": "offline", "route": {"name": "direct"}, "deal_size": {"band": "small"},
            "evidence": [{}], "contacts": [{}, {}], "drafts": [{}, {}, {}],
        })
        os.utime(run.trace_path(run_id), (timestamp, timestamp))
    bad = run.trace_path("broken")
    bad.parent.mkdir()
    bad.write_text("{")
    linked = run.trace_path("linked")
    linked.parent.mkdir()
    linked.symlink_to(run.trace_path("second"))
    rows = core.list_runs()
    assert [row["run_id"] for row in rows] == ["second", "first"]
    assert rows[0] == {
        "run_id": "second", "company": "UOB", "domain": "uob.com.sg", "mode": "offline", "view": "ae",
        "updated_at": "1970-01-01T00:00:20Z", "deal_band": "small", "route": "direct",
        "signal_count": 1, "contact_count": 2, "draft_count": 3,
    }
    client = TestClient(create_app(offline=True), base_url="http://localhost")
    assert client.get("/api/runs").json() == rows
    assert client.get("/api/runs?limit=1").json() == rows[:1]
    assert client.get("/api/runs?limit=0").json() == []
    assert client.get("/api/runs?limit=-1").status_code == 422


def test_clear_history_persists_and_keeps_reports_and_future_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    trace = {"run_id": "old", "input": {"name": "Acme", "domain": "acme.example"}}
    run.save_trace(trace)
    original = run.load_trace("old")
    client = TestClient(create_app(offline=True), base_url="http://localhost")
    assert client.post("/api/history/clear", json={"run_ids": ["old"]}).status_code == 200
    run.save_trace({**trace, "run_id": "new"})
    rows = {r["run_id"]: r for r in client.get("/api/runs").json()}
    assert rows["old"]["history_cleared"]
    assert not rows["new"].get("history_cleared")
    assert run.load_trace("old") == original
