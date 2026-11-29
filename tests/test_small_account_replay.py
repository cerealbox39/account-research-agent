import pytest

from agent import approval, cli, core, drafts, positioning, run, sources
from agent.outreach_copy import FIRST_EMAIL_CTA

ACCOUNT = "Ternwheel Logistics"
DOMAIN = "ternwheel.example"
FEEDBACK = "Put the pilot question before the supporting detail in direct first emails."


@pytest.mark.parametrize("start_from_search", [False, True])
def test_small_account_offline_feedback_replay(tmp_path, monkeypatch, capsys, start_from_search):
    for relative in ("rules/rep-rules.md", "knowledge/positioning.md"):
        target = tmp_path / relative
        target.parent.mkdir()
        target.write_bytes((core.ROOT / relative).read_bytes())
    for module in (approval, core, drafts, run):
        monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline replay accessed the network"))

    domain = None
    if start_from_search:
        candidate, = core.search_accounts(ACCOUNT, offline=True)
        assert candidate == {"name": ACCOUNT, "domain": DOMAIN, "url": f"https://{DOMAIN}/"}
        domain = candidate["domain"]

    run_id, initial = core.start_run(ACCOUNT, domain=domain, offline=True)
    assert initial["totals"]["cost_usd"] == 0
    assert initial["deal_size"]["band"] == "small"
    assert initial["deal_size"]["override"] is None
    summary = core.company_summary(initial)
    assert summary["account_details"]["employee_count"]["value"] == 86
    assert summary["sections"]["Current pressure"]
    inputs = {row["name"]: row for row in initial["deal_size"]["inputs"]}
    assert {name: row["value"] for name, row in inputs.items()} == {"employees": 86, "engineers": 18}
    source_urls = {row["id"]: row.get("url") for row in initial["sources"]}
    assert all(source_urls[row["source"]] == f"https://{DOMAIN}/" and row["event_date"] for row in inputs.values())
    assert initial["route"]["name"] == "direct"
    contact, = initial["contacts"]
    assert (contact["name"], contact["role_status"]) == ("Mara Ellis", "confirmed")
    email, linkedin = (next(row for row in initial["drafts"] if row["kind"] == kind)
                       for kind in ("first_email", "linkedin_note"))
    follow_ups = [row for row in initial["drafts"] if row["kind"] == "follow_up"]
    assert len(follow_ups) == 2
    assert (email["channel"], linkedin["channel"]) == ("email", "linkedin")
    assert email["focus_signal"] == linkedin["focus_signal"] == "e_named_migration"
    assert email["text"] != linkedin["text"]

    greeting, hook, ask, *closing = email["text"].split("\n\n")
    assert ask.startswith("Could we scope a pilot")
    edited = "\n\n".join([greeting, ask, hook, *closing])
    core.edit_draft(run_id, contact["id"], "email", 1, text=edited)
    candidates = core.submit_feedback(run_id, contact_id=contact["id"], text=FEEDBACK)
    candidate = next(row for row in candidates if row["origin"] in {"edit", "typed"} and row["kind"] == "soft")
    assert candidate["status"] == "pending"
    core.edit_rule(candidate["id"], text=FEEDBACK)
    assert core.list_rules(run_id=run_id)["version"] == initial["versions"]["rules"]
    approved = core.approve_rule(candidate["id"], run_id=run_id)
    assert approved["version"] == initial["versions"]["rules"] + 1

    regenerated_rows = core.regenerate(run_id, contact_id=contact["id"])
    assert [row["id"] for row in regenerated_rows] == [row["id"] for row in initial["drafts"]]
    regenerated, regenerated_linkedin = regenerated_rows[:2]
    assert regenerated["text"] == edited
    assert regenerated["model_response_key"] != email["model_response_key"]
    for field in ("facts_used", "focus_signal", "subject"):
        assert regenerated[field] == email[field]
    assert regenerated_linkedin["text"] == linkedin["text"]
    assert [row["text"] for row in regenerated_rows[2:]] == [row["text"] for row in follow_ups]

    replay_id, replay = core.start_run(ACCOUNT, domain=domain, offline=True)
    second_id, second = core.start_run(ACCOUNT, domain=domain, offline=True)
    assert replay_id != second_id
    assert {key: value for key, value in replay.items() if key != "run_id"} == {
        key: value for key, value in second.items() if key != "run_id"
    }
    assert replay["versions"]["rules"] == approved["version"]
    assert replay["drafts"] == regenerated_rows
    assert cli.main(["diff-runs", replay_id, second_id]) == 0
    diff = capsys.readouterr().out
    assert "route: same" in diff and "drafts: same" in diff and "DIFFERS" not in diff

    checks = core.run_checks(run_id, contact_ids=[contact["id"]], touch=1)
    assert next(row["result"] for row in checks if row["id"] == "sourced_claims") == "pass"
    assert all(row["result"] != "fail" for row in checks)
    result = core.send(run_id, contact_ids=[contact["id"]], touch=1, approved=True,
                       acknowledged_warnings=[row["id"] for row in checks if row["result"] == "warn"])
    assert result["send_mode"] == "dry_run"
    assert set(result["exports"]) == {"md", "csv"}
    outbox = tmp_path / "outbox" / run_id
    assert all((outbox / f"send-001.{format}").is_file() for format in result["exports"])
    assert (tmp_path / "runs" / run_id / "sent-log.yml").is_file()
    outcome, = core.list_rules(run_id=run_id)["outcomes"]
    assert outcome["example"] is True

    assert_meridian_replays(start_from_search, approved["version"], initial["versions"]["positioning"])

    (tmp_path / "snapshots").symlink_to(sources.ROOT / "snapshots", target_is_directory=True)
    proposal = positioning.propose_positioning(offline=True, root=tmp_path)
    applied = positioning.apply_positioning(proposal["id"], root=tmp_path)
    assert applied["version"] == initial["versions"]["positioning"] + 1
    assert_meridian_replays(start_from_search, approved["version"], applied["version"])


def assert_meridian_replays(start_from_search, rules_version, positioning_version):
    meridian, = core.search_accounts("Meridian Bank", offline=True)
    meridian_options = {"domain": meridian["domain"] if start_from_search else None, "offline": True}
    meridian_id, meridian_trace = core.start_run(meridian["name"], **meridian_options)
    _, meridian_replay = core.start_run(meridian["name"], **meridian_options)
    assert meridian_trace["versions"]["rules"] == rules_version
    assert meridian_trace["versions"]["positioning"] == positioning_version
    assert meridian_trace["route"]["name"] == "partner_or_warm_intro"
    assert meridian_trace["drafts"] == meridian_replay["drafts"]
    assert meridian_trace["rules_hash"] == meridian_replay["rules_hash"]
    assert {draft["contact"] for draft in meridian_trace["drafts"]} == {"c_james", "c_linh"}
    first_emails = [draft for draft in meridian_trace["drafts"] if draft["kind"] == "first_email"]
    assert {draft["id"] for draft in first_emails} == {"d_c_james_01", "d_c_linh_04"}
    for draft in first_emails:
        assert draft.get("cold_template") == "first_email"
        assert FIRST_EMAIL_CTA in draft["text"]
        checks = core.run_checks(meridian_id, contact_ids=[draft["contact"]], touch=draft["touch"])
        assert next(row["result"] for row in checks if row["id"] == "sourced_claims") == "pass"
    intro, = [draft for draft in meridian_trace["drafts"] if draft["kind"] == "intro_note"]
    assert "Would you feel comfortable introducing me to Linh Tran?" in intro["text"]
    assert "Could we scope a pilot for one part of the migration?" in intro["text"].split("--- Forwardable blurb ---")[1]
    checks = core.run_checks(meridian_id, contact_ids=[intro["contact"]], touch=intro["touch"])
    assert next(row["result"] for row in checks if row["id"] == "sourced_claims") == "pass"
