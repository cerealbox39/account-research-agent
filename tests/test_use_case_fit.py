"""Deterministic use-case fit scoring. No model, no network, fixed inputs."""
import json

from agent.use_case_fit import AXES, score_use_case_fit


def trace_with(facts, cards):
    return {"facts": facts, "evidence": cards}


def fact(fact_id, claim):
    return {"id": fact_id, "claim": claim, "quote": claim, "source": "s1", "event_date": "2026-01-01"}


def test_empty_trace_scores_one_with_no_evidence():
    rows = score_use_case_fit({"facts": [], "evidence": []})
    assert len(rows) == 6
    assert [row["label"] for row in rows] == [
        "Legacy code modernization", "Vulnerability and tech-debt fixes", "Test coverage and QA",
        "Codebase documentation", "Backlog tickets and features", "First-pass PR review",
    ]
    assert all(row["score"] == 1 and row["evidence_ids"] == [] for row in rows)


def test_cobol_migration_fact_scores_legacy_axis_only():
    trace = trace_with(
        [fact("f_hiring_1", "Hiring COBOL developers for the core ledger migration")],
        [{"id": "e_legacy_stack_hiring", "signal": "legacy_stack_hiring", "facts": ["f_hiring_1"]}],
    )
    rows = {row["axis"]: row for row in score_use_case_fit(trace)}
    assert rows["legacy_modernization"]["score"] == 2
    assert rows["legacy_modernization"]["evidence_ids"] == ["f_hiring_1"]
    for axis in ("vulnerability_tech_debt", "test_coverage_qa", "codebase_documentation", "backlog_features", "pr_review"):
        assert rows[axis]["score"] == 1
        assert rows[axis]["evidence_ids"] == []


def test_british_modernisation_and_middleware_fact_scores_legacy_axis():
    trace = trace_with(
        [fact("f_uob", "Own enterprise platforms including JBoss and WebSphere aligned with application-modernisation.")],
        [{"id": "e_named_migration", "signal": "named_migration", "facts": ["f_uob"]}],
    )
    row = next(row for row in score_use_case_fit(trace) if row["axis"] == "legacy_modernization")
    assert row["score"] == 2
    assert row["evidence_ids"] == ["f_uob"]


def test_score_scales_with_distinct_matching_facts():
    facts = [fact(f"f_{i}", claim) for i, claim in enumerate([
        "COBOL roles on the core systems team",
        "The mainframe migration is a multi-year programme",
        "Java 8 services are past end of support",
        "Stored procedures need modernization",
    ])]
    trace = trace_with(facts, [{"id": "e_named_migration", "signal": "named_migration",
                                "facts": [row["id"] for row in facts]}])
    row = next(row for row in score_use_case_fit(trace) if row["axis"] == "legacy_modernization")
    assert row["score"] == 5
    assert row["evidence_ids"] == sorted(row["evidence_ids"])
    assert len(row["evidence_ids"]) == 4


def test_facts_outside_active_cards_do_not_count():
    trace = trace_with(
        [fact("f_orphan", "COBOL everywhere"),
         fact("f_active", "no relevant keywords here")],
        [{"id": "e_named_migration", "signal": "named_migration", "facts": ["f_active"]}],
    )
    rows = score_use_case_fit(trace)
    assert all(row["score"] == 1 for row in rows)


def test_keyword_matching_is_case_insensitive_and_word_bounded():
    trace = trace_with(
        [fact("f_1", "jira tickets and QA regression testing"),
         fact("f_2", "cobolled together nonsense matches nothing here")],
        [{"id": "e_x", "signal": "legacy_stack_hiring", "facts": ["f_1", "f_2"]}],
    )
    rows = {row["axis"]: row for row in score_use_case_fit(trace)}
    assert rows["backlog_features"]["score"] == 2
    assert rows["test_coverage_qa"]["score"] == 2
    # "cobolled" must not match the cobol keyword
    assert rows["legacy_modernization"]["score"] == 1


def test_deterministic_byte_identical_output():
    trace = trace_with(
        [fact("f_1", "migration to spring boot"), fact("f_2", "unit tests and test coverage")],
        [{"id": "e_x", "signal": "named_migration", "facts": ["f_1", "f_2"]}],
    )
    first = json.dumps(score_use_case_fit(trace), sort_keys=True)
    second = json.dumps(score_use_case_fit(trace), sort_keys=True)
    assert first == second


def test_every_score_above_one_cites_evidence():
    facts = [fact(f"f_{i}", "migration modernization") for i in range(3)]
    trace = trace_with(facts, [{"id": "e_x", "signal": "named_migration", "facts": [f["id"] for f in facts]}])
    for row in score_use_case_fit(trace):
        if row["score"] > 1:
            assert row["evidence_ids"], f"{row['axis']} scored {row['score']} without evidence ids"
        else:
            assert row["evidence_ids"] == []


def test_axis_definitions_match_archetype_doc():
    assert len(AXES) == 6
    for axis in AXES:
        assert axis["keywords"], axis["axis"]
