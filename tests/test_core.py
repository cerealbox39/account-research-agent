import io
import sys
from functools import partial
from pathlib import Path

import pytest
import yaml

from agent import cli, core, feedback, run, sources


def test_public_search_and_start_run_reuse_the_offline_company_and_contact_core(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline contacted the network"))
    candidates = core.search_accounts("UOB", offline=True)
    assert candidates == [{
        "name": "UOB", "domain": "uob.com.sg", "url": "https://uob.com.sg/",
        "legal_name": "United Overseas Bank Limited", "abbreviation": "UOB",
        "display_name": "United Overseas Bank Limited (UOB)",
        "legal_name_url": "https://www.uob.com.sg/investor-relations/financial/index.html",
    }, {
        "name": "UOB", "domain": "uobgroup.com", "url": "https://uobgroup.com/",
        "legal_name": "United Overseas Bank Limited", "abbreviation": "UOB",
        "display_name": "United Overseas Bank Limited (UOB)",
        "legal_name_url": "https://www.uobgroup.com/investor-relations/financial/group-annual-reports.html",
    }]
    run_id, trace = core.start_run("UOB", domain=candidates[0]["domain"], offline=True, view="abm")
    assert trace == core.load_trace(run_id)
    assert trace["input"]["view"] == "abm"
    assert core.company_summary(trace)["display_name"] == candidates[0]["display_name"]
    assert trace["pipeline_status"]["company"] == trace["pipeline_status"]["contacts"] == "complete"
    assert len(core.contact_summary(trace)["missing_roles"]) == 3


@pytest.mark.parametrize(("query", "name", "domain"), [
    ("uob", "UOB", "uob.com.sg"),
    ("  uob  ", "UOB", "uob.com.sg"),
])
def test_offline_names_use_canonical_fixture_snapshots(tmp_path, monkeypatch, query, name, domain):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline contacted the network"))
    assert core.search_accounts(query, offline=True)[0]["domain"] == domain
    _, trace = core.start_run(query, offline=True)
    assert (trace["input"]["raw"], trace["input"]["name"], trace["input"]["domain"]) == (query, name, domain)
    assert trace["facts"] and trace["drafts"]


def test_offline_lookup_prefers_recorded_name_before_demo_alias(tmp_path, monkeypatch):
    domain = "different.example"
    site = f"https://{domain}/"
    snapshots = partial(sources.Snapshots, root=tmp_path)
    candidate = {"name": "uob", "domain": domain, "url": site}
    monkeypatch.setattr(core, "Snapshots", snapshots)
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: (
        200, {}, b'{"results":[{"title":"uob","url":"https://different.example/"}]}',
    ))
    monkeypatch.setenv("EXA_API_KEY", "test-only")
    exa = sources.Exa(snapshots(False), sources.Spend(1))
    exa.search("uob", category="company", count=5)
    exa.search(f"uob {domain}")
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline contacted the network"))

    def evidence(trace, *_):
        cached = sources.Exa(snapshots(True), sources.Spend(1))
        cached.search(f"{trace['input']['name']} {trace['input']['domain']}")

    for step in ("company", "contacts", "route", "drafts"):
        monkeypatch.setattr(core, f"research_{step}", lambda *a, **kw: None)
    monkeypatch.setattr(core, "research_evidence", evidence)
    assert core.search_accounts("uob", offline=True) == [candidate]
    _, trace = core.start_run("uob", domain=domain, offline=True)
    assert trace["input"]["name"] == "uob"
    assert trace["input"]["domain"] == domain
    assert trace["pipeline_status"]["evidence"] == "complete"


def test_cli_run_uses_shared_entry_point(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    calls = []

    def start(*args, **kwargs):
        calls.append((args, kwargs))
        return core.start_run(*args, **kwargs)

    monkeypatch.setattr(cli, "start_run", start)
    assert cli.main(["run", "UOB", "--offline", "--view", "sdr"]) == 0
    assert calls == [(("UOB",), {"offline": True, "view": "sdr", "domain": None, "max_spend": None})]


def test_cli_loop_replays_full_pipeline_without_network(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline contacted the network"))
    stdin = io.StringIO("c_james\n1\ny\ny\ny\n")
    monkeypatch.setattr(sys, "stdin", stdin)

    run_ids, traces = [], []
    for _ in range(2):
        assert cli.main(["loop", "UOB", "--offline"]) == 0
        output = capsys.readouterr().out
        run_id = output.splitlines()[0].removeprefix("run_id: ")
        assert "mode: offline  send_mode: dry_run" in output
        trace = run.load_trace(run_id)
        assert trace["mode"] == "offline"
        for step in ("company", "contacts", "evidence", "route", "drafts"):
            assert trace["pipeline_status"][step] == "complete"
        assert trace["drafts"] and core.load_sequence(run_id)
        assert not trace["approvals"] and not trace["outcomes"]
        run_ids.append(trace.pop("run_id"))
        traces.append(trace)

    assert run_ids[0] != run_ids[1]
    assert traces[0] == traces[1]
    assert stdin.tell() == 0


class TerminalInput(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture
def offline_loop(tmp_path, monkeypatch, capsys, warm_sequence):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline loop contacted the network"))

    def invoke(input_text):
        monkeypatch.setattr(sys, "stdin", TerminalInput(input_text))
        status = cli.main(["loop", "Sequence test", "--offline"])
        output = capsys.readouterr()
        run_id = output.out.splitlines()[0].removeprefix("run_id: ")
        return status, output, run.load_trace(run_id)

    return invoke


def test_interactive_offline_loop_dry_run_reply_and_pending_feedback(offline_loop, monkeypatch):
    monkeypatch.setattr(feedback, "model_json", lambda *args: {"candidates": [
        {"origin": "tag", "kind": "hard", "text": "Keep first emails under 80 words."},
    ]})
    script = "c_james\n1\ny\ny\ny\nreplied\nInterested\ntoo long\n\n"
    status, output, trace = offline_loop(script)

    assert status == 0 and not output.err
    assert "WARN role_status:" in output.out and "WARN swap_the_name:" in output.out
    approval, = trace["approvals"]
    assert approval["drafts"] == ["d_c_james_01"]
    assert approval["acknowledged_warnings"] == ["role_status", "swap_the_name"]
    assert approval["send_mode"] == "dry_run"
    assert all(value == "complete" for value in trace["pipeline_status"].values())

    run_id = trace["run_id"]
    log = yaml.safe_load(run.trace_path(run_id).with_name("sent-log.yml").read_text())
    assert [row["status"] for row in log] == ["sent", "replied"]
    assert log[1]["reply_tag"] == "Interested"
    assert sorted(log, key=lambda row: row["id"]) == trace["outcomes"]
    assert [row["status"] for row in core.load_sequence(run_id, contact_id="c_james")] == [
        "replied", "paused", "paused", "paused",
    ]
    export, = trace["exports"]
    assert set(export["formats"]) == {"csv", "md"}
    assert Path(export["formats"]["csv"]).is_file()
    assert "nothing delivered" in Path(export["formats"]["md"]).read_text()
    candidate, = trace["rule_candidates"]
    assert (candidate["status"], candidate["origin"]) == ("pending", "tag")
    event, = trace["feedback"]
    assert event["tags"] == ["too long"]
    assert core.list_rules(run_id=run_id)["version"] == trace["versions"]["rules"]

    repeat_status, _, repeat = offline_loop(script)
    assert repeat_status == 0
    assert repeat["rules_hash"] == trace["rules_hash"]
    assert repeat["drafts"] == trace["drafts"]


@pytest.mark.parametrize("answers", ["n\n", "y\ny\nn\n", "y\ny\n\n", "y\ny\n"],
                         ids=["decline-warning", "decline-approval", "blank-approval", "eof-at-approval"])
def test_interactive_loop_never_sends_without_explicit_approval(offline_loop, answers):
    status, output, trace = offline_loop("c_james\n1\n" + answers)

    assert status == 0 and not output.err
    assert "Acknowledge role_status?" in output.out
    assert not trace["approvals"] and not trace["outcomes"] and not trace["exports"]
    assert not run.trace_path(trace["run_id"]).with_name("sent-log.yml").exists()


def test_interactive_loop_hard_check_blocks_send(offline_loop):
    status, output, trace = offline_loop("c_linh\n3\ny\ny\ny\n")

    assert status == 1
    assert "FAIL sequence: Send the warm intro before later steps" in output.out
    assert "Dry-run send blocked by pre-send checks." in output.err
    assert "Approve dry-run send?" not in output.out
    assert not trace["approvals"] and not trace["outcomes"] and not trace["exports"]


def test_interactive_loop_reports_missing_offline_feedback_snapshot(offline_loop):
    status, output, trace = offline_loop("c_james\n1\ny\ny\ny\n\n\nUnrecorded feedback input for this CLI test.\n")

    assert status == 1
    assert "Missing offline snapshot for model:" in output.err
    assert trace["pipeline_status"]["send"] == "complete"
    assert not trace["feedback"] and not trace["rule_candidates"]


def test_settings_read_shared_config_and_reject_invalid_writes():
    order = core.load_panel_order()
    assert order == core.get_settings("rep_prefs")["panel_order"]
    assert core.get_settings("run")["send_mode"] == "dry_run"
    with pytest.raises(ValueError):
        core.save_panel_order(order[:-1])
    assert core.load_panel_order() == order
    with pytest.raises(FileNotFoundError):
        core.send("unimplemented")
