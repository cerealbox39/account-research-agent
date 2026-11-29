from datetime import date

import pytest

from agent import cli, core, routing, run, sources
from agent.config import load_routing_config, load_yaml


def test_meridian_routes_and_reuses_saved_research(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline routing used the network"))
    run_id, trace = core.start_run("Meridian Bank", offline=True)
    assert (trace["deal_size"]["band"], trace["deal_size"]["total"], trace["deal_size"]["known_inputs"]) == ("large", 7, 4)
    assert trace["paths"]["warm_path_checked"] == "found"
    maya = trace["paths"]["connectors"][0]
    assert (maya["name"], maya["level"], maya["score"], maya["intro_gate"], maya["target_id"]) == (
        "Maya Chen", "Likely", 72, True, "c_linh",
    )
    assert [row["name"] for row in trace["paths"]["partner_to_recruit"]] == ["Northstar Digital"]
    mission_plus, = [row for row in trace["paths"]["partners"] if row["id"] == "mission-plus"]
    assert mission_plus == {"id": "mission-plus", "name": "Mission+", "status": "possible, unconfirmed"}
    assert core.contact_summary(trace)["partner_evidence"] == trace["partner_evidence"]
    assert {row["id"]: row["status"] for row in trace["partner_evidence"]} == {
        row["id"]: "none" for row in load_yaml("config/partners.yml")["partners"]
    }
    assert trace["route"]["name"] == "partner_or_warm_intro"
    assert trace["route"]["cold_fallback"] and "cold_backup_collapsed" in trace["route"]["actions"]
    monkeypatch.setattr(routing, "digest_pages", lambda *a, **kw: pytest.fail("Reroute opened replaced source snapshots"))
    with pytest.raises(ValueError, match="reason"):
        core.reroute(run_id, band="small")
    assert cli.main(["route", run_id, "--reuse-research", "--band", "small", "--reason", "Rep estimate"]) == 0
    assert "thresholds are placeholder assumptions" in capsys.readouterr().out
    after = core.load_trace(run_id)
    assert after["deal_size"]["override"] == {"band": "small", "reason": "Rep estimate", "label": "REP"}
    assert after["route"]["name"] == "direct"
    assert after["paths"]["partner_to_recruit"] == trace["paths"]["partner_to_recruit"]
    assert all(after[key] == trace[key] for key in ("sources", "facts", "evidence", "contacts", "drafts"))
    assert after["partner_evidence"] == trace["partner_evidence"]


def test_small_and_large_without_path_and_low_evidence():
    config = load_routing_config()
    employees = {"value": 150, "label": "confirmed"}
    engineers = {"value": 8, "label": "predicted"}
    assert routing.estimate({"employees": employees}, config)["band"] == "unknown"
    small = routing.estimate({"employees": employees, "engineers": engineers}, config)
    assert small["band"] == "small"
    assert routing.route_table(small["band"], True, None, cold_display="collapsed")["name"] == "direct"
    assert routing.route_table("large", False, "Maya", cold_display="collapsed")["name"] == "brief_only"
    no_path = routing.route_table("large", True, None, cold_display="collapsed")
    assert no_path["name"] == "find_a_path" and no_path["cold_fallback"]
    assert "FALLBACK: cold, no warm path found" in no_path["actions"]


def test_connection_only_cannot_pass_and_dated_ask_cooldown(tmp_path, monkeypatch):
    trace = {"input": {"name": "Acme", "domain": "acme.example"},
             "contacts": [{"id": "c1", "name": "A Test", "title": "Head of Platform"}]}
    rep = load_yaml("config/connectors.yml")
    day = date(2026, 11, 28)
    monkeypatch.setattr(routing, "connection_rows", lambda *a: ([
        {"name": "A Test", "title": "", "profile_url": None, "day": day, "company": "Acme"},
    ], True))
    def paths():
        return routing.connector_paths(trace, rep, [], day, tmp_path, {"id": "target"}, True, True, load_routing_config()["routing"])[0]
    assert paths()[0]["level"] == "Potential" and not paths()[0]["intro_gate"]
    rep["connectors"] = [{"name": "A Test", "account_domain": "acme.example", "path_type": "colleague",
                          "relationship": "Current teammate", "last_ask": "2026-11-10"}]
    assert paths()[0]["level"] == "Likely" and paths()[0]["cooldown"] and not paths()[0]["intro_gate"]
    rep["connectors"][0]["last_ask"] = "2026-08-10"
    assert paths()[0]["intro_gate"]
    own = routing.connector_paths(trace, rep, [], day, tmp_path, {"id": "c1", "name": "A Test"}, True, True,
                                  load_routing_config()["routing"])[0][0]
    assert own["level"] == "Likely" and not own["intro_gate"]


@pytest.mark.parametrize("confirmed", [False, True], ids=["unfamiliar", "confirmed"])
def test_connector_familiarity_controls_large_account_routing(tmp_path, monkeypatch, confirmed):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline routing used the network"))
    run_id, trace = core.start_run("Meridian Bank", offline=True)
    assert trace["deal_size"]["band"] == "large"
    monkeypatch.setattr(routing, "connection_rows", lambda *a: ([], True))

    def load_connector_variant(path):
        rep = load_yaml(path)
        if path == "config/connectors.yml":
            rep["connectors"] = [{
                "name": "Maya Chen", "account_domain": trace["input"]["domain"], "path_type": "work_overlap",
                "source_url": "https://synthetic.example/work-overlap", "event_date": "2026-11-01",
                "overlap_years": 2, "same_function": True,
            }] if confirmed else []
        return rep

    monkeypatch.setattr(routing, "load_yaml", load_connector_variant)
    route = core.reroute(run_id)
    paths = core.load_trace(run_id)["paths"]
    maya, = paths["connectors"]
    assert (maya["id"], maya["target_id"], maya["intro_gate"]) == ("c_maya", "c_linh", confirmed)
    if confirmed:
        assert (maya["level"], maya["source"], maya["event_date"]) == (
            "Confirmed", "https://synthetic.example/work-overlap", "2026-11-01",
        )
        assert paths["warm_path_checked"] == "found"
        assert route["name"] == "partner_or_warm_intro" and "intro_note" in route["actions"]
    else:
        assert (maya["level"], maya["score"]) == ("Unfamiliar", 0)
        assert paths["warm_path_checked"] == "none_found"
        assert route["name"] == "find_a_path" and "intro_note" not in route["actions"]


def test_partner_needs_an_account_specific_record():
    config = load_yaml("config/partners.yml")
    trace = {"input": {"domain": "acme.example"}}
    config["partner_accounts"] = [{"partner_id": "infosys", "account_domain": "other.example",
                                    "source_url": "https://public.example/case", "event_date": "2026-05-02"}]
    assert routing.partner_paths(trace, [], config)[0][0]["status"] == "possible, unconfirmed"
    config["partner_accounts"][0]["account_domain"] = "acme.example"
    assert routing.partner_paths(trace, [], config)[0][0]["status"] == "confirmed"


def test_seeded_partner_alias_is_not_a_recruit():
    trace = {"input": {"domain": "acme.example"}}
    source = {"id": "s_demo", "url": "https://acme.example/programme"}
    claims = [(source, date(2026, 5, 12), "LTIMindtree is a delivery partner for Acme.")]
    config = load_yaml("config/partners.yml")
    _, recruits = routing.partner_paths(trace, claims, config)
    assert recruits == []
    config["partners"] = [row for row in config["partners"] if row["id"] != "ltm"]
    _, recruits = routing.partner_paths(trace, claims, config)
    assert [row["name"] for row in recruits] == ["LTIMindtree"]


@pytest.mark.parametrize("wording, expected", [
    ("Acme is not regulated by the MAS.", False),
    ("Acme is not only regulated by the MAS but also by the OJK.", True),
    ("Acme is no longer directly licensed by the MAS.", False),
    ("Acme is regulated by the MAS.", True),
])
def test_only_positive_licence_language_counts(wording, expected):
    trace = {"input": {"name": "Acme", "domain": "acme.example"}}
    claims = [({"url": "https://acme.example/about", "id": "s1", "type": "company_site"}, date(2026, 11, 20), wording)]
    observed = routing.estimate_inputs(trace, sources.Snapshots(False), claims)
    assert ("regulated" in observed) is expected


def test_financial_statement_employee_label_counts_as_confirmed_input():
    trace = {"input": {"name": "Acme", "domain": "acme.example"}}
    claims = [({"url": "https://acme.example/financials.pdf", "id": "s1", "type": "company_detail"},
               date(2025, 12, 31), "Employees (number) 31,224")]
    observed = routing.estimate_inputs(trace, sources.Snapshots(False), claims)
    assert observed["employees"] == {
        "source": "s1", "event_date": "2025-12-31", "label": "confirmed", "value": 31224,
    }
