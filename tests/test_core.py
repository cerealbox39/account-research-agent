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


def test_live_run_preserves_report_after_draft_provider_outage_and_can_retry(tmp_path, monkeypatch):
    from agent import model
    from fastapi.testclient import TestClient
    from agent.web import create_app

    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-only")
    monkeypatch.setattr(model.time, "sleep", lambda _: None)
    responses = iter([
        {"reason": "HTTP 503"}, {"reason": "HTTP 503"},
        {"data": {"choices": [{"message": {"content": "{}"}}],
                  "usage": {"prompt_tokens": 1, "completion_tokens": 1}}},
    ])
    monkeypatch.setattr(model, "json_request", lambda *args, **kwargs: next(responses))
    for step in ("company", "evidence", "route"):
        monkeypatch.setattr(core, f"research_{step}", lambda *args: None)
    contact = {"id": "c_dbs", "name": "Dana Example", "title": "Chief Information Officer", "rank": 1,
               "centre": "executive_sponsor", "reports_to": None, "include_in_plan": True}
    monkeypatch.setattr(core, "research_contacts", lambda trace, *args: trace["contacts"].append(contact))
    draft_requests = []

    def drafts(trace, config, *args, **kwargs):
        draft_requests.append((kwargs.get("contact_id"), kwargs.get("include_linkedin")))
        model.model_json(sources.Snapshots(False, tmp_path), sources.Spend(1),
                         model.DEFAULT_MODEL, "draft test", {})
        return []

    snapshot = {"imagine_url": "https://imagine.ai/research/dbs", "sections": {},
                "snapshot_metrics": [{"label": "Employees", "value": "39,892 FTE"}]}
    monkeypatch.setattr(core, "research_drafts", drafts)
    monkeypatch.setattr(core, "research_report_sections", lambda trace, **kwargs: trace.update(ai_overview=snapshot))

    with TestClient(create_app(), base_url="http://localhost") as client:
        response = client.post("/api/runs", json={"company": "DBS", "domain": "dbs.com"})
        assert response.status_code == 200, response.text
        view = response.json()
        run_id = view["trace"]["run_id"]
        assert view["trace"]["pipeline_status"]["drafts"] == "pending"
        assert draft_requests == []
        assert view["ai_overview"] == {**snapshot, "key_contact_ids": ["c_dbs"], "next_level_contact_ids": []}
        assert view["sequence"] == []
        url = f"/api/runs/{run_id}/regenerate"
        assert client.post(url, json={"data": {}}).status_code == 400
        data = {"data": {"contact_id": "c_dbs", "only_if_missing": True}}
        failure = client.post(url, json=data)
        assert failure.status_code == 502
        assert "HTTP 503" in failure.json()["detail"]
        assert core.load_trace(run_id)["ai_overview"] == snapshot
        response = client.post(url, json=data)
        assert response.status_code == 200
        assert draft_requests == [("c_dbs", True), ("c_dbs", True)]
        assert core.load_trace(run_id)["pipeline_status"]["drafts"] == "complete"
        assert core.load_trace(run_id)["ai_overview"] == snapshot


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
    script = "c_james\n1\ny\ny\nreplied\nInterested\ntoo long\n\n"
    status, output, trace = offline_loop(script)

    assert status == 0 and not output.err
    assert "WARN role_status:" in output.out and "PASS swap_the_name:" in output.out
    approval, = trace["approvals"]
    assert approval["drafts"] == ["d_c_james_01"]
    assert approval["acknowledged_warnings"] == ["role_status"]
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


@pytest.mark.parametrize("answers", ["n\n", "y\nn\n", "y\n\n", "y\n"],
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
    status, output, trace = offline_loop("c_james\n1\ny\ny\n\n\nUnrecorded feedback input for this CLI test.\n")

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


@pytest.mark.parametrize("reply", [{"reason": "HTTP 429"}, {
    "data": {"choices": [{"message": {"content": '{"cut":'}, "finish_reason": "stop"}],
             "usage": {"prompt_tokens": 5, "completion_tokens": 5}},
}])
def test_company_model_failure_keeps_source_report_and_snapshot(tmp_path, monkeypatch, reply):
    from agent import company, model, research_overview as report
    from fastapi.testclient import TestClient
    from agent.web import create_app

    monkeypatch.setattr(run, "ROOT", tmp_path)
    for key in ("TAVILY_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.setenv(key, "test-only")
    monkeypatch.setattr(model, "_live_keys", lambda *names: dict.fromkeys(names))
    attempts = []
    monkeypatch.setattr(model, "json_request", lambda *a, **k: (attempts.append(1) or reply))
    monkeypatch.setattr(report, "free_json", lambda *a, **k: pytest.fail("Retried model during the same run"))
    def retrieve_only(trace, *args):
        assert trace.get("research_model_unavailable")
        return {}, ""

    monkeypatch.setattr(report, "run_tavily", retrieve_only)
    monkeypatch.setattr(report, "current_devin_product", lambda *a: [])
    monkeypatch.setattr(core, "research_contacts", lambda *a: pytest.fail("Started model-based contact extraction"))
    url = "https://dbs.com/newsroom/results"
    quote = "DBS reported annual revenue of SGD 310 million for FY2025."
    rows = [{"id": "results", "type": "newsroom", "url": url, "status": "ok"}]
    monkeypatch.setattr(company, "collect_company_sources",
                        lambda *a, **k: (rows, {url: ("results", quote)}, {}, []))
    monkeypatch.setattr(company, "collect_recent_news", lambda *a: ([], []))
    monkeypatch.setattr(core, "research_company", partial(company.research_company, root=tmp_path))
    monkeypatch.setattr(sources.ResearchSearch, "search", lambda *a, **k: {
        "provider": "tavily", "status": "ok", "results": [{"url": url, "text": quote}],
    })
    monkeypatch.setattr(report, "locate_profile", lambda trace, snapshots, **kwargs: {
        "url": "https://imagine.ai/research/dbs", "profile_sections": {"intro": "DBS is a bank."},
        "profile_blocks": {"snapshot": [{"tag": "dt", "text": "Employees"},
                                        {"tag": "dd", "text": "39,892 FTE", "badge": ""}]},
    })

    with TestClient(create_app(), base_url="http://localhost") as client:
        response = client.post("/api/runs", json={"company": "DBS", "domain": "dbs.com"})
        assert response.status_code == 200, response.text
        view = response.json()
    assert attempts == [1] * (2 if "data" in reply else 1)
    assert view["trace"]["pipeline_status"]["drafts"] == "deferred"
    assert view["business_report"]["sections"]["financial"][0]["url"] == url
    assert view["company"]["annual_revenue"]["value"] == 310_000_000
    assert view["ai_overview"]["snapshot_metrics"][0]["value"] == "39,892 FTE"
