from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from agent import grok
from agent.grok_profile import flag_finding, read_profile
from agent.web import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    return TestClient(create_app(backend=object()), base_url="http://localhost")


def configure(client, **choices):
    saved = client.get("/api/grok/profile").json()
    saved["profile"].update(choices)
    result = client.post("/api/grok/profile", json=saved)
    assert result.status_code == 200, result.text
    return result.json()


def test_onboarding(client):
    assert client.get("/grok/setup").status_code == 200
    initial = client.get("/api/grok/profile").json()
    assert initial["revision"] == 0
    assert grok.run({}, {})["status"] == "setup_required"
    saved = configure(
        client, language="id", report_format="full", include_case_studies=False, criteria=["Use plain language"]
    )
    assert read_profile() == saved
    assert client.post("/api/grok/profile", json=initial).status_code == 400
    assert (
        client.post(
            "/api/grok/profile", json={**saved, "profile": {**saved["profile"], "report_format": "other"}}
        ).status_code
        == 422
    )
    assert read_profile() == saved


def sample():
    day = datetime.now(timezone.utc).date().isoformat()

    def finding(ident, claim, section):
        return {
            "id": ident,
            "claim": claim,
            "quote": claim,
            "section": section,
            "url": "https://sample.example/news",
            "date": day,
            "date_text": day,
        }

    person = dict(
        finding("pat", "Pat Smith is the VP of Engineering at Sample.", "Buying centre"),
        name="Pat Smith",
        title="VP of Engineering",
    )
    event = finding("release", "Sample is updating its payment APIs.", "Engineering")
    return {
        "company": "Sample",
        "domain": "sample.example",
        "findings": [person, event],
        "outreach": [{"person": "pat", "signal": "release"}],
    }


def source(packet):
    content = " ".join(r["date"] + " " + r["quote"] for r in packet["findings"])
    return lambda url: {"status": "ok", "text": content}


def simulate(packet, reject_final=False):
    answers = {}
    for _ in range(20):
        result = grok.run(packet, answers, fetch=source(packet))
        if result["status"] != "needs_grok":
            return result
        data = result["data"]
        if "sections" in data:
            answer = {section: [] for section in data["sections"]}
            for k, r in data["findings"].items():
                line = {"text": r["claim"], "sources": [k]}
                answer[data["sections"][0]].append(line)
                if r["section"] in answer:
                    answer[r["section"]].append(line)
        elif "findings" in data:
            answer = {r["id"]: [True, True, True] for r in data["findings"]}
        elif "checks" in data:
            answer = {k: (not reject_final) for k in data["checks"]}
        elif "proposals" in data:
            answer = dict.fromkeys(data["proposals"], True)
        else:
            ident, row = next(iter(data["touches"].items()))
            if row["channel"] == "linkedin":
                body = "Hi Pat, I see that Sample is updating its payment APIs. Which integration tests would your team want Devin to maintain?"
            else:
                body = {
                    0: "Hi Pat,\n\nI see that Sample is updating its payment APIs. Could Devin help your team keep integration tests up to date?\n\nBest,",
                    3: "Hi Pat,\n\nCould Devin help keep tests current when an API changes.\nFree for 15 minutes this week?\n\nBest,",
                    7: "Hi Pat,\n\nIs API testing a priority for your team?\n\nBest,",
                }[row["day"]]
            answer = {ident: {"subject": "Payment API tests", "text": body}}
        answers[result["key"]] = answer
    pytest.fail("Workflow failed to reach a final state")


def test_full_loop_lints_and_persists_research_feedback(client):
    configure(client, criteria=["Use plain language"], include_case_studies=False)
    packet = sample()
    result = simulate(packet)
    assert result["status"] == "ready", result
    assert len(result["drafts"]) == 4
    assert all(row["citations"] for row in result["drafts"])
    assert simulate(packet, reject_final=True)["status"] == "revision_required"
    row = packet["findings"][1]
    flag_finding(packet["domain"], row["url"], row["quote"], "Wrong initiative")
    packet["outreach"] = []
    report = simulate(packet)
    assert "release" in report["excluded"]
    assert row["claim"] not in report["report"]


def test_source_and_format_checks(client):
    configure(client, report_format="full")
    packet = sample()
    packet["outreach"] = []
    packet["findings"][1]["date_text"] = "Retrieved today"
    report = simulate(packet)
    assert "release" in report["excluded"]
    assert "## Internal data" in report["report"]
    assert "No qualifying source" in report["report"]


def test_source_quote_date_and_quality_rejections(client):
    configure(client)
    packet = sample()
    person, signal = packet["findings"]
    rejected = dict(signal, id="missing-url", url="")
    packet["findings"].append(rejected)
    pages = source(packet)
    packet["findings"].append(dict(signal, id="absent-quote", quote="Claim absent from the published page."))

    class RejectWeak:
        def ask(self, task, data):
            return {r["id"]: [True, True, r["id"] != "release"] for r in data["findings"]}

    accepted, rejected = grok.evidence(packet, RejectWeak(), fetch=pages)
    assert set(accepted) == {person["id"]}
    assert set(rejected) == {"release", "missing-url", "absent-quote"}


def test_custom_criterion_changes_review_key_and_name_swap_fails_across_runs(client):
    from agent.grok_profile import remember_drafts

    v1 = configure(client)
    with pytest.raises(grok.NeedDecision) as pending:
        grok.Decisions({}, v1["profile"]).ask("review", {"text": "old draft"})
    v2 = configure(client, criteria=["Use one example."])
    with pytest.raises(grok.NeedDecision):
        grok.Decisions({pending.value.request["key"]: {"ok": True}}, v2["profile"]).ask(
            "review", {"text": "old draft"}
        )
    original = {"recipient": "Pat Smith", "text": "Hi Pat, how can Devin help?", "channel": "email", "day": 0}
    remember_drafts("sample.example", [original], v2["revision"])
    with pytest.raises(ValueError, match="same copy"):
        remember_drafts(
            "sample.example",
            [{**original, "recipient": "Sam Lee", "text": "Hi Sam, how can Devin help?"}],
            v2["revision"],
        )


def test_address_mismatch_blocks_ready(client):
    configure(client, include_case_studies=False)
    packet = sample()
    packet["outreach"][0]["email"] = "pat@different.example"
    with pytest.raises(ValueError, match="email domain differs"):
        simulate(packet)
