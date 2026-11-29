import csv
import io

import pytest

from agent import cli, core, exports, run


def test_offline_exports_are_byte_stable_and_keep_source_and_event_date(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    first, _ = core.start_run("UOB", offline=True)
    monkeypatch.setenv("OPENAI_BASE_URL", "https://models.example/inference")
    monkeypatch.setenv("OPENAI_MODEL", "openai/gpt-4o-mini")
    second, _ = core.start_run("UOB", offline=True)
    fact = core.evidence_summary(core.load_trace(first))["cards"][0]["sources"][0]
    url, event_date = fact["url"], fact["event_date"]
    markdown = core.export_run(first)
    assert markdown.encode() == core.export_run(second).encode()
    assert markdown.startswith("# Account research export\n")
    assert f"<{url}> · {event_date}" in markdown
    csv_text = core.export_run(first, format="csv")
    assert csv_text.encode() == core.export_run(second, format="csv").encode()
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    assert any(row["section"] == "Sourced facts" and row["source_url"] == url
               and row["event_date"] == event_date and "WebSphere" in row["value"] for row in rows)
    assert any(row["section"] == "Evidence" and row["field"] == "supporting claim" and row["source_url"] == url
               for row in rows)
    with pytest.raises(ValueError, match="Export format"):
        core.export_run(first, format="json")


def test_uob_exports_cite_undated_company_identity(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, trace = core.start_run("UOB", offline=True)
    details = core.company_summary(trace)["account_details"]
    markdown = core.export_run(run_id)
    rows = list(csv.DictReader(io.StringIO(core.export_run(run_id, format="csv"))))
    for key in ("industry", "hq_location"):
        detail = details[key]
        assert f"**claim (undated):** {detail['claim']} (<{detail['url']}> · undated)" in markdown
        assert any(row["field"] == "claim (undated)" and row["value"] == detail["claim"]
                   and row["source_url"] == detail["url"] and row["event_date"] == "undated" for row in rows)


def test_cli_writes_shared_exports_and_prints_markdown_without_clipboard(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(cli.shutil, "which", lambda _: None)
    run_id, _ = core.start_run("UOB", offline=True)
    out = tmp_path / "outbox" / run_id
    for format in ("md", "csv", "clipboard"):
        assert cli.main(["export", run_id, "--format", format]) == 0
        actual = "md" if format == "clipboard" else format
        content = core.export_run(run_id, format=actual)
        assert (out / f"export.{actual}").read_bytes() == content.encode("utf-8")
        output = capsys.readouterr().out
        assert output == content if format == "clipboard" else output.startswith("exported:")


def test_exports_put_rejected_saved_cards_in_context_not_ranked_evidence():
    url = "https://example.test/migration"
    trace = {
        "input": {"name": "Example"},
        "sources": [{"id": "report", "type": "annual_report", "url": url},
                    {"id": "clock", "type": "evidence_clock", "fetched_at": "2026-11-28"}],
        "facts": [{"id": "f_evidence_legacy", "source": "report", "claim": "Core ledger migration.",
                   "event_date": "2025-11-27"}],
        "evidence": [{"id": "e_named_migration", "signal": "named_migration", "facts": ["f_evidence_legacy"],
                      "score": 12, "tier": "top"}],
        "dropped_evidence": [],
    }
    rows = list(csv.DictReader(io.StringIO(exports.render_export(trace, "csv"))))
    assert not any(row["section"] == "Evidence" for row in rows)
    assert any(row["section"] == "Inactive evidence (context only)" and row["field"] == "claim (stale)"
               and row["source_url"] == url and row["event_date"] == "2025-11-27" for row in rows)
    markdown = exports.render_export(trace, "md")
    assert "## Evidence\n" not in markdown
    assert "## Inactive evidence (context only)" in markdown
