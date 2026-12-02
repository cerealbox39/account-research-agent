import pytest

from agent import core, drafts, outreach_guide
from agent.approval import check_plan


@pytest.mark.parametrize("event,claim", [
    ("1. New role", "Example appointed James Whitfield as Head of Platform."),
    ("2. Funding round", "Example announced a Series H funding round for payments integrations."),
    ("3. New product launch", "Example launched Atlas for small business customers."),
    ("4. New market expansion", "Example expanded into Singapore to serve local businesses."),
    (outreach_guide.NEWS, "Example reported accelerating adoption of its payments API."),
])
def test_event_drives_all_four_touches_and_pre_send_checks(warm_sequence, event, claim):
    _, trace = warm_sequence()
    trace.update(evidence=[], facts=[], drafts=[], research_date="2026-12-01")
    trace["report_summary"] = {"why_now":[{"reason":claim, "url":"https://example.test/news",
                                          "event_date":"2026-11-25"}]}
    rows = drafts.research_drafts(trace, {}, contact_id="c_james")
    assert [(r["day"], r["channel"]) for r in rows] == [(0,"email"), (0,"linkedin"), (3,"email"), (7,"email")]
    assert {r["guide"]["event"] for r in rows} == {event}
    expected = {
        "1. New role": "Congrats on your new role",
        "2. Funding round": "Congrats on Series H!",
        "3. New product launch": "Congrats on launching Atlas!",
        "4. New market expansion": "Congrats on expanding into Singapore!",
        outreach_guide.NEWS: claim,
    }[event]
    for opener in rows[:2]:
        lead = f"I see that {claim}" if event == outreach_guide.NEWS else expected
        assert opener["text"].removeprefix("Hi James,").lstrip().startswith(lead)
    assert all("[" not in r["text"] for r in rows)
    steps = [dict(row, status="scheduled") for row in rows]
    for row in rows:
        _, checks = check_plan(trace, steps, ["c_james"], row["touch"], {}, [])
        assert all(c["result"] == "pass" for c in checks if c["id"] in {"sourced_claims","verified_numbers","hard_rules"})


def test_recent_demo_outranks_older_launch_in_both_openers(warm_sequence):
    _, trace = warm_sequence()
    demo = "Airwallex demonstrated how Claude, AgentOS and its APIs could create corporate cards."
    launch = "Airwallex unveiled Airi for delegated payments."
    trace.update(evidence=[], facts=[], drafts=[], research_date="2026-12-01")
    trace["report_summary"] = {"why_now": [
        {"reason": launch, "url": "https://example.test/airi", "event_date": "2026-06-25"},
        {"reason": demo, "url": "https://example.test/demo", "event_date": "2026-11-12"},
    ]}
    email, linkedin, *_ = drafts.research_drafts(trace, {}, contact_id="c_james")
    for opener in (email, linkedin):
        assert opener["guide"]["event"] == outreach_guide.NEWS
        assert demo in opener["text"]
        assert launch not in opener["text"]


def test_append_email_persists_and_retries_and_stops_after_reply(warm_sequence):
    run_id, trace = warm_sequence()
    cid = "c_james"
    initial = core.load_sequence(run_id, contact_id=cid)
    row = core.append_outreach_email(run_id,cid,10,initial[-1]["touch"])
    assert row["channel"] == "email" and row["day"] == 10
    assert core.append_outreach_email(run_id,cid,10,initial[-1]["touch"])["id"] == row["id"]
    assert len(core.load_sequence(run_id,contact_id=cid)) == len(initial)+1
    core.regenerate(run_id,contact_id=cid)
    assert core.load_sequence(run_id,contact_id=cid)[-1]["day"] == 10
    core.record_outcome(run_id,cid,1,status="sent")
    core.record_outcome(run_id,cid,1,status="replied",reply_tag="Interested")
    with pytest.raises(ValueError, match="paused"):
        core.append_outreach_email(run_id,cid,13,row["touch"])


def test_edit_and_delivery_history_survive_add_email_on_legacy_run(warm_sequence):
    run_id, trace = warm_sequence()
    cid = "c_james"
    for row in trace["drafts"]:
        row.pop("guide", None)
        if row["contact"] == cid:
            row["text"] += "\n\nPreviously saved edit."
    core.save_trace(trace)
    core.record_outcome(run_id, cid, 1, status="sent")
    before = core.load_trace(run_id)["drafts"]
    steps = core.load_sequence(run_id, contact_id=cid)

    added = core.append_outreach_email(run_id, cid, 11, max(s["touch"] for s in steps))

    assert added["guide"]["block"] == "Follow-up"
    assert [r for r in core.load_trace(run_id)["drafts"] if r["id"] != added["id"]] == before
    assert core.load_sequence(run_id, contact_id=cid)[0]["status"] == "sent"


def test_event_does_not_congratulate_the_wrong_person_or_call_earnings_a_launch():
    assert outreach_guide.event_for("Alex Tan appointed Robin to lead engineering.", "Alex Tan") == outreach_guide.NEWS
    assert outreach_guide.event_for("Example released its annual results.", "Alex Tan") == outreach_guide.NEWS



def test_writing_pass_uses_feedback_and_pre_send_checks(warm_sequence, monkeypatch):
    from agent import outreach_writer as writer

    _, trace = warm_sequence()
    trace.update(mode="live", evidence=[], facts=[], drafts=[], research_date="2026-12-01")
    trace["report_summary"] = {"why_now": [{"reason": "Example announced Series H funding for payments integrations.",
        "url": "https://example.test/news", "event_date": "2026-11-25"}]}
    prefs = dict(drafts.settings_for(), tone="direct", subject_mode="templated",
                 instructions={"1": "Ask which integration to test."})
    monkeypatch.setattr(drafts, "settings_for", lambda: prefs)
    monkeypatch.setattr(writer, "_live_keys", lambda *_: {"OPENAI_API_KEY": "test"})
    monkeypatch.setattr(outreach_guide, "matched_proof", lambda *args, **kwargs: None)
    proposed = "Hi James,\n\nCongrats on Series H! Which integration would you test first?\n\nBest,"
    def respond(snapshots, spend, key, prompt, payload):
        if "revision_notes" in payload:
            assert "d_c_james_01" not in payload["touches"]
            return {}
        if prompt == writer.LINKEDIN_WRITE:
            assert len(payload["touches"]) == 1
            return {}
        first, fourth, seventh = payload["touches"]
        assert payload["preferences"]["tone"] == "direct"
        assert payload["touches"][first]["step_instruction"] == "Ask which integration to test."
        assert payload["active_rules"]["hard"]
        if prompt in (writer.VERIFY, writer.LINKEDIN_REVIEW):
            assert seventh not in payload["proposals"]
            return {first: True, fourth: False}
        return {first: {"subject": "Alternate", "text": proposed},
                fourth: {"subject": "Alternate", "text": "An unsupported assertion."},
                seventh: {"subject": "Alternate", "text": "A new 999% gain."}}
    monkeypatch.setattr(writer, "openai_json", respond)
    rows = drafts.research_drafts(trace, {}, contact_id="c_james")
    assert rows[0]["text"] == proposed and rows[0]["subject"] != "Alternate"
    assert all("writing_pass" not in row for row in rows[1:])
    _, checks = check_plan(trace, [dict(row, status="scheduled") for row in rows], ["c_james"], 1, {}, [])
    assert all(c["result"] == "pass" for c in checks if c["id"] in {"sourced_claims","verified_numbers","hard_rules"})


def test_bank_email_uses_sidebar_reason_and_documented_bank_win(warm_sequence):
    _, trace = warm_sequence()
    trace["input"].update(name="DBS", domain="dbs.com")
    trace.update(evidence=[], facts=[], drafts=[], research_date="2026-12-01")
    reason = "DBS signed an agreement to train staff in AI and redesign jobs."
    trace["report_summary"] = {"why_now": [{"claim": "Raw source extract " * 60, "reason": reason,
        "url": "https://dbs.com/news/skills", "event_date": "2026-08-24"}],
        "pain_points": [{"inference": "The credit-assessment tool rollout may require continued review.",
                         "url": "https://dbs.com/news/rollout"}]}
    first, linkedin, *_ = drafts.research_drafts(trace, {}, contact_id="c_james")
    assert reason in linkedin["text"] and len(linkedin["text"]) <= 300
    proof_line = outreach_guide.proof_sentence(first["proof"]["name"], first["proof"]["published_metric"], first["guide"])
    assert proof_line in linkedin["text"]
    assert reason in first["text"]
    assert first["guide"]["topic"] == "regression testing"
    assert first["proof"]["name"] in {"Nubank", "Itaú"}
    assert proof_line in first["text"]
    assert first["proof"]["url"].startswith("https://devin.ai/customers/")


def test_opening_eugenes_cached_email_refreshes_only_untouched_opener_once(warm_sequence, monkeypatch):
    run_id, trace = warm_sequence()
    cid = "c_james"
    next(c for c in trace["contacts"] if c["id"] == cid).update(name="Eugene Huang", title="CIO")
    trace.update(mode="live", evidence=[], facts=[], research_date="2026-12-01")
    trace["input"].update(name="DBS", domain="dbs.com")
    claim = "DBS rolled out its credit-assessment tool to about 1,500 relationship and credit risk managers."
    trace["report_summary"] = {"why_now": [{"reason": claim, "url": "https://dbs.com/news/credit",
                                            "event_date": "2026-08-19"}]}
    opener = next(r for r in trace["drafts"] if r["contact"] == cid and r["kind"] == "first_email")
    # Keep the existing step identity consistent with the saved contact name.
    opener.update(recipient="Eugene Huang", subject="A small maintenance pilot", text="Generic copy.", facts_used=[])
    opener.update(original={k: opener[k] for k in ("text", "subject", "facts_used")})
    opener["guide"].pop("revision")
    core.save_trace(trace)
    from agent import run
    from agent.evidence import evidence_facts
    drafts.write_sequence(run.trace_path(run_id).with_name("sequence.yml"), trace, "dry_run")
    before = {r["id"]: r for r in core.load_trace(run_id)["drafts"] if r["id"] != opener["id"]}
    monkeypatch.setattr(drafts.outreach_writer, "_live_keys", lambda *args: {})
    assert cid in outreach_guide.stale_openers(trace, core.load_sequence(run_id))
    core.regenerate(run_id, contact_id=cid, only_if_missing=True)
    saved = core.load_trace(run_id)
    after = {r["id"]: r for r in saved["drafts"]}
    fresh = after.pop(opener["id"])
    assert after == before and claim in fresh["text"]
    assert fresh["proof"]["name"] in {"Itaú", "Nubank"}
    assert fresh["proof"]["fact_id"] in evidence_facts(saved)
    assert cid not in outreach_guide.stale_openers(saved, core.load_sequence(run_id))
    monkeypatch.setattr(core, "research_drafts", lambda *args, **kwargs: pytest.fail("Unnecessary regeneration"))
    core.regenerate(run_id, contact_id=cid, only_if_missing=True)


def test_opening_a_saved_run_preserves_manual_and_delivered_openers(warm_sequence):
    run_id, trace = warm_sequence()
    trace["mode"] = "live"
    for row in trace["drafts"]:
        row["guide"].pop("revision")
        if row["contact"] == "c_james":
            row["text"] += " An edit."
    steps = core.load_sequence(run_id)
    for step in steps:
        if step["contact"] != "c_james":
            step["status"] = "sent"
    assert outreach_guide.stale_openers(trace, steps) == {}


def test_lint_rewrites_only_rejected_copy_and_verifies_it_again(warm_sequence, monkeypatch):
    from agent import outreach_writer as writer
    _, trace = warm_sequence()
    trace.update(mode="live", facts=[], evidence=[], drafts=[])
    monkeypatch.setattr(writer, "_live_keys", lambda *_: {"OPENAI_API_KEY": "test"})
    monkeypatch.setattr(outreach_guide, "matched_proof", lambda *args, **kwargs: None)
    attempts = []

    def respond(snapshots, spend, key, prompt, payload):
        assert payload["title"] and payload["role_guidance"]
        first = "d_c_james_01"
        retry = "revision_notes" in payload
        if retry:
            assert list(payload["touches"]) == [first]
            assert payload["revision_notes"][first]["fix"] == "Connect the task to the closing question."
        if prompt in (writer.VERIFY, writer.LINKEDIN_REVIEW):
            return {k: "Connect the task to the closing question." if k == first and not retry else True
                    for k in payload["proposals"]}
        attempts.append(retry)
        proposals = {}
        for k, v in payload["touches"].items():
            text = "Hi James,\n\nWhich maintenance ticket would you try first?\n\nBest," if retry else v["text"]
            if v["channel"] == "linkedin":
                text = "Which engineering task is on your list?"
            proposals[k] = {"subject": v["subject"], "text": text}
        return proposals

    monkeypatch.setattr(writer, "openai_json", respond)
    first, linkedin, *_ = drafts.research_drafts(trace, {}, contact_id="c_james")
    assert attempts == [False, True, False]
    assert "Which maintenance ticket would you try first?" in first["writing_pass"]["text"]
    assert linkedin["writing_pass"]["subject"] == ""

def test_linkedin_echo_is_never_marked_polished(warm_sequence, monkeypatch):
    from agent import outreach_writer as writer
    _, trace = warm_sequence()
    trace["mode"] = "live"
    monkeypatch.setattr(writer, "_live_keys", lambda *_: {"OPENAI_API_KEY": "test"})
    def echo(snapshots, spend, key, prompt, payload):
        if prompt in (writer.VERIFY, writer.LINKEDIN_REVIEW):
            return dict.fromkeys(payload["proposals"], True)
        return payload["touches"]
    monkeypatch.setattr(writer, "openai_json", echo)
    _, linkedin, *_ = drafts.research_drafts(trace, {}, contact_id="c_james")
    assert "writing_pass" not in linkedin
    assert "Rewrite the announcement" in linkedin["writing_notice"]


def test_retry_only_rewrites_the_selected_unsent_linkedin_note(warm_sequence, monkeypatch):
    run_id, trace = warm_sequence()
    trace["mode"] = "live"
    note = next(r for r in trace["drafts"] if r["contact"] == "c_james" and r["kind"] == "linkedin_note")
    note["writing_notice"] = "Prior review failed."
    core.save_trace(trace)
    before = [r for r in trace["drafts"] if r["id"] != note["id"]]
    monkeypatch.setattr(drafts.outreach_writer, "_live_keys", lambda *_: {})
    core.regenerate(run_id, contact_id="c_james", retry_note=note["id"])
    saved = core.load_trace(run_id)["drafts"]
    assert [r for r in saved if r["id"] != note["id"]] == before
    assert next(r for r in saved if r["id"] == note["id"])["writing_attempt"] == 2


def test_singapore_greeting_and_independent_linkedin_review(warm_sequence, monkeypatch):
    from agent import outreach_writer as writer
    from agent.contacts import greeting_name
    assert greeting_name("Eugene Huang") == "Eugene"
    assert greeting_name("Tan Su Shan", "Su Shan") == "Su Shan"
    assert greeting_name("Tan Su Shan") == "Tan Su Shan"
    _, trace = warm_sequence()
    trace.update(mode="live", facts=[], evidence=[], drafts=[])
    next(c for c in trace["contacts"] if c["id"] == "c_james")["name"] = "Soh Kian Tiong"
    monkeypatch.setattr(writer, "_live_keys", lambda *_: {"OPENAI_API_KEY": "test"})
    monkeypatch.setattr(outreach_guide, "matched_proof", lambda *args, **kwargs: None)
    reviews = []
    def respond(snapshots, spend, key, prompt, payload):
        if prompt in (writer.PROMPT, writer.VERIFY):
            assert all(t["channel"] == "email" for t in payload["touches"].values())
            return {}
        assert payload["greeting_name"] == "Kian Tiong"
        ident, = payload["touches"]
        if prompt == writer.LINKEDIN_REVIEW:
            reviews.append(payload["proposals"][ident]["text"])
            return {ident: True}
        name = "Kian Tiong" if "revision_notes" in payload else "Soh"
        return {ident: {"text": f"Hi {name}, which platform ticket would you prioritise?"}}
    monkeypatch.setattr(writer, "openai_json", respond)
    email, note, *_ = drafts.research_drafts(trace, {}, contact_id="c_james")
    assert email["text"].startswith("Hi Kian Tiong,")
    assert reviews == [note["writing_pass"]["text"]]
    assert note["text"].startswith("Hi Kian Tiong,")


def test_generic_followup_rewrite_falls_back_to_distinct_pain_and_action(warm_sequence, monkeypatch):
    from agent import outreach_writer as writer
    _, trace = warm_sequence()
    trace["mode"] = "live"
    monkeypatch.setattr(writer, "_live_keys", lambda *_: {"OPENAI_API_KEY": "test"})
    def generic(snapshots, spend, key, prompt, payload):
        if prompt in (writer.VERIFY, writer.LINKEDIN_REVIEW):
            assert all(payload["touches"][k]["day"] not in (3, 7) for k in payload["proposals"])
            return dict.fromkeys(payload["proposals"], True)
        return {k: {"subject": "A quick question", "text": "Could Devin help your team?"}
                for k in payload["touches"]}
    monkeypatch.setattr(writer, "openai_json", generic)
    _, _, second, third = drafts.research_drafts(trace, {}, contact_id="c_james")
    paragraphs = [r["text"].split("\n\n")[1] for r in (second, third)]
    assert paragraphs[0] != paragraphs[1]
    assert "15 minutes this week" in second["text"]
    assert len(third["text"].split("\n\n")) == 3 and paragraphs[1].endswith("?")
    assert all("writing_pass" not in r for r in (second, third))


def test_same_signal_produces_different_questions_and_blocks_name_swaps(warm_sequence):
    from agent import outreach_writer

    _, trace = warm_sequence()
    trace.update(evidence=[], facts=[], drafts=[], research_date="2026-12-01")
    trace["report_summary"] = {"why_now": [{"reason": "Example launched Atlas for payments.",
        "url": "https://example.test/atlas", "event_date": "2026-11-20"}]}
    owner = next(c for c in trace["contacts"] if c["id"] == "c_james")
    owner.update(title="Head of Platform Engineering", centre="engineering_platform")
    chief = dict(owner, id="chief", name="Dana Example", title="Chief Technology Officer", centre="executive_sponsor")
    trace["contacts"].append(chief)
    first = drafts.research_drafts(trace, {}, contact_id=owner["id"])[0]
    second = drafts.research_drafts(trace, {}, contact_id=chief["id"])[0]
    assert first["guide"]["trigger"] == second["guide"]["trigger"]
    assert not outreach_writer.duplicate_recipient_copy(second, second["text"], [first])
    swapped = first["text"].replace("Hi James,", "Hi Dana,")
    assert outreach_writer.duplicate_recipient_copy(second, swapped, [first])
    second["text"] = swapped
    trace["mode"] = "live"
    _, checks = check_plan(trace, [dict(second, status="scheduled")], ["chief"], 1, {}, [])
    assert next(c for c in checks if c["id"] == "swap_the_name")["result"] == "fail"


def test_writers_get_only_the_recipients_named_product_evidence(warm_sequence):
    _, trace = warm_sequence()
    url = "https://example.test/engineering"
    trace["ai_overview"] = {"sections": {"leadership": [
        {"claim": "Alex May leads the checkout API team.", "url": url},
        {"claim": "Jo Tan leads the legacy migration programme.", "url": url},
    ]}}
    for name, expected in (("Alex May", "integration"), ("Jo Tan", "migration")):
        spec, _ = outreach_guide.select_context(trace, {"name": name, "title": "Engineering Director"}, [], {})
        assert spec["topic"] == expected
        [item] = spec["recipient_evidence"]
        assert item["claim"].startswith(name) and item["url"] == url


def test_legacy_followups_reopen_with_a_use_case_impact_and_link(warm_sequence, monkeypatch):
    run_id, trace = warm_sequence()
    trace.update(mode="live", research_date="2026-12-01")
    trace["report_summary"] = {"why_now": [{"reason": "Example launched a payments API.",
        "url": "https://example.test/api", "event_date": "2026-11-12"}]}
    contact = "c_james"
    old = [d for d in trace["drafts"] if d["contact"] == contact and d["kind"] == "follow_up"]
    for row, template in zip(old, ("T02_email2_new_angle", "T03_email3_better_offer"), strict=True):
        row.pop("guide")
        row.update(template_id=template, proof=None)
        row["text"] = row["original"]["text"] = "Would a short task list be more useful?"
    core.save_trace(trace)
    monkeypatch.setattr(drafts.outreach_writer, "_live_keys", lambda *_: {})
    rows = core.regenerate(run_id, contact_id=contact, only_if_missing=True)
    fresh = [d for d in rows if d["kind"] == "follow_up"]
    assert [d["id"] for d in fresh] == [d["id"] for d in old]
    assert [d["day"] for d in fresh] == [3, 7]
    saved = core.load_trace(run_id)
    assert fresh[1]["proof"] is None
    for d in fresh[:1]:
        assert "Devin could" in d["text"] and d["text"].count("?") == 1
        assert f"{d['proof']['name']} ({d['proof']['url']})" in d["text"]
        assert d["text"].count(d["proof"]["url"]) == 1
        assert d["proof"]["name"] in d["text"] and d["proof"]["published_metric"]
        _, checks = check_plan(saved, core.load_sequence(run_id), [contact], d["touch"], {}, [])
        assert next(c for c in checks if c["id"] == "sourced_claims")["result"] == "pass"
    bad = next(d for d in saved["drafts"] if d["id"] == fresh[0]["id"])
    bad["text"] = bad["text"].replace(bad["proof"]["url"], "")
    _, checks = check_plan(saved, core.load_sequence(run_id), [contact], bad["touch"], {}, [])
    assert next(c for c in checks if c["id"] == "sourced_claims")["result"] == "fail"


def test_edit_preserves_rich_body_and_plain_links_for_delivery(warm_sequence):
    import base64
    from email import message_from_bytes
    from agent import gmail
    from agent.draft_format import draft_bodies

    run_id, trace = warm_sequence()
    row = next(r for r in trace["drafts"] if r["kind"] == "first_email")
    greeting, rest = row["text"].split("\n", 1)
    runs = [{"text": greeting[:2]}, {"text": greeting[2:], "bold": True, "italic": True, "underline": True,
             "href": "https://example.org/story"}, {"text": "\n" + rest}]
    plain, html = draft_bodies(runs)
    args = (run_id, row["contact"], row["channel"], row["touch"])
    def checks_for(snapshot):
        return check_plan(snapshot, core.load_sequence(run_id), [row["contact"]], row["touch"], {}, [])[1]

    original_checks = checks_for(trace)
    core.edit_draft(*args, text=plain, formatting=runs)
    saved = next(r for r in core.load_trace(run_id)["drafts"] if r["id"] == row["id"])
    assert saved["formatting"] == runs and saved["text"] == plain
    assert checks_for(core.load_trace(run_id)) == original_checks
    message = message_from_bytes(base64.urlsafe_b64decode(gmail._mime("rep@example.org", "Test", plain, html)["raw"]))
    assert [part.get_content_type() for part in message.get_payload()] == ["text/plain", "text/html"]
    assert '<a href="https://example.org/story"><u><em><strong>' in html
    with pytest.raises(ValueError):
        core.edit_draft(*args, text=plain, formatting=[{"text": plain, "href": "javascript:invalid"}])
    with pytest.raises(ValueError):
        core.edit_draft(*args, text=plain, formatting=[{"text": "Different body"}])
    assert "formatting" not in core.edit_draft(*args, text=row["text"], formatting=[])


def test_sponsor_outcome_and_presend_pilot_lint(warm_sequence):
    from agent.cold_email import sponsor_impact_issue

    _, trace = warm_sequence()
    contact = next(c for c in trace["contacts"] if c["id"] == "c_james")
    contact["title"] = "Chief Technology Officer"
    rows = drafts.research_drafts(trace, {}, contact_id=contact["id"])
    assert "engineering capacity" in rows[0]["text"]
    assert all(not sponsor_impact_issue(r["text"]) for r in rows)
    assert not sponsor_impact_issue("A customer ran a pilot. Which roadmap priority needs more capacity?")
    rows[0]["text"] += "\nWould you try a scoped pilot?"
    steps = [dict(r, status="scheduled") for r in rows]
    _, checks = check_plan(trace, steps, [contact["id"]], 1, {}, {})
    assert any(c["id"] == "hard_rules" and c["result"] == "fail" and "sponsor" in c["detail"] for c in checks)


@pytest.mark.parametrize("day,body", [
    (3, "Here is a new angle.\nWould that be useful?"),
    (3, "Free for 15 minutes this week?"),
    (7, "Is migration a priority?\nWould a meeting help?"),
    (7, "Would you have 15 minutes this week?"),
])
def test_rejects_wrong_followup_format(warm_sequence, day, body):
    _, trace = warm_sequence()
    rows = drafts.research_drafts(trace, {}, contact_id="c_james")
    row = next(row for row in rows if row["day"] == day)
    assert row["subject"] == rows[0]["subject"]
    assert outreach_guide.cadence_issue(row, f"Hi James,\n\n{body}\n\nBest,")


def test_live_linkedin_approval_requires_the_reviewed_text(warm_sequence, monkeypatch):
    from agent import outreach_writer
    from agent.evidence import evidence_facts

    _, trace = warm_sequence()
    trace["mode"] = "live"
    monkeypatch.setattr(outreach_writer, "_live_keys", lambda *_: {})
    rows = drafts.research_drafts(trace, {}, contact_id="c_james")
    note = next(row for row in rows if row["channel"] == "linkedin")
    steps = [dict(row, status="scheduled") for row in rows]

    def blocked():
        _, checks = check_plan(trace, steps, ["c_james"], note["touch"], {}, [])
        return any(c["id"] == "linkedin_review" and c["result"] == "fail" for c in checks)

    assert blocked()
    note["writing_pass"] = dict(subject="", text=note["text"], source_signature=outreach_writer.signature(note, evidence_facts(trace)))
    assert not blocked()
    note["text"] += " Edited."
    assert blocked()


def test_sponsor_funding_starter_survives_role_guidance_and_rejects_dateline(warm_sequence):
    _, trace = warm_sequence()
    contact = next(c for c in trace["contacts"] if c["id"] == "c_james")
    contact.update(title="Chief Technology Officer", centre="executive_sponsor")
    trace.update(drafts=[], facts=[], evidence=[], research_date="2026-11-30")
    claim = "On November 25, Example announced a Series H round and said the funding would accelerate payments development."
    trace["report_summary"] = {"why_now": [{"reason": claim, "event_date": "2026-11-25", "url": "https://example.test/round"}]}
    email, note, *_ = drafts.research_drafts(trace, {}, contact_id="c_james")
    for row in (email, note):
        assert row["text"].removeprefix("Hi James,").lstrip().startswith("Congrats on Series H!")
        assert outreach_guide.cadence_issue(row, row["text"].replace("Congrats on Series H!", claim))
    assert "accelerate payments development" in email["text"]
    assert "engineering capacity" in email["text"]
    assert "pilot" not in email["text"]


@pytest.mark.parametrize("dateline", ["On November 12, 2026,", "On 12 November 2026,", "2026-11-12 —", "On 12/11/2026,"])
def test_news_dateline_is_for_ranking_only(warm_sequence, dateline):
    _, trace = warm_sequence()
    trace.update(drafts=[], facts=[], evidence=[], research_date="2026-12-01")
    event = "Airwallex described a demo connecting Claude through AgentOS."
    trace["report_summary"] = {"why_now": [{"reason": f"{dateline} {event}", "event_date": "2026-11-12",
                                           "url": "https://example.test/demo"}]}
    for row in drafts.research_drafts(trace, {}, contact_id="c_james")[:2]:
        assert event in row["text"] and dateline not in row["text"]
        assert outreach_guide.cadence_issue(row, row["text"].replace(event, f"{dateline} {event}"))
    assert trace["report_summary"]["why_now"][0]["event_date"] == "2026-11-12"


@pytest.mark.parametrize("kind,channel", [("first_email", "email"), ("linkedin_note", "linkedin")])
def test_opening_touch_lints_the_first_sentence_after_the_greeting(kind, channel):
    row = {"recipient": "Jacob Dai", "kind": kind, "channel": channel,
           "guide": {"revision": 14, "trigger": "news", "block": "Day 0 · Email 1"}}
    def issue(opening):
        return outreach_guide.cadence_issue(row, f"Hi Jacob,\n\n{opening}\n\nBest,")
    assert issue("DBS and Stripe are exploring agentic AI. I noticed your latest release.")
    assert not issue("I see that DBS and Stripe are exploring agentic AI.")
    assert not issue("DBS’s work with Stripe caught my eye.")


def test_feedback_signal_count_and_length_with_sparse_research(warm_sequence, monkeypatch):
    _, trace = warm_sequence()
    trace.update(evidence=[], facts=[], drafts=[], research_date="2026-12-01")
    trace["report_summary"] = {"why_now": [{"reason": "Example demonstrated payment integration tests.",
        "url": "https://example.test/news", "event_date": "2026-11-25"}]}
    prefs = dict(drafts.settings_for(), length="short", include_case_studies=False, email_signals=2)
    monkeypatch.setattr(drafts, "settings_for", lambda: prefs)
    short = drafts.research_drafts(trace, {}, contact_id="c_james")[0]
    assert "fewer than two" in short["preference_notice"]
    assert len(short["facts_used"]) == 1 and not short["proof"]
    prefs["length"] = "standard"
    standard = drafts.research_drafts(trace, {}, contact_id="c_james")[0]
    assert standard["word_count"] > short["word_count"]


def test_live_reviewer_cannot_approve_omitted_signal_or_unwanted_case(warm_sequence, monkeypatch):
    from agent import outreach_writer

    _, trace = warm_sequence()
    trace.update(mode="live", evidence=[], facts=[], drafts=[], research_date="2026-12-01")
    trace["report_summary"] = {"why_now": [
        {"reason": "Example expanded payment testing across its platform.", "url": "https://example.test/pay", "event_date": "2026-11-22"},
        {"reason": "Example introduced automated dispute reviews.", "url": "https://example.test/review", "event_date": "2026-11-20"}]}
    prefs = dict(drafts.settings_for(), include_case_studies=False, email_signals=2)
    monkeypatch.setattr(drafts, "settings_for", lambda: prefs)
    monkeypatch.setattr(outreach_writer, "_live_keys", lambda *_: {"OPENAI_API_KEY": "test"})
    attempts = []
    def respond(snapshots, spend, key, prompt, payload):
        assert payload["preferences"]["include_case_studies"] is False
        if "proposals" in payload:
            return {k: True for k in payload["proposals"]}
        for ident, touch in payload["touches"].items():
            if touch.get("required_account_signals"):
                attempts.append(touch)
                body = ("I see that Example expanded payment testing." if len(attempts) == 1 else
                        "I see that Example expanded payment testing and introduced dispute reviews. EBANX uses Devin.")
                return {ident: {"text": f"Hi James,\n\n{body}\n\nWould this be useful?\n\nBest,", "subject": "Testing"}}
        return {}
    monkeypatch.setattr(outreach_writer, "openai_json", respond)
    first = drafts.research_drafts(trace, {}, contact_id="c_james")[0]
    assert len(attempts) == 2 and all(len(t["required_account_signals"]) == 2 for t in attempts)
    assert not first.get("writing_pass") and "EBANX" not in first["text"]
    assert "dispute reviews" in first["text"] and "payment testing" in first["text"]


def test_product_expansion_is_not_a_geographic_market():
    from agent.outreach_guide import NEWS, cadence_issue, event_for

    assert event_for("Figma expanded into AI-assisted building tools.", "Marcel") == NEWS
    for channel in ("email", "linkedin"):
        row = {"guide": {"event": NEWS}, "channel": channel}
        assert cadence_issue(row, "Hi Marcel, Congrats on expanding into AI-assisted!")


def test_indonesian_news_opener_checks_the_first_sentence():
    row = {"recipient": "Derrick Goh", "kind": "first_email", "guide": {"language": "id", "trigger": "signal"}}
    for opener in ("Saya baru saja membaca bahwa DBS bekerja sama dengan Stripe.",
                   "Kerja sama DBS dengan Stripe menarik perhatian saya."):
        assert not outreach_guide.bare_news_opener(row, f"Halo Derrick,\n\n{opener}")
    assert "Saya melihat" in outreach_guide.cadence_issue(row, "Halo Derrick, DBS bekerja sama dengan Stripe. Bagaimana menurut Anda?")
