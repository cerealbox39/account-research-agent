"""Brie's 3 Dec decisions: caps from preferences, banned words, source labels, ICP branch,
leader decay, contact list, live proof, and the send gate (no send if lint fails)."""
from copy import deepcopy

import pytest

from lint.check import check_record
from lint.drafting import lint_draft
from lint.dry_run import ACCOUNT, PEOPLE, catalog, run_dry_run
from lint.feedback import apply_feedback
from lint.packet import lint_claims
from lint.people import bucket_for_title, contact_list, lint_people
from lint.prefs import fresh_preferences
from lint.qualify import leader_weight, qualify_candidate
from lint.runlog import render
from lint.send import draft_hash, record_sent, send_gate
from lint.sequence import apply_reply, classify_reply, due_steps

REPORT = run_dry_run()


def _lint(draft, *, account=ACCOUNT, prefs=None, facts=None, rules=None):
    return lint_draft(
        draft, facts=facts or REPORT["claims"], signals=REPORT["signals"], people=PEOPLE, rules=rules or [],
        catalog=catalog(), account=account, use_cases=draft.get("use_cases") or ["integration", "software delivery"],
        context=draft.get("context") or "payment agentic", preferences=prefs,
    )


def _final(draft_id):
    return deepcopy(next(row for row in REPORT["final_drafts"] if row["id"] == draft_id))


def _record():
    claims = deepcopy(REPORT["claims"])
    drafts = [deepcopy(row) for row in REPORT["final_drafts"]]
    for row in drafts:  # a live record carries each draft's use cases and context
        row.setdefault("use_cases", ["integration", "software delivery"])
        row.setdefault("context", "payment agentic")
    return {
        "schema_version": 2,
        "account": deepcopy(ACCOUNT),
        "claims": claims,
        "people": deepcopy(PEOPLE),
        "signals": deepcopy(REPORT["signals"]),
        "hypotheses": [{"id": "h", "ownership": "confirmed", "remit_fact_id": "c_derrick", "team_evidence_ids": [], "verify_next": "Open a Group Technology job post."}],
        "selected_contacts": [{"id": "p_derrick", "selected_by": "rep"}, {"id": "p_eugene", "selected_by": "rep"}],
        "proof_search": [
            {"source": "devin_customers", "url": "https://devin.ai/customers", "date": "2026-12-03", "status": "ok"},
            {"source": "web_search", "query": "Devin DBS", "date": "2026-12-03", "status": "empty"},
        ],
        "drafts": drafts,
        "send_queue": [],
    }


PREFS = REPORT["preferences"]
RULES = REPORT["rules"]


# Length caps come from preferences

def test_first_email_floor_and_cap_come_from_preferences():
    draft = REPORT["draft_v3"]
    assert _lint(draft, prefs=PREFS) == []
    tight = deepcopy(PREFS)
    tight["lengths"] = {**tight["lengths"], "first_email_max_words": 50}
    assert any("standing cap is 50" in e for e in _lint(draft, prefs=tight))
    high_floor = deepcopy(PREFS)
    high_floor["lengths"] = {**high_floor["lengths"], "first_email_min_words": 75}
    assert any("minimum is 75" in e for e in _lint(draft, prefs=high_floor))


def test_day3_day7_linkedin_caps_come_from_preferences():
    prefs = deepcopy(PREFS)
    prefs["lengths"] = {**prefs["lengths"], "day3_max_words": 20, "day7_max_words": 10, "connection_note_max_chars": 100}
    assert any("Day 3 body" in e for e in _lint(_final("d_day3"), prefs=prefs))
    assert any("Day 7 body" in e for e in _lint(_final("d_day7"), prefs=prefs))
    assert any("LinkedIn note is" in e for e in _lint(_final("d_li"), prefs=prefs))
    message = {**_final("d_li"), "id": "d_msg", "kind": "linkedin_message", "text": _final("d_li")["text"] + " extra" * 40}
    assert any("LinkedIn message is" in e and "cap is 70" in e for e in _lint(message, prefs=PREFS))


def test_a_raised_cap_from_setup_supersedes_an_old_cap_rule():
    prefs, rules, claims, _ = apply_feedback(PREFS, RULES, REPORT["claims"], {
        "id": "fb_len", "kind": "preference", "text": "First emails can go to 120 words.",
        "set": {"lengths": {"first_email_max_words": 120}},
    })
    assert prefs["lengths"]["first_email_max_words"] == 120
    assert all(not row["enabled"] for row in rules if row["text"] == "first emails under 80 words")
    long = deepcopy(REPORT["draft_v2"])  # 80 words, failed the 79 cap
    assert not any("standing cap" in e for e in _lint(long, prefs=prefs, rules=rules))


# Banned words and exclamation marks

@pytest.mark.parametrize("phrase", ["leveraging", "Unlock", "seamlessly", "circling back", "hop on a call", "I noticed you’re hiring"])
def test_banned_words_fail_with_inflections(phrase):
    draft = deepcopy(REPORT["draft_v3"])
    draft["text"] = draft["text"].replace("Devin could help free up", f"{phrase} Devin could help free up")
    assert any(e.startswith("Banned phrase") for e in _lint(draft, prefs=PREFS))


def test_no_exclamation_marks_in_text_or_subject():
    draft = deepcopy(REPORT["draft_v3"])
    draft["text"] = draft["text"].replace("engineering capacity.", "engineering capacity!")
    assert "No exclamation marks." in _lint(draft, prefs=PREFS)
    draft = deepcopy(REPORT["draft_v3"])
    draft["subject"] = "Capacity at DBS!"
    assert "No exclamation marks." in _lint(draft, prefs=PREFS)


# Source labels

def test_link_only_cannot_back_a_claim_and_labels_are_required():
    facts = deepcopy(REPORT["claims"])
    next(row for row in facts if row["id"] == "c_stripe")["source_label"] = "link-only"
    errors = _lint(REPORT["draft_v3"], prefs=PREFS, facts=facts)
    assert any("c_stripe is labelled link-only" in e for e in errors)
    unlabelled = [{**facts[0], "source_label": None}]
    assert any("source_label" in e for e in lint_claims(unlabelled))


# ICP branch

def test_mid_fit_drops_the_figure_and_names_a_pilot_task():
    mid = {**ACCOUNT, "fit": "mid", "fit_reason": "Bank, but no named migration and no close public customer."}
    assert any("no case-study figure" in e for e in _lint(REPORT["draft_v3"], account=mid, prefs=PREFS))
    eugene = deepcopy(next(row for row in REPORT["final_drafts"] if row["id"] == "d_eugene"))
    eugene["text"] = "\n".join((
        "Hi Eugene,", "",
        "I see that DBS and Stripe are exploring agentic AI capabilities for customers.", "",
        "If the platform teams you run take that integration work, Devin could take one scoped integration ticket "
        "as a short pilot, and your engineers review every pull request before anything merges.", "",
        "Teams usually start with a single service so the result is easy to judge against the current plan.", "",
        "Which platform change would you want reviewed first?", "", "Best,",
    ))
    eugene["fact_ids"] = ["c_stripe", "c_eugene"]
    assert _lint(eugene, account=mid, prefs=PREFS) == []
    no_task = deepcopy(eugene)
    no_task["text"] = no_task["text"].replace("Devin could take one scoped integration ticket as a short pilot", "Devin could help the team").replace("start with a single service so the result is easy", "start small so results are easy")
    assert any("Name a pilot task" in e for e in _lint(no_task, account=mid, prefs=PREFS))


def test_missing_fit_blocks_an_opener():
    no_fit = {k: v for k, v in ACCOUNT.items() if k not in {"fit", "fit_reason"}}
    assert any("Set account.fit" in e for e in _lint(REPORT["draft_v3"], account=no_fit, prefs=PREFS))


# Live proof every run

def test_proof_must_be_fetched_in_this_run():
    facts = deepcopy(REPORT["claims"])
    next(row for row in facts if row["id"] == "c_ebanx")["date_checked"] = "2026-11-20"
    assert any("not checked in this run" in e for e in _lint(REPORT["draft_v3"], prefs=PREFS, facts=facts))
    draft = deepcopy(REPORT["draft_v3"])
    draft["fact_ids"] = [f for f in draft["fact_ids"] if f != "c_ebanx"]
    assert any("verify before use" in e for e in _lint(draft, prefs=PREFS))


def test_record_needs_the_devin_customers_fetch_and_the_web_search():
    record = _record()
    assert check_record(record, RULES, PREFS) == []
    record["proof_search"] = [row for row in record["proof_search"] if row["source"] != "web_search"]
    assert any("Devin <company>" in e for e in check_record(record, RULES, PREFS))


# Leader decay and CISO

def test_leader_decay_matches_the_spec():
    assert [leader_weight(d) for d in (0, 60, 61, 90, 91, 120, 150, 180, 181)] == [1.0, 1.0, 0.5, 0.5, 0.25, 0.25, 0.125, 0.0625, 0.0]
    base = {"id": "l", "kind": "timing_trigger", "company_name": "DBS", "title": "Chief Information Security Officer",
            "claim": "DBS named a CISO.", "quote": "DBS named a CISO.", "url": "https://www.dbs.com/x", "date_checked": "2026-12-03"}
    acct = {"name": "DBS", "domain": "dbs.com"}
    from datetime import date
    fresh = qualify_candidate({**base, "effective_start": "2026-11-01"}, acct, reference=date(2026, 12, 3))
    assert fresh["status"] == "accepted" and fresh["weight"] == 1.0 and fresh["budget"] == "not_verified"
    late = qualify_candidate({**base, "effective_start": "2026-07-01"}, acct, reference=date(2026, 12, 3))
    assert late["status"] == "accepted" and late["weight"] == 0.0625
    stale = qualify_candidate({**base, "effective_start": "2026-05-01"}, acct, reference=date(2026, 12, 3))
    assert stale["status"] == "rejected" and "180" in stale["reject_reason"]


# Contact list

def test_contact_list_groups_without_a_top_pick():
    rows = contact_list(PEOPLE)
    groups = [row["group"] for row in rows]
    assert groups[:2] == ["budget_owner", "champion"]
    assert all(g.startswith("direct_report of p_eugene") for g in groups[2:4])
    assert rows[2]["status"] == "predicted" and rows[2]["reason"]
    assert bucket_for_title("Chief Engineering Officer") == "budget_owner"
    assert bucket_for_title("Head of AI") == "champion"
    record = _record()
    record["top_contact"] = "p_derrick"
    assert any("let Brie pick" in e for e in check_record(record, RULES, PREFS))
    record = _record()
    record["selected_contacts"] = [{"id": "p_derrick", "selected_by": "bot"}]
    assert any("not picked by Brie" in e for e in check_record(record, RULES, PREFS))


def test_predicted_direct_report_needs_a_reason_and_a_named_parent():
    people = deepcopy(PEOPLE)
    report = next(row for row in people if row["id"] == "p_eugene_dr_platform")
    report["report_reason"] = ""
    report["reports_to"] = "p_kian"
    errors = lint_people(people, REPORT["claims"])
    assert any("report_reason" in e for e in errors) and any("reports_to" in e for e in errors)


# Send gate

def _gate(record, draft_id, *, prefs=None, gmail=True, track=None, sent=None, today="2026-12-03"):
    return send_gate(record, draft_id, rules=RULES, preferences=prefs or PREFS, gmail_connected=gmail,
                     track_state=track or {}, sent_log=sent or {}, today=today, account_slug="dbs")


def _queued(record, draft_id, *, approved=False, to="derrick.goh@dbs.com"):
    draft = next(row for row in record["drafts"] if row["id"] == draft_id)
    row = {"draft_id": draft_id, "to": to, "to_supplied_by": "rep"}
    if approved:
        row.update({"approved_by": "rep", "approved_hash": draft_hash(draft)})
    record["send_queue"].append(row)
    return record


def _mode(mode):
    prefs = deepcopy(PREFS)
    prefs["send"] = {**prefs.get("send", {}), "mode": mode}
    return prefs


def test_no_send_if_lint_fails():
    record = _queued(_record(), "d_v3", approved=True)
    next(row for row in record["drafts"] if row["id"] == "d_v3")["text"] += " Seamless!"
    record["send_queue"][0]["approved_hash"] = draft_hash(next(row for row in record["drafts"] if row["id"] == "d_v3"))
    result = _gate(record, "d_v3", prefs=_mode("auto"))
    assert result["allowed"] is False and any("A failing draft never sends" in r for r in result["reasons"])


def test_send_mode_must_be_chosen_first():
    record = _queued(_record(), "d_v3")
    result = _gate(record, "d_v3", prefs=_mode(None))
    assert not result["allowed"] and any("Send mode is not set" in r for r in result["reasons"])


def test_manual_mode_needs_approval_of_the_exact_text():
    record = _queued(_record(), "d_v3")
    assert any("not approved" in r for r in _gate(record, "d_v3", prefs=_mode("manual"))["reasons"])
    record = _queued(_record(), "d_v3", approved=True)
    assert _gate(record, "d_v3", prefs=_mode("manual"))["allowed"] is True
    draft = next(row for row in record["drafts"] if row["id"] == "d_v3")
    draft["subject"] = "Capacity at DBS"
    assert any("changed after Brie approved" in r for r in _gate(record, "d_v3", prefs=_mode("manual"))["reasons"])


def test_auto_mode_sends_a_passing_email_and_blocks_the_rest():
    record = _queued(_record(), "d_v3")
    assert _gate(record, "d_v3", prefs=_mode("auto"))["allowed"] is True
    assert not _gate(record, "d_v3", prefs=_mode("auto"), gmail=False)["allowed"]
    assert any("copy-only" in r for r in _gate(_queued(_record(), "d_li"), "d_li", prefs=_mode("auto"))["reasons"])
    assert any("domain" in r for r in _gate(_queued(_record(), "d_v3", to="derrick@gmail.com"), "d_v3", prefs=_mode("auto"))["reasons"])
    unsupplied = _record()
    unsupplied["send_queue"] = [{"draft_id": "d_v3", "to": "derrick.goh@dbs.com", "to_supplied_by": "bot"}]
    assert any("Never look one up" in r for r in _gate(unsupplied, "d_v3", prefs=_mode("auto"))["reasons"])


def test_sent_email_makes_a_tracked_account_and_follow_ups_wait():
    prefs = _mode("auto")
    record = _queued(_record(), "d_v3")
    track, sent = record_sent(record, "d_v3", track_state={}, sent_log={}, account_slug="dbs",
                              message_id="m1", thread_id="t1", sent_at="2026-12-03", preferences=prefs)
    thread = track["tracked_accounts"]["dbs"]["threads"][0]
    assert thread["thread_id"] == "t1" and thread["due"]["day3"] == "2026-12-06"
    assert any("Already sent" in r for r in _gate(record, "d_v3", prefs=prefs, track=track, sent=sent)["reasons"])
    record = _queued(record, "d_day3")
    assert any("not due until 2026-12-06" in r for r in _gate(record, "d_day3", prefs=prefs, track=track, sent=sent)["reasons"])
    assert _gate(record, "d_day3", prefs=prefs, track=track, sent=sent, today="2026-12-06")["allowed"] is True
    assert due_steps(track, prefs, "2026-12-06")[0]["route"] == "send_after_gate"
    assert due_steps(track, _mode("manual"), "2026-12-06")[0]["route"] == "queue_for_approval"


def test_replies_pause_and_stop_or_wrong_person_ask_for_a_referral_as_a_draft():
    thread = {"contact_id": "p_derrick", "thread_id": "t1", "status": "active", "steps_sent": ["day0_email"], "due": {"day3": "2026-12-06"}}
    assert classify_reply("Please stop emailing me") == "stop"
    assert classify_reply("I'm not the right person, try Eugene instead") == "wrong_person"
    replied, action = apply_reply(thread, classify_reply("Thanks, tell me more"), received_at="2026-12-04")
    assert replied["status"] == "replied" and action["do"] == "draft_for_brie"
    stopped, action = apply_reply(thread, "stop", received_at="2026-12-04")
    assert stopped["status"] == "stopped" and action["what"] == "referral_ask" and action["do"] == "draft_for_brie"
    track = {"tracked_accounts": {"dbs": {"threads": [stopped]}}}
    assert due_steps(track, _mode("auto"), "2026-12-10") == []
    record = _queued(_record(), "d_day3")
    assert any("Sequence is stopped" in r for r in _gate(record, "d_day3", prefs=_mode("auto"), track=track, today="2026-12-10")["reasons"])


def test_run_log_has_every_section_and_a_replay_snapshot():
    text = render(_record(), rules=RULES, preferences=_mode("manual"), sent_log={}, slug="dbs", run_day="2026-12-03")
    for heading in ("## Inputs", "## Sources", "## Signals", "## Contact list (Brie picks)", "## Drafts", "## Lint", "## Sent", "## Replay"):
        assert heading in text
    assert "[fetched]" in text and "PASSED" in text and "Nothing sent." in text
