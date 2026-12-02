import json
from functools import partial

import pytest
import yaml

from agent import cli, core, drafts, positioning, run, sources
from agent.crm import outreach_case_examples
from agent.outreach_copy import outreach_lines, split_intro


def model_with_valid_placeholders(_snapshots, _spend, _model, _prompt, inputs):
    def layout(row):
        parts = []
        if row["kind"] == "intro_note":
            parts.append(f"Could you introduce me to {inputs['target']['name']}, {inputs['target']['title']}?")
        if row["proof"]:
            parts.append("{{proof}}")
        if row["fact"]:
            parts.append("{{fact}}")
        parts.append("{{offer}}")
        return {"text": "\n\n".join(parts), "subject": ""}

    return {"drafts": {row["id"]: layout(row) for row in inputs["slots"]}}


@pytest.mark.parametrize("facts", [[], [("f_source", "Example announced an API migration.")]])
def test_single_contact_can_draft_email_and_linkedin_with_sparse_evidence(facts):
    contact = {"id": "c_test", "name": "Example Lead", "centre": "engineering_platform", "include_in_plan": False}
    trace = {"route": {"name": "direct"}, "contacts": [contact], "paths": {"connectors": [], "partners": []}}
    rows = list(drafts.slot_plan(trace, contact, [0, 3, 7], facts, allow_generic=not facts,
                                template_sequence=True, include_linkedin=True))
    assert [(row["channel"], row["day"], row["fact"]) for row in rows] == [
        (channel, 0, facts[0] if facts else None) for channel in ("email", "linkedin")
    ]
    assert len({row["id"] for row in rows}) == 2


def test_draft_correction_keeps_valid_slots_and_records_their_own_response_keys(monkeypatch):
    first = {"id": "first", "kind": "first_email", "fact": {"claim": "A sourced fact."}, "proof": True}
    second = {**first, "id": "second", "proof": False}
    inputs = {"target": {"name": "Alice Test", "title": "CTO"}, "slots": [first, second]}
    requests = []

    def model_json(snapshots, spend, model, prompt, request):
        requests.append((prompt, request))
        if len(requests) == 1:
            return {"drafts": {"first": {"text": "{{proof}} {{fact}} {{offer}}"},
                               "second": {"text": "{{offer}} {{offer}}"}}}
        assert request["slots"] == [second]
        assert request["corrections_to_previous_response"]["second"]["required_placeholders"] == ["{{fact}}", "{{offer}}"]
        return {"drafts": {"second": {"text": "{{offer}} {{fact}}"}}}

    monkeypatch.setattr(drafts, "model_json", model_json)
    model = "gpt-4o-mini"
    choices = drafts.request_draft_choices(None, None, model, "prompt", inputs,
                                          {ident: "A sourced fact." for ident in ("first", "second")})
    assert choices == {ident: (text, "", "sha256:" + sources.stable_key(model, *request))
                       for ident, text, request in zip(("first", "second"),
                           ("{{proof}} {{fact}} {{offer}}", "{{offer}} {{fact}}"), requests)}


def test_draft_correction_retries_only_the_omitted_touch(monkeypatch):
    first = {"id": "first", "kind": "first_email", "fact": {"claim": "A sourced fact."}, "proof": False}
    second = {**first, "id": "second"}
    inputs = {"target": {"name": "Alice Test", "title": "CTO"}, "slots": [first, second]}
    first_text, second_text = "{{fact}} {{offer}}", "{{offer}} {{fact}}"
    requests = []

    def model_json(snapshots, spend, model, prompt, request):
        requests.append((prompt, request))
        if len(requests) == 1:
            return {"drafts": {"first": {"text": first_text}}}
        assert request["slots"] == [second]
        assert set(request["corrections_to_previous_response"]) == {"second"}
        return {"drafts": {"second": {"text": second_text}}}

    monkeypatch.setattr(drafts, "model_json", model_json)
    model = "gpt-4o-mini"
    choices = drafts.request_draft_choices(None, None, model, "prompt", inputs,
                                          {"first": "A sourced fact.", "second": "A sourced fact."})
    assert choices == {
        "first": (first_text, "", "sha256:" + sources.stable_key(model, *requests[0])),
        "second": (second_text, "", "sha256:" + sources.stable_key(model, *requests[1])),
    }


@pytest.mark.parametrize(("text", "subject", "error"), [
    ("{{proof}} {{offer}}", "", "exactly the listed placeholders"),
    ("{{proof}} {{fact}} {{offer}} {{EXTRA1}}", "", "exactly the listed placeholders"),
    ("{{proof}} {{fact}} {{offer}}", "{{offer}}", "exactly the listed placeholders"),
    ("{{proof}} {{fact}} {{{offer}}}", "", "exactly the listed placeholders"),
    ("{{fact}} {{proof}} {{offer}}", "", "Place the proof before the fact"),
    ("{{proof}} {{fact}} {{offer}}", "Save 50%", "Remove unsourced numbers and links"),
    ("{{proof}} {{fact}} {{offer}} https://example.org", "", "Remove unsourced numbers and links"),
    ("{{proof}} {{fact}} {{offer}}", "", "Name the intro target"),
])
def test_draft_correction_rejects_invalid_responses_after_bounded_attempts(monkeypatch, text, subject, error):
    inputs = {"target": {"name": "Alice Test", "title": "CTO"}, "slots": [
        {"id": "intro", "kind": "intro_note", "channel": "email", "fact": {"claim": "A sourced fact."}, "proof": True},
    ]}
    attempts = []

    def model_json(snapshots, spend, model, prompt, request, *, schema=None):
        attempts.append(request.get("correction_attempt", 0))
        if schema:
            fields = schema["schema"]["properties"]["drafts"]["properties"]["intro"]["properties"]
            assert fields["text"]["enum"] == ["Could you introduce me to Alice Test, CTO?\n\n{{proof}}\n\n{{fact}}\n\n{{offer}}"]
        return {"drafts": {"intro": {"text": text, "subject": subject}}}

    monkeypatch.setattr(drafts, "model_json", model_json)
    with pytest.raises(sources.ResearchError, match=error):
        drafts.request_draft_choices(None, None, "gpt-4o-mini", "prompt", inputs, {"intro": "A sourced fact."})
    assert attempts == list(range(drafts.DRAFT_CORRECTION_RETRIES + 1))


def test_draft_final_correction_accepts_a_schema_layout(monkeypatch):
    slot = {"id": "first", "kind": "first_email", "channel": "email", "fact": {"claim": "A sourced fact."}, "proof": False}
    inputs = {"target": {"name": "Alice Test", "title": "CTO"}, "slots": [slot]}

    def model_json(snapshots, spend, model, prompt, request, *, schema=None):
        if not schema:
            return {"drafts": {"first": {"text": "{{offer}}"}}}
        fields = schema["schema"]["properties"]["drafts"]["properties"]["first"]["properties"]
        assert fields["text"]["enum"] == ["{{fact}}\n\n{{offer}}", "{{offer}}\n\n{{fact}}"]
        return {"drafts": {"first": {"text": fields["text"]["enum"][1], "subject": ""}}}

    monkeypatch.setattr(drafts, "model_json", model_json)
    result = drafts.request_draft_choices(None, None, "gpt-4o-mini", "prompt", inputs, {"first": "A sourced fact."})
    assert result["first"][:2] == ("{{offer}}\n\n{{fact}}", "")


def test_approved_pilot_first_rule_moves_only_the_direct_email_offer(monkeypatch, warm_sequence):
    monkeypatch.setattr(drafts, "account_objective", lambda *_: None)
    run_id, original = warm_sequence()
    before = {row["id"]: row for row in original["drafts"] if row["contact"] == "c_james"}
    active_rules = drafts.active_rules

    def rules(text):
        active = active_rules(text)
        return {**active, "soft": [*active["soft"], "Put the pilot question before the supporting detail in direct first emails."]}

    monkeypatch.setattr(drafts, "active_rules", rules)
    rows = core.regenerate(run_id, contact_id="c_james")
    first, = [row for row in rows if row["kind"] == "first_email"]
    original_first = before[first["id"]]
    greeting, fact, offer, *closing = original_first["text"].split("\n\n")
    assert offer.startswith("Could we scope a pilot")
    assert first["text"] == "\n\n".join([greeting, offer, fact, *closing])
    assert first["facts_used"] == original_first["facts_used"]
    assert all(row["text"] == before[row["id"]]["text"] for row in rows if row is not first)


def test_employee_count_is_not_used_as_company_news():
    trace = {
        "research_date": "2026-11-29",
        "sources": [{"id": "s1", "url": "https://acme.example/financials.pdf"}],
        "facts": [
            {"id": "f_employees_detail", "claim": "Employees (number) 31,224", "source": "s1", "event_date": "2025-12-31"},
            {"id": "f_services_detail", "claim": "Customers have access to deposits.", "source": "s1", "event_date": "2025-12-31"},
            {"id": "f_evidence_news", "claim": "Acme announced a ledger migration.", "source": "s1", "event_date": "2026-11-20"},
        ],
    }
    assert drafts.company_news_facts(trace) == [("f_evidence_news", "Acme announced a ledger migration.")]


@pytest.mark.parametrize(("industry", "include_work", "expected_customer", "expected_result"), [
    ("Financial technology", True, "EBANX", "92% Share of merged PRs authored by Devin"),
    ("Technology", True, "Airbyte", "700+ Integrations whose docs are kept up-to-date by Devin"),
    ("Healthcare", False, None, None),
])
def test_first_email_uses_one_trigger_and_one_exact_matching_customer_result(
        monkeypatch, warm_sequence, industry, include_work, expected_customer, expected_result):
    from agent.approval import check_plan

    _, trace = warm_sequence()
    trace.update(mode="live", evidence=[], drafts=[], research_date="2026-12-01")
    trace["route"]["name"] = "direct"
    domain = trace["input"]["domain"]
    trace["sources"].append({"id": "s_test_about", "url": f"https://{domain}/about"})
    trace["facts"].append({"id": "f_industry_test", "source": "s_test_about", "event_date": "2026-11-28",
                          "claim": f"Our industry is {industry}.", "value": industry})
    trace["report_summary"] = {"why_now": [{
        "url": f"https://{domain}/funding", "event_date": "2026-08-10",
        "claim": "The company raised Series H funding.",
    }]}
    trace["ai_overview"] = {"sections": {"deploy": [{
        "url": f"https://{domain}/engineering", "event_date": "2026-07-15",
        "claim": "BuildFlow is an internal software platform for coding agents that maintains partner integrations.",
    }] if include_work else []}}
    monkeypatch.setattr(drafts, "model_json", model_with_valid_placeholders)
    rows = drafts.research_drafts(trace, {"max_spend": 5}, contact_id="c_james")
    first = next(row for row in rows if row["kind"] == "first_email" and row["route"] == "direct")
    text = first["text"]
    assert 60 <= len(text.split()) <= 90
    assert len(first["subject"].split()) < 6
    assert "The company raised Series H funding. That may" in text
    assert "I'd guess" in text
    assert text.count("?") == 1
    assert "!" not in text and "Congrats" not in text
    assert first["first_touch"]["angle"] == "Engineering owner"
    assert first["facts_used"][0].startswith("f_outreach_report_")
    if expected_customer:
        assert first["proof"]["name"] == expected_customer
        assert first["proof"]["published_metric"] == expected_result
        assert expected_result in text
        assert len(first["facts_used"]) == 2
        assert text.count("case study") == 1
    else:
        assert first["proof"] is None
        assert len(first["facts_used"]) == 1
        assert "case study" not in text

    steps = [{**row, "status": "draft"} for row in rows]
    def checks():
        _, results = check_plan(trace, steps, ["c_james"], first["touch"], {}, {}, prefer_email=True)
        return {row["id"]: row["result"] for row in results}

    assert checks()["sourced_claims"] == "pass"
    assert checks()["verified_numbers"] == "pass"
    if expected_result:
        first["text"] = text.replace(expected_result, expected_result.replace("92%", "91%").replace("700+", "701+"))
        assert checks()["sourced_claims"] == "fail"
        assert checks()["verified_numbers"] == "fail"


def test_gatekeeper_is_skipped_in_bulk_and_gets_a_review_focused_email_when_requested(monkeypatch, warm_sequence):
    _, trace = warm_sequence()
    trace.update(mode="live", evidence=[], drafts=[], research_date="2026-12-01")
    trace["route"]["name"] = "direct"
    person = next(row for row in trace["contacts"] if row["id"] == "c_james")
    person["title"] = "Head of Enterprise Architecture"
    person["include_in_plan"] = True
    monkeypatch.setattr(drafts, "model_json", model_with_valid_placeholders)
    bulk = drafts.research_drafts(trace, {"max_spend": 5})
    assert all(row["contact"] != "c_james" for row in bulk)

    requested = drafts.research_drafts(trace, {"max_spend": 5}, contact_id="c_james", include_linkedin=True)
    (email,) = requested
    assert email["first_touch"]["angle"] == "Gatekeeper"
    assert email["text"].split("\n\n")[1].startswith("I’m reaching out about how your team could review work from Devin.")
    assert email["proof"] is None and email["facts_used"] == []
    assert 60 <= len(email["text"].split()) <= 90


def test_peer_matching_without_industry_requires_relevant_work_and_excludes_account():
    trace = {"input": {"name": "Airbyte, Inc.", "domain": "airbyte.com"}, "facts": [], "sources": []}
    assert outreach_case_examples(trace, "The company raised a funding round.") == []
    examples = outreach_case_examples(trace, "The team is maintaining API connectors.")
    assert examples and all("integration" in row["use_cases"] for row in examples)
    assert not {"Airbyte", "Crossmint", "Exa"}.intersection(row["name"] for row in examples)


def test_warm_and_direct_drafts_track_sequence(tmp_path, monkeypatch, warm_sequence):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline drafts used the network"))
    run_id, trace = warm_sequence()
    _, repeat = warm_sequence()
    assert trace["drafts"] == repeat["drafts"]
    lin = [row for row in trace["drafts"] if row["contact"] == "c_linh" and not row["collapsed"]]
    james = [row for row in trace["drafts"] if row["contact"] == "c_james"]
    assert {row["focus_signal"] for row in lin} == {"e_legacy_stack_hiring"}
    assert {row["focus_signal"] for row in james} == {"e_legacy_stack_hiring"}
    assert {row["route"] for row in james} == {"direct"}
    assert all(row["collapsed"] for row in james)
    assert [(row["day"], row["channel"]) for row in lin] == [(0, "email"), (3, "linkedin"), (7, "email")]
    assert lin[0]["recipient"] == "Maya Chen" and "Linh Tran" in lin[0]["text"] and "No pressure" in lin[0]["text"]
    _, blurb = split_intro(lin[0]["text"])
    assert len(" ".join(blurb).split()) < 100
    assert lin[0]["proof"] is None
    assert "Nubank" not in lin[0]["text"]
    assert lin[0]["icp_branch"] == "signal_and_pilot"
    assert len({row["facts_used"][0] for row in lin}) == 3
    assert "whatsapp" not in {row["channel"] for row in trace["drafts"]}
    assert all(row["facts_used"] and row["offer"] and row["model_response_key"].startswith("sha256:") for row in trace["drafts"])
    assert trace["versions"]["rules"] == trace["versions"]["positioning"] == 1
    steps = core.load_sequence(run_id, contact_id="c_james")
    assert [(row["day"], row["status"]) for row in steps] == [
        (0, "draft"), (0, "draft"), (3, "scheduled"), (7, "scheduled"),
    ]
    assert (tmp_path / "runs" / run_id / "sequence.yml").is_file()


def test_inline_edit_diff_and_focus_regeneration_are_contact_scoped(tmp_path, monkeypatch, capsys, warm_sequence):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, trace = warm_sequence()
    first = next(row for row in trace["drafts"] if row["contact"] == "c_james" and row["touch"] == 1)
    edited = core.edit_draft(run_id, "c_james", "email", 1, text=first["text"] + "\n\nThanks for reading.")
    assert "+Thanks for reading." in edited["edit_diff"] and edited["original"] == first["original"]
    with pytest.raises(ValueError, match="number"):
        core.edit_draft(run_id, "c_james", "email", 1, text=first["text"] + "\n\nSave 99%.")
    with pytest.raises(ValueError, match="banned phrase"):
        core.edit_draft(run_id, "c_james", "email", 1, text=first["text"] + "\n\nJust bumping.")
    with pytest.raises(ValueError, match="word limit"):
        core.edit_draft(run_id, "c_james", "email", 1, text=first["text"] + " word" * 91)
    assert cli.main(["regenerate", run_id, "--contact", "c_linh", "--focus-signal", "e_missing_role"]) == 0
    assert "rules v1 · positioning v1" in capsys.readouterr().out
    changed = core.load_trace(run_id)["drafts"]
    assert all(row["focus_signal"] == "e_missing_role" and row["icp_branch"] == "signal_and_pilot"
               for row in changed if row["contact"] == "c_linh")
    assert next(row for row in changed if row["id"] == first["id"]) == edited


def test_overlong_first_email_compacts_or_blocks_only_its_touch(monkeypatch, warm_sequence):
    monkeypatch.setattr(drafts, "account_objective", lambda *_: None)
    run_id, original = warm_sequence()
    first = next(row for row in original["drafts"] if row["contact"] == "c_james" and row["kind"] == "first_email")
    rules = drafts.active_rules((drafts.ROOT / "rules" / "rep-rules.md").read_text())
    supported_body = first["text"].split("\n\n")[:3]
    limit = len(" ".join(supported_body).split())

    def limited_rules(_):
        return {**rules, "hard": [*rules["hard"], f"Maximum first-email word count: {limit}"]}

    monkeypatch.setattr(drafts, "active_rules", limited_rules)
    compact = next(row for row in core.regenerate(run_id, contact_id="c_james") if row["id"] == first["id"])
    assert compact["text"] == "\n\n".join(supported_body)
    assert compact["facts_used"] == first["facts_used"]
    assert compact["word_count"] == limit

    limit = 1
    regenerated = core.regenerate(run_id, contact_id="c_james")
    assert regenerated and all(row["kind"] != "first_email" for row in regenerated)
    step = next(row for row in core.load_sequence(run_id) if row["id"] == first["id"])
    assert step["status"] == "blocked"
    assert "maximum 1" in step["reason"]
    assert any(row["contact"] == "c_linh" for row in core.load_trace(run_id)["drafts"])

    blocked_run, trace = warm_sequence()
    assert trace["pipeline_status"]["drafts"] == "complete"
    assert trace["drafts"]
    assert any(row["status"] == "blocked" for row in core.load_sequence(blocked_run))


def test_offline_missing_new_settings_snapshot_does_not_overwrite_text(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, trace = core.start_run("UOB", offline=True)
    settings = drafts.settings_for()
    monkeypatch.setattr(drafts, "settings_for", lambda: {**settings, "tone": "different tone"})
    with pytest.raises(sources.MissingSnapshot, match="Missing offline snapshot for model"):
        core.regenerate(run_id, contact_id=trace["drafts"][0]["contact"])
    assert core.load_trace(run_id)["drafts"] == trace["drafts"]


def test_regeneration_omits_a_signoff_banned_by_an_active_hard_rule(tmp_path, monkeypatch, warm_sequence):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, trace = warm_sequence()
    assert any("Best," in row["text"] for row in trace["drafts"])
    active = drafts.active_rules
    monkeypatch.setattr(drafts, "active_rules", lambda text: {**active(text), "hard": ['Banned phrase: "Best,"']})
    monkeypatch.setattr(drafts, "model_json", model_with_valid_placeholders)
    regenerated = core.regenerate(run_id)
    assert len(regenerated) == len(trace["drafts"])
    assert all("Best," not in row["text"] for row in regenerated)
    assert {row["id"]: row["text"] for row in core.load_trace(run_id)["drafts"]} == {
        row["id"]: row["text"] for row in regenerated
    }


def test_regeneration_applies_settings_without_allowing_free_form_copy(tmp_path, monkeypatch, warm_sequence):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, _ = warm_sequence()
    settings = {**drafts.settings_for(), "language": "vi", "length": "standard", "tone": "brief",
                "instructions": {"1": "Use the fact for the subject and choose the short CTA."}}
    monkeypatch.setattr(drafts, "settings_for", lambda: settings)

    def model_json(*args):
        inputs = args[-1]
        assert inputs["settings"] == settings
        return {"drafts": {row["id"]: {
            "text": ("{{proof}} " if row["proof"] else "") + "{{fact}} {{offer}} Open to a short scope?",
            "subject": row["fact"]["claim"],
        } for row in inputs["slots"]}}

    monkeypatch.setattr(drafts, "model_json", model_json)
    rows = core.regenerate(run_id, contact_id="c_james")
    email, linkedin = (next(row for row in rows if row["kind"] == kind) for kind in ("first_email", "linkedin_note"))
    assert "Bạn muốn trao đổi nhanh không?" in email["text"]
    assert "Ta có thể bàn về một đợt thử nghiệm không?" in linkedin["text"]
    assert email["subject"] in email["text"]
    for touch in (1, 2):
        checks = core.run_checks(run_id, contact_ids=["c_james"], touch=touch)
        assert next(row["result"] for row in checks if row["id"] == "sourced_claims") == "pass"

    settings.update(subject_mode="templated", length="short")
    rows = core.regenerate(run_id, contact_id="c_james")
    email, linkedin = (next(row for row in rows if row["kind"] == kind) for kind in ("first_email", "linkedin_note"))
    assert email["subject"] == "Bạn muốn trao đổi nhanh không?"
    assert "Ta có thể bàn về một đợt thử nghiệm không?" not in linkedin["text"]


@pytest.mark.parametrize("banned", [
    [],
    ["Open to a short scope?"],
    ["Open to a short scope?", "Would a short scope be useful?", "Could we scope a pilot?",
     "Best,", "Hi James,", "Feel free to forward the blurb below."],
])
def test_regeneration_uses_only_unbanned_boilerplate(tmp_path, monkeypatch, banned, warm_sequence):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, trace = warm_sequence()
    original_settings = drafts.settings_for()
    monkeypatch.setattr(drafts, "settings_for", lambda: {**original_settings, "subject_mode": "templated"})
    active = drafts.active_rules
    existing = active((drafts.ROOT / "rules" / "rep-rules.md").read_text())
    rules = {**existing, "hard": existing["hard"] + [f'Banned phrase: "{phrase}"' for phrase in banned]}
    monkeypatch.setattr(drafts, "active_rules", lambda text: rules)
    monkeypatch.setattr(drafts, "model_json", model_with_valid_placeholders)
    regenerated = core.regenerate(run_id)
    assert len(regenerated) == len(trace["drafts"])
    for row in regenerated:
        if row["channel"] != "email":
            continue
        lines = outreach_lines(trace, row)
        assert row["subject"] in {"", *(lines.get(key, "") for key in ("subject", "offer", "cta"))}
    assert not any(phrase in row["text"] + "\n" + row["subject"] for phrase in banned for row in regenerated)
    assert {row["id"]: row["text"] for row in core.load_trace(run_id)["drafts"]} == {
        row["id"]: row["text"] for row in regenerated
    }


def test_warm_intro_falls_back_then_blocks_if_no_ask_is_permitted(tmp_path, monkeypatch, capsys, warm_sequence):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, _ = warm_sequence()
    active = drafts.active_rules
    existing = active((drafts.ROOT / "rules" / "rep-rules.md").read_text())
    bans = ['Banned phrase: "Would you feel comfortable introducing me"']
    monkeypatch.setattr(drafts, "active_rules", lambda text: {**existing, "hard": existing["hard"] + bans})
    monkeypatch.setattr(drafts, "model_json", model_with_valid_placeholders)
    intro_id = "d_c_linh_01"
    scope = {"contact_ids": ["c_linh"], "touch": 1}
    fallback = next(row for row in core.regenerate(run_id, contact_id="c_linh") if row["id"] == intro_id)
    assert "Could you introduce me to Linh Tran?" in fallback["text"]
    assert all(row["result"] != "fail" for row in core.run_checks(run_id, **scope))

    bans.append('Banned phrase: "Could you introduce me"')
    assert cli.main(["regenerate", run_id, "--contact", "c_linh"]) == 0
    assert "Blocked: No permitted sourced intro ask; needs rep copy." in capsys.readouterr().out
    assert intro_id not in {row["id"] for row in core.load_trace(run_id)["drafts"]}
    step = next(row for row in core.load_sequence(run_id) if row["id"] == intro_id)
    assert step["status"] == "blocked"
    assert not core.send(run_id, **scope, acknowledged_warnings=["swap_the_name"])["exports"]
    for touch in (2, 3):
        follow_up = core.send(run_id, contact_ids=["c_linh"], touch=touch,
                              acknowledged_warnings=["swap_the_name", "role_status"])
        assert not follow_up["exports"] and not follow_up["outcomes"]
        assert next(row["result"] for row in follow_up["checks"] if row["id"] == "sequence") == "fail"
    assert not run.trace_path(run_id).with_name("sent-log.yml").exists()
    core.regenerate(run_id, contact_id="c_james")
    assert step in core.load_sequence(run_id)
    blocked_run, _ = warm_sequence()
    assert next(row for row in core.load_sequence(blocked_run) if row["id"] == intro_id)["status"] == "blocked"

    bans.pop()
    core.regenerate(run_id, contact_id="c_linh")
    assert next(row for row in core.load_sequence(run_id) if row["id"] == intro_id)["status"] == "draft"


def test_positioning_proposal_requires_explicit_approval(tmp_path, monkeypatch):
    (tmp_path / "knowledge").mkdir()
    path = tmp_path / "knowledge" / "positioning.md"
    active = "# Positioning (version 1)\n\nApproved copy.\n"
    path.write_text(active, encoding="utf-8")
    fixture = "2026-11-14 — The release notes describe a new migration workflow."
    monkeypatch.setattr(positioning.CompanySite, "fetch", lambda self, url, domain: {
        "status": "ok", "url": url, "text": fixture if domain == "docs.devin.ai" else "",
    })
    review = positioning.propose_positioning(offline=True, root=tmp_path)
    assert review["status"] == "pending" and fixture in review["diff"]
    assert path.read_text(encoding="utf-8") == active
    assert positioning.apply_positioning(review["id"], root=tmp_path) == {"version": 2, "status": "approved"}
    assert fixture in path.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="no longer pending"):
        positioning.apply_positioning(review["id"], root=tmp_path)


def test_offline_positioning_cli_uses_bundled_public_snapshots(monkeypatch, capsys):
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline positioning used the network"))
    assert cli.main(["refresh-positioning", "--offline"]) == 0
    assert capsys.readouterr().out == "No dated positioning changes found\n"


@pytest.mark.parametrize("corrupt", [False, True], ids=["recorded", "corrupt"])
def test_offline_positioning_reuses_cached_release_notes(tmp_path, monkeypatch, positioning_replay_pages, corrupt):
    path = tmp_path / "knowledge" / "positioning.md"
    path.parent.mkdir()
    path.write_text("# Positioning (version 1)\n\nApproved copy.\n", encoding="utf-8")
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline positioning used the network"))
    if corrupt:
        key = sources.stable_key(*positioning.RELEASE_NOTES)
        (tmp_path / "snapshots" / "company-http" / f"{key}.json").write_text("{", encoding="utf-8")
        with pytest.raises(sources.ResearchError, match="Invalid offline snapshot"):
            positioning.propose_positioning(offline=True, root=tmp_path)
        return

    proposal = positioning.propose_positioning(offline=True, root=tmp_path)

    assert proposal["status"] == "pending"
    assert "The release notes describe a new migration workflow." in proposal["diff"]


def test_offline_positioning_cli_replays_pending_proposal(
    tmp_path, monkeypatch, capsys, warm_sequence, positioning_replay_pages,
):
    relative = "knowledge/positioning.md"
    path = tmp_path / relative
    path.parent.mkdir()
    active = (drafts.ROOT / relative).read_bytes()
    next_version = drafts.document_version(active.decode()) + 1
    path.write_bytes(active)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline positioning used the network"))
    monkeypatch.setattr(core, "propose_positioning", partial(positioning.propose_positioning, root=tmp_path))
    monkeypatch.setattr(core, "apply_positioning", partial(positioning.apply_positioning, root=tmp_path))

    response = core.refresh_positioning(offline=True)
    assert response["status"] == "pending" and response["diff"]
    assert cli.main(["refresh-positioning", "--offline"]) == 0
    assert capsys.readouterr().out == f"Positioning proposal: {response['id']} (pending approval)\n{response['diff']}"
    assert core.refresh_positioning(offline=True) == response
    assert path.read_bytes() == active
    proposal = tmp_path / "runs" / "positioning-proposals" / f"{response['id']}.yml"
    assert yaml.safe_load(proposal.read_text())["status"] == "pending"

    assert cli.main(["refresh-positioning", "--approve", response["id"]]) == 0
    assert capsys.readouterr().out == f"Approved positioning v{next_version}\n"
    assert "Public source updates for review" in path.read_text()

    (tmp_path / "rules").symlink_to(drafts.ROOT / "rules", target_is_directory=True)
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(drafts, "ROOT", tmp_path)
    run_id, trace = warm_sequence()
    repeat_id, repeat = warm_sequence()
    assert trace["versions"]["positioning"] == next_version
    assert trace["pipeline_status"]["drafts"] == "complete"
    assert {row["contact"] for row in trace["drafts"]} == {"c_linh", "c_james"}
    for field in ("contacts", "evidence", "route", "paths", "rules_hash", "drafts"):
        assert json.dumps(trace[field], ensure_ascii=False) == json.dumps(repeat[field], ensure_ascii=False)
    assert core.load_sequence(run_id) == core.load_sequence(repeat_id)
    regenerated = core.regenerate(run_id, contact_id="c_linh", focus_signal="e_missing_role")
    assert regenerated and {row["focus_signal"] for row in regenerated} == {"e_missing_role"}


def test_signal_strength_and_angles_cover_pilot_new_role_funding_news_and_generic(tmp_path, monkeypatch, warm_sequence):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, trace = warm_sequence()
    # 1. Strong migration signal -> pilot
    assert all(
        row["signal_strength"] == "strong"
        and row["signal_strength_label"] == "Strong signal"
        and row["outreach_angle"] == "pilot"
        for row in trace["drafts"]
    )
    seq = core.load_sequence(run_id)
    assert all(
        step["signal_strength"] == "strong"
        and step["signal_strength_label"] == "Strong signal"
        and step["outreach_angle"] == "pilot"
        for step in seq
    )

    def stub_model(_snaps, _spend, _model, _prompt, inputs):
        angle = inputs.get("angle")
        template = "{{offer}}" if angle == "generic_opener" else "{{fact}}\n\n{{offer}}"
        return {"drafts": {slot["id"]: {"text": template, "subject": ""} for slot in inputs["slots"]}}

    monkeypatch.setattr(drafts, "model_json", stub_model)

    # 2. Sourced new_tech_eng_leader -> new_role congrats angle
    base_source = next(s for s in trace["sources"] if s.get("url") and "example.test" in s["url"])
    role_fact = {
        "id": "f_role_change_1",
        "claim": "The company appointed Linh Tran as Chief Technology Officer.",
        "quote": "The company appointed Linh Tran as Chief Technology Officer.",
        "source": base_source["id"],
        "event_date": "2026-11-10",
        "extracted_by": "rules",
    }
    trace["facts"].append(role_fact)
    trace["evidence"] = [{
        "id": "e_new_tech_eng_leader", "signal": "new_tech_eng_leader", "facts": [role_fact["id"]],
        "independent_sources": 1, "score": 6, "tier": "mid", "contacts": ["c_linh"],
        "why_it_matters": "New technology leadership.", "suggested_pilot": "Introduce Devin.",
    }]
    trace["route"] = {"name": "brief_only", "reason": "Not enough evidence to justify outreach now",
                      "actions": ["review_evidence"], "cold_fallback": False}
    core.save_trace(trace)
    role_drafts = core.regenerate(run_id, contact_id="c_linh")
    assert role_drafts
    assert role_drafts[0]["outreach_angle"] == "new_role"
    assert role_drafts[0]["signal_strength"] == "weak"
    assert role_drafts[0]["signal_strength_label"] == "Light-touch opener"
    assert role_drafts[0]["icp_branch"] == "light_touch_opener"
    assert "Congratulations on the new role." in role_drafts[0]["text"]
    role_checks = {c["id"]: c["result"] for c in core.run_checks(run_id, contact_ids=["c_linh"], touch=1)}
    assert role_checks["sourced_claims"] == "pass"

    # 3. Sourced funding -> funding congrats angle
    funding_fact = {
        "id": "f_funding_1",
        "claim": "The company closed a Series B funding round.",
        "quote": "The company closed a Series B funding round.",
        "source": base_source["id"],
        "event_date": "2026-11-12",
        "extracted_by": "rules",
    }
    trace = core.load_trace(run_id)
    trace["facts"].append(funding_fact)
    trace["evidence"] = [{
        "id": "e_funding", "signal": "funding", "facts": [funding_fact["id"]],
        "independent_sources": 1, "score": 6, "tier": "mid", "contacts": ["c_linh"],
        "why_it_matters": "Recent funding.", "suggested_pilot": "Introduce Devin.",
    }]
    core.save_trace(trace)
    funding_drafts = core.regenerate(run_id, contact_id="c_linh")
    assert funding_drafts
    assert funding_drafts[0]["outreach_angle"] == "funding"
    assert funding_drafts[0]["signal_strength"] == "weak"
    assert funding_drafts[0]["signal_strength_label"] == "Light-touch opener"
    assert "Congratulations on the recent funding." in funding_drafts[0]["text"]
    funding_checks = {c["id"]: c["result"] for c in core.run_checks(run_id, contact_ids=["c_linh"], touch=1)}
    assert funding_checks["sourced_claims"] == "pass"

    # 4. No cards and no current non-regulation facts -> generic_opener
    trace = core.load_trace(run_id)
    trace["evidence"] = []
    trace["facts"] = [
        {
            "id": "f_regulation_only",
            "claim": "MAS Notice FSM-N05 (supporting context only).",
            "quote": "MAS Notice FSM-N05 (supporting context only).",
            "source": base_source["id"],
            "event_date": "2026-10-01",
            "extracted_by": "rules",
        },
    ]
    core.save_trace(trace)
    generic_drafts = core.regenerate(run_id, contact_id="c_linh")
    assert len(generic_drafts) == 1
    gd = generic_drafts[0]
    assert gd["outreach_angle"] == "generic_opener"
    assert gd["signal_strength"] == "none"
    assert gd["signal_strength_label"] == "Light-touch opener"
    assert gd["focus_signal"] is None
    assert gd["facts_used"] == []
    assert "Congratulations" not in gd["text"]
    generic_checks = {c["id"]: c["result"] for c in core.run_checks(run_id, contact_ids=["c_linh"], touch=1)}
    assert generic_checks["sourced_claims"] == "pass"
    assert generic_checks["swap_the_name"] == "warn"

    # Adding an unsourced claim to generic_opener fails sourced_claims
    core.edit_draft(run_id, "c_linh", "email", 1, text=gd["text"] + "\n\nCongrats on your Series C.")
    edited_checks = {c["id"]: c["result"] for c in core.run_checks(run_id, contact_ids=["c_linh"], touch=1)}
    assert edited_checks["sourced_claims"] == "fail"

    # 5. ABM view remains brief-only
    trace = core.load_trace(run_id)
    trace["input"]["view"] = "abm"
    core.save_trace(trace)
    assert core.regenerate(run_id, contact_id="c_linh") == []


def test_regenerate_preserves_pre_upgrade_drafts_without_signal_strength_fields(tmp_path, monkeypatch, warm_sequence):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, trace = warm_sequence()
    for draft in trace["drafts"]:
        for key in ("signal_strength", "signal_strength_label", "outreach_angle"):
            draft.pop(key, None)
    core.save_trace(trace)
    seq_path = tmp_path / "runs" / run_id / "sequence.yml"
    seq_doc = yaml.safe_load(seq_path.read_text(encoding="utf-8"))
    for step in seq_doc["steps"]:
        for key in ("signal_strength", "signal_strength_label", "outreach_angle"):
            step.pop(key, None)
        if step["contact"] == "c_james" and step["touch"] == 1:
            step["status"] = "sent"
    seq_path.write_text(yaml.safe_dump(seq_doc, sort_keys=False, allow_unicode=True), encoding="utf-8")
    regenerated = core.regenerate(run_id, contact_id="c_linh")
    assert regenerated
    saved_trace = core.load_trace(run_id)
    assert all(
        row["signal_strength"] == "strong"
        and row["signal_strength_label"] == "Strong signal"
        and row["outreach_angle"] == "pilot"
        for row in saved_trace["drafts"]
    )
    steps = core.load_sequence(run_id)
    james_steps = [step for step in steps if step["contact"] == "c_james"]
    assert james_steps
    assert any(step["status"] == "sent" for step in james_steps)
    assert all(
        step["signal_strength"] == "strong"
        and step["signal_strength_label"] == "Strong signal"
        and step["outreach_angle"] == "pilot"
        for step in james_steps
    )


def test_congratulatory_warm_intro_passes_approval_checks(tmp_path, monkeypatch, warm_sequence):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, trace = warm_sequence()
    base_source = next(s for s in trace["sources"] if s.get("url") and "example.test" in s["url"])
    funding_fact = {
        "id": "f_funding_warm",
        "claim": "The company closed a Series B funding round.",
        "quote": "The company closed a Series B funding round.",
        "source": base_source["id"],
        "event_date": "2026-11-12",
        "extracted_by": "rules",
    }
    trace["facts"].append(funding_fact)
    trace["evidence"] = [{
        "id": "e_funding", "signal": "funding", "facts": [funding_fact["id"]],
        "independent_sources": 2, "score": 15, "tier": "top", "contacts": ["c_linh"],
        "why_it_matters": "Recent funding.", "suggested_pilot": "Introduce Devin.",
    }]
    core.save_trace(trace)
    monkeypatch.setattr(
        drafts, "model_json",
        lambda _snaps, _spend, _model, _prompt, inputs: {
            "drafts": {
                slot["id"]: {
                    "text": f"Intro for {inputs['target']['name']} ({inputs['target']['title']}).\n\n{{{{fact}}}}\n\n{{{{offer}}}}",
                    "subject": "",
                }
                for slot in inputs["slots"]
            },
        },
    )
    warm = core.regenerate(run_id, contact_id="c_linh")
    intro = next(row for row in warm if row["kind"] == "intro_note")
    assert "Congratulations on the recent funding." in intro["text"]
    checks = {c["id"]: c["result"] for c in core.run_checks(run_id, contact_ids=["c_linh"], touch=intro["touch"])}
    assert checks["sourced_claims"] == "pass"
    # Substituting a non-funding fact fails approval because the funding congrats is no longer backed.
    t = core.load_trace(run_id)
    other_fact = next(f for f in t["facts"] if f["id"] != funding_fact["id"])
    intro_row = next(d for d in t["drafts"] if d["id"] == intro["id"])
    intro_row["facts_used"] = [other_fact["id"]]
    intro_row["text"] = intro_row["text"].replace(funding_fact["claim"], other_fact["claim"])
    core.save_trace(t)
    bad_checks = {c["id"]: c["result"] for c in core.run_checks(run_id, contact_ids=["c_linh"], touch=intro["touch"])}
    assert bad_checks["sourced_claims"] == "fail"


def test_new_role_congrats_not_sent_to_colleague_and_blocked_if_added(tmp_path, monkeypatch, warm_sequence):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    run_id, trace = warm_sequence()
    base_source = next(s for s in trace["sources"] if s.get("url") and "example.test" in s["url"])
    role_fact = {
        "id": "f_role_linh_only",
        "claim": "The company appointed Linh Tran as Chief Technology Officer.",
        "quote": "The company appointed Linh Tran as Chief Technology Officer.",
        "source": base_source["id"],
        "event_date": "2026-11-10",
        "extracted_by": "rules",
    }
    trace["facts"].append(role_fact)
    trace["evidence"] = [{
        "id": "e_new_tech_eng_leader", "signal": "new_tech_eng_leader", "facts": [role_fact["id"]],
        "independent_sources": 1, "score": 6, "tier": "mid", "contacts": ["c_linh"],
        "why_it_matters": "New technology leadership.", "suggested_pilot": "Introduce Devin.",
    }]
    trace["route"] = {"name": "brief_only", "reason": "Not enough evidence to justify outreach now",
                      "actions": ["review_evidence"], "cold_fallback": False}
    core.save_trace(trace)
    monkeypatch.setattr(
        drafts, "model_json",
        lambda _snaps, _spend, _model, _prompt, inputs: {
            "drafts": {slot["id"]: {"text": "{{fact}}\n\n{{offer}}", "subject": ""} for slot in inputs["slots"]},
        },
    )
    colleague = core.regenerate(run_id, contact_id="c_james")
    assert colleague
    assert colleague[0]["outreach_angle"] == "company_news"
    assert "Congratulations on the new role." not in colleague[0]["text"]
    # Even if a draft is tagged new_role for a non-appointee, approval blocks the wrong-person congrats line.
    t = core.load_trace(run_id)
    james_draft = next(d for d in t["drafts"] if d["contact"] == "c_james")
    james_draft["outreach_angle"] = "new_role"
    james_draft["text"] = james_draft["text"].replace("Hi James,\n\n", "Hi James,\n\nCongratulations on the new role.\n\n")
    core.save_trace(t)
    checks = {c["id"]: c["result"] for c in core.run_checks(run_id, contact_ids=["c_james"], touch=1)}
    assert checks["sourced_claims"] == "fail"


@pytest.mark.parametrize("has_clean_report", [True, False])
def test_drafts_skip_mixed_careers_page_text_in_saved_evidence(monkeypatch, warm_sequence, has_clean_report):
    from agent.approval import check_plan

    _, trace = warm_sequence()
    trace.update(mode="live", drafts=[], research_date="2026-12-01")
    trace["route"]["name"] = "direct"
    next(row for row in trace["contacts"] if row["id"] == "c_james")["name"] = "Xijing Dai"
    junk = (
        "ch-airwallex-secures-320-million-new-funding-round-11-billion-valuation-2026-06-26/) "
        "### Featured jobs Find the challenge that’s yours to own. "
        "[View all jobs](https://careers.airwallex.com/jobs/) ## Role ## Team ## Location "
        "Senior Software Engineer ![SG](data:image/svg+xml,<svg>)."
    )
    fact = {**trace["facts"][0], "id": "f_evidence_careers_page", "claim": junk, "quote": junk}
    trace["facts"] = [fact]
    trace["evidence"] = [{**trace["evidence"][0], "id": "e_eng_hiring", "signal": "eng_hiring", "facts": [fact["id"]]}]
    if has_clean_report:
        trace["report_summary"] = {"why_now": [{
            "url": "https://example.test/newsroom/financing", "event_date": "2026-11-24",
            "claim": "The company raised Series H funding.",
        }]}

    def model(snapshots, spend, selected, prompt, inputs):
        assert all((row["fact"] or {}).get("id") != fact["id"] for row in inputs["slots"])
        return model_with_valid_placeholders(snapshots, spend, selected, prompt, inputs)

    monkeypatch.setattr(drafts, "model_json", model)
    rows = drafts.research_drafts(trace, {"max_spend": 5}, contact_id="c_james",
                                  focus_signal="e_eng_hiring", include_linkedin=True)
    assert {row["channel"] for row in rows} == {"email", "linkedin"}
    email = next(row for row in rows if row["channel"] == "email")
    assert email["text"].startswith("Hi Xijing,\n\n")
    assert "Featured jobs" not in email["text"] and "https" not in email["text"]
    assert fact in trace["facts"]
    if has_clean_report:
        assert "The company raised Series H funding." in email["text"]
        assert email["facts_used"][0].startswith("f_outreach_report_")
    else:
        assert email["outreach_angle"] == "generic_opener"
        assert "Is there a recurring ticket you'd want to see Devin take on first?" in email["text"]
        assert not email["facts_used"]

    steps = [{**row, "status": "draft"} for row in rows]
    _, checks = check_plan(trace, steps, ["c_james"], email["touch"], {}, {}, prefer_email=True)
    assert next(row for row in checks if row["id"] == "sourced_claims")["result"] == "pass"

    # The next review also catches bad copy generated before the fix.
    email.update(text=f"Hi Xijing,\n\n{junk}\n\nBest,", facts_used=[fact["id"]])
    _, checks = check_plan(trace, steps, ["c_james"], email["touch"], {}, {}, prefer_email=True)
    assert next(row for row in checks if row["id"] == "sourced_claims")["result"] == "fail"


def test_report_matches_published_bank_clients_using_cited_company_description():
    from agent.crm import matching_customer_cases
    trace = {"input": {"name": "DBS", "domain": "dbs.com"}, "facts": [], "sources": [],
             "business_report": {"sections": {"company": [{"claim": "DBS is a Singapore-based bank.",
                                                            "url": "https://dbs.com/about"}]}}}
    assert {case["name"] for case, _, _ in matching_customer_cases(trace, "")} == {"Itaú", "Nubank"}
