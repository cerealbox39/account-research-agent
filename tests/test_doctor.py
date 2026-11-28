"""`agent doctor` setup diagnosis."""
import os

from agent import cli
from agent.doctor import FAIL, PASS, WARN, diagnose


def test_doctor_passes_on_a_clean_checkout(capsys):
    assert cli.main(["doctor"]) == 0
    out = capsys.readouterr().out
    rows = {}
    for line in out.strip().splitlines():
        status, rest = line.split(" ", 1)
        label = rest.split(":", 1)[0]
        rows[label] = status.lower()
    assert rows["Python"] == PASS
    assert rows["Config files"] == PASS
    assert rows["Knowledge and rules"] == PASS
    assert rows["Offline snapshots"] == PASS
    assert rows["Web extras"] == PASS
    # No keys are set in the test environment: a warning, not a failure.
    assert rows["Provider keys"] == WARN
    assert "missing" not in out.split("Provider keys")[0]


def test_doctor_never_prints_key_values(monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-secret-value")
    monkeypatch.setenv("EXA_API_KEY", "exa-test-secret-value")
    assert cli.main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "sk-test-secret-value" not in out
    assert "exa-test-secret-value" not in out
    assert "OPENAI_API_KEY: env" in out


def test_doctor_warns_without_web_extras(monkeypatch):
    import builtins
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name in ("fastapi", "uvicorn"):
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    rows = {label: status for status, label, _ in diagnose()}
    assert rows["Web extras"] == WARN


def test_doctor_fails_when_snapshots_missing(monkeypatch, tmp_path):
    from agent import doctor
    monkeypatch.setattr(doctor, "ROOT", tmp_path)
    status, label, detail = doctor.check_snapshots()
    assert status == FAIL
    assert "offline replay cannot run" in detail


def test_doctor_fails_when_config_missing(monkeypatch, tmp_path):
    from agent import doctor
    monkeypatch.setattr(doctor, "ROOT", tmp_path)
    status, _, detail = doctor.check_configs()
    assert status == FAIL
    assert "config/run.yml missing" in detail


def test_diagnose_shape():
    rows = diagnose()
    assert len(rows) == 7
    for status, label, detail in rows:
        assert status in (PASS, WARN, FAIL)
        assert label and detail
