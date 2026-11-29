"""Deterministic use-case fit scoring. No model calls, offline-stable.

Scores the run's evidence against the six Devin use-case archetypes using
keyword matching only. The keywords come from devin_use_case_archetypes.md
(our own heuristic mapping of official Cognition sources, not a Cognition
list). Naive by design: a keyword match in evidence text is a weak signal,
so one matched fact scores 2 and it takes four or more to reach 5.

Only facts referenced by active evidence cards count. Stale facts live in
inactive_evidence and dropped signals never produced cards, so neither can
inflate a score.
"""
import re

AXES = (
    {
        "axis": "legacy_modernization",
        "label": "Legacy code modernization",
        "keywords": (
            r"\bcobol\b", r"\bmainframe\b", r"\bsas\b", r"\bpyspark\b",
            r"\bjava\s?(?:8|17|21)\b", r"\.net framework\b", r"\bangular(?:js)?\b",
            r"\bpython 2\b", r"\bspring boot\b", r"\bjboss(?:\s+eap)?\b", r"\bwebsphere\b", r"\betl\b", r"\bstored procedures?\b",
            r"\bsoap\b", r"\bmonolith(?:ic)?\b", r"\bmigrations?\b", r"\bmoderniz(?:ation|ing)\b",
            r"\bend of support\b",
        ),
    },
    {
        "axis": "vulnerability_tech_debt",
        "label": "Vulnerability and tech-debt fixes",
        "keywords": (
            r"\bsonarqube\b", r"\bveracode\b", r"\bscan reports?\b", r"\bcode smells?\b",
            r"\bvulnerability remediation\b", r"\btech(?:nical)? debt\b", r"\bfeature flags?\b",
            r"\bcode standards?\b", r"\bstatic analysis\b",
        ),
    },
    {
        "axis": "test_coverage_qa",
        "label": "Test coverage and QA",
        "keywords": (
            r"\btest coverage\b", r"\bunit tests?\b", r"\bregression testing\b",
            r"\bregression tests?\b", r"\bqa\b", r"\bqe\b", r"\bcoverage (?:targets?|%|percent)\b",
        ),
    },
    {
        "axis": "codebase_documentation",
        "label": "Codebase documentation",
        "keywords": (
            r"\bdocumentation\b", r"\bknowledge transfer\b", r"\bonboarding\b",
            r"\bundocumented legacy\b", r"\barchitecture diagrams?\b",
        ),
    },
    {
        "axis": "backlog_features",
        "label": "Backlog tickets and features",
        "keywords": (
            r"\bjira\b", r"\blinear\b", r"\bbacklog\b", r"\bbug fixes?\b",
            r"\bapi endpoints?\b", r"\binternal tools?\b", r"\bprototypes?\b", r"\bdeveloper velocity\b",
        ),
    },
    {
        "axis": "pr_review",
        "label": "First-pass PR review",
        "keywords": (
            r"\bcode reviews?\b", r"\bpull requests?\b", r"\breview bottlenecks?\b", r"\bcode quality\b",
        ),
    },
)

_PATTERNS = {axis["axis"]: [re.compile(keyword, re.I) for keyword in axis["keywords"]] for axis in AXES}


def _active_fact_ids(trace):
    ids = set()
    for card in trace.get("evidence") or ():
        if isinstance(card, dict):
            ids.update(fact_id for fact_id in card.get("facts") or () if isinstance(fact_id, str))
    return ids


def score_use_case_fit(trace):
    """Score the trace's active evidence against the six use-case axes.

    Returns one row per axis in fixed order: axis key, display label, score
    from 1 to 5, and the sorted evidence fact ids behind any score above 1.
    A fact counts when a keyword matches its claim or quote text. Score is
    1 with no matches, then 1 plus the number of distinct matching facts,
    capped at 5.
    """
    active = _active_fact_ids(trace)
    facts = {
        fact["id"]: f"{fact.get('claim') or ''} {fact.get('quote') or ''}"
        for fact in trace.get("facts") or ()
        if isinstance(fact, dict) and isinstance(fact.get("id"), str) and fact["id"] in active
    }
    rows = []
    for axis in AXES:
        patterns = _PATTERNS[axis["axis"]]
        matched = sorted(fact_id for fact_id, text in facts.items()
                         if any(pattern.search(text) for pattern in patterns))
        rows.append({
            "axis": axis["axis"],
            "label": axis["label"],
            "score": 1 + min(4, len(matched)),
            "evidence_ids": matched,
        })
    return rows
