import pytest

from agent import cli, core, run, sources


def test_public_search_and_start_run_reuse_the_offline_company_and_contact_core(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline contacted the network"))
    candidates = core.search_accounts("Meridian Bank", offline=True)
    assert candidates == [{
        "name": "Meridian Bank", "domain": "meridianbank.example", "url": "https://meridianbank.example/",
    }]
    run_id, trace = core.start_run("Meridian Bank", domain=candidates[0]["domain"], offline=True, view="abm")
    assert trace == core.load_trace(run_id)
    assert trace["input"]["view"] == "abm"
    assert trace["pipeline_status"]["company"] == trace["pipeline_status"]["contacts"] == "complete"
    assert len(core.contact_summary(trace)["missing_roles"]) == 2


def test_cli_run_uses_shared_entry_point(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    calls = []

    def start(*args, **kwargs):
        calls.append((args, kwargs))
        return core.start_run(*args, **kwargs)

    monkeypatch.setattr(cli, "start_run", start)
    assert cli.main(["run", "Meridian Bank", "--offline", "--view", "sdr"]) == 0
    assert calls == [(("Meridian Bank",), {"offline": True, "view": "sdr", "domain": None, "max_spend": None})]


def test_cli_loop_replays_full_pipeline_without_network(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline contacted the network"))

    run_ids, traces = [], []
    for _ in range(2):
        assert cli.main(["loop", "Meridian Bank", "--offline"]) == 0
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


def test_settings_read_shared_config_and_reject_invalid_writes():
    order = core.load_panel_order()
    assert order == core.get_settings("rep_prefs")["panel_order"]
    assert core.get_settings("run")["send_mode"] == "dry_run"
    with pytest.raises(ValueError):
        core.save_panel_order(order[:-1])
    assert core.load_panel_order() == order
    with pytest.raises(FileNotFoundError):
        core.send("unimplemented")
