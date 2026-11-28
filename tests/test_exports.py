import csv
import io

import pytest

from agent import cli, core, run


def test_offline_exports_are_byte_stable_and_keep_source_and_event_date(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    first, _ = core.start_run("Meridian Bank", offline=True)
    monkeypatch.setenv("OPENAI_BASE_URL", "https://models.example/inference")
    monkeypatch.setenv("OPENAI_MODEL", "openai/gpt-4o-mini")
    second, _ = core.start_run("Meridian Bank", offline=True)
    url = "https://meridianbank.example/careers/core-cobol"
    markdown = core.export_run(first)
    assert markdown.encode() == core.export_run(second).encode()
    assert markdown.startswith("# Account research export\n")
    assert f"<{url}> · 2026-11-08" in markdown
    csv_text = core.export_run(first, format="csv")
    assert csv_text.encode() == core.export_run(second, format="csv").encode()
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    assert any(row["section"] == "Sourced facts" and row["source_url"] == url
               and row["event_date"] == "2026-11-08" and "COBOL" in row["value"] for row in rows)
    assert any(row["section"] == "Evidence" and row["field"] == "supporting claim" and row["source_url"] == url
               for row in rows)
    with pytest.raises(ValueError, match="Export format"):
        core.export_run(first, format="json")


def test_cli_writes_shared_exports_and_prints_markdown_without_clipboard(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(cli.shutil, "which", lambda _: None)
    run_id, _ = core.start_run("Meridian Bank", offline=True)
    out = tmp_path / "outbox" / run_id
    for format in ("md", "csv", "clipboard"):
        assert cli.main(["export", run_id, "--format", format]) == 0
        actual = "md" if format == "clipboard" else format
        content = core.export_run(run_id, format=actual)
        assert (out / f"export.{actual}").read_bytes() == content.encode("utf-8")
        output = capsys.readouterr().out
        assert output == content if format == "clipboard" else output.startswith("exported:")
