"""Exercise the real offline Core through the UI's HTTP boundary."""
from pathlib import Path
from collections import defaultdict
from html.parser import HTMLParser
import json
import re
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from agent import core, crm, run, sources
from agent.web import create_app


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline UI accessed the network"))
    with TestClient(create_app(offline=True), base_url="http://localhost") as client:
        result = client.post("/api/runs", json={"company": "Meridian Bank"})
        assert result.status_code == 200, result.text
        yield client, result.json(), tmp_path


def post(client, view, action, **data):
    run_id = view["trace"]["run_id"]
    response = client.post(f"/api/runs/{run_id}/{action}", json={"data": data})
    assert response.status_code == 200, response.text
    return response.json()


class ResearchText(HTMLParser):
    """Visible report prose only: ignore source chips, reference links and dates."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.sections = defaultdict(list)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        owner, ignored = self.stack[-1][1:] if self.stack else (None, False)
        if attrs.get("id") == "research-content":
            owner = "metrics"
        if "report-section" in attrs.get("class", "").split():
            owner = attrs["id"]
        if tag not in {"input", "br", "hr", "img", "meta", "link"}:
            self.stack.append((tag, owner, ignored or tag in {"a", "time"}))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        if self.stack:
            _, owner, ignored = self.stack[-1]
            if owner and not ignored:
                self.sections[owner].append(data)


@pytest.mark.parametrize("company", ["UOB", "Meridian Bank"])
def test_offline_research_claims_have_one_home_and_contact_cards_are_compact(tmp_path, monkeypatch, company):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required to run the real UI renderer")
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline UI accessed the network"))
    with TestClient(create_app(offline=True), base_url="http://localhost") as client:
        response = client.post("/api/runs", json={"company": company})
        assert response.status_code == 200, response.text
        view = client.get(f"/api/runs/{response.json()['trace']['run_id']}").json()
    rendered = subprocess.run([node, "-e", r"""
        const assert = require('node:assert/strict');
        const fs = require('node:fs');
        const vm = require('node:vm');
        const source = fs.readFileSync(process.argv[1],'utf8');
        const context = vm.createContext({URL,URLSearchParams,payload:JSON.parse(fs.readFileSync(0,'utf8'))});
        const run = code => vm.runInContext(code,context);
        run(source.slice(0,source.indexOf("document.addEventListener('click'")));
        run('state.view=payload');
        const research = run('renderResearch()');
        assert.equal(research,run('renderResearch()'));
        for (const [,id] of research.matchAll(/data-research-fact="([^"]+)"/g)) {
            assert.ok(research.includes(`id="${id}"`),`Missing anchor ${id}`);
        }
        const table = run('renderExistingPartners()');
        const partners = run('state.view.company.partners || []');
        for (const partner of partners) {
            context.partner=partner;
            assert.ok(table.includes(run('escape(partner.name)')));
            assert.ok(table.includes(run('escape(partner.role)')));
            assert.ok(table.includes(run('safeURL(partner.url)')));
            assert.ok(table.includes(`<td>${partner.on_devin_partner_list ? 'Yes' : 'No'}</td>`));
            if (partner.event_date) assert.ok(table.includes(partner.event_date));
        }
        if (partners.length) {
            const expected = context.payload.trace.input.domain.endsWith('.example') ? 'Northstar Digital' : 'FPT';
            assert.ok(partners.some(row=>row.name === expected),expected);
        } else assert.ok(table.includes('No sourced existing partners supplied'));
        if (context.payload.trace.input.name === 'UOB') {
            assert.ok(table.includes('FPT'));
            assert.ok(!table.includes('OurCrowd'));
        }
        for (const person of run('contacts()')) {
            context.contactID=person.id;
            const card = run('renderContactCard(person(contactID))');
            const [glance,detail] = card.split('<details class="contact-card-details">');
            assert.ok(glance.includes(run('escape(person(contactID).name)')));
            assert.ok(glance.includes('Reach-out rank:'));
            assert.ok(detail.startsWith('<summary>Details</summary>'));
            assert.ok(detail.includes('Predicted direct reports:'));
            for (const label of ['Relationship:','Channel:','Last touch:','Email: not enriched']) {
                assert.ok(detail.includes(label),label);
                assert.ok(!glance.includes(label),label);
            }
            const panel = run('renderSelectedContact(person(contactID))');
            for (const label of ['Relationship','Recommended channel','Last touch','Predicted direct reports','Email: not enriched']) {
                assert.ok(panel.includes(label),label);
            }
            if (person.channel) assert.ok(panel.includes(run('escape(label(person(contactID).channel))')));
        }
        const sentences = run(`[
            ...(trace().facts || []), ...Object.values(state.view.company.sections || {}).flat(),
            ...(state.view.company.why_now || []).map(row=>({claim:row.text || row.claim})),
            ...(state.view.company.partners || []), ...(state.view.company.recent_news || []),
            ...(state.view.company.tech_stack || []).flatMap(row=>[row,row.lifecycle].filter(Boolean)),
            ...(state.view.evidence.ai_footprint?.sources || [])
        ].filter(row=>row.claim).flatMap(row=>
            [...researchSentences.segment(row.claim)].map(({segment})=>segment.trim()))`);
        process.stdout.write(JSON.stringify({research,sentences}));
    """, str(Path(__file__).resolve().parents[1] / "agent/static/app.js")],
        input=json.dumps(view), text=True, capture_output=True, check=False, timeout=15)
    assert rendered.returncode == 0, rendered.stderr
    result = json.loads(rendered.stdout)
    parser = ResearchText()
    parser.feed(result["research"])
    sections = {key: re.sub(r"\s+", " ", " ".join(parts)).casefold()
                for key, parts in parser.sections.items()}
    for sentence in set(result["sentences"]):
        sentence = re.sub(r"^\d{4}-\d{2}-\d{2}\s*[—–:]\s*", "", sentence)
        sentence = re.sub(r"\s+", " ", sentence).strip().casefold()
        homes = [key for key, text in sections.items() if sentence in text]
        assert len(homes) <= 1, f"{company}: {sentence!r} repeats in {homes}"
    assert "See Why now ↗" in result["research"]


@pytest.mark.parametrize(("company", "display"), [
    ("Meridian Bank", "S$1.84 billion"), ("UOB", "S$13,808 million"),
])
def test_offline_report_payload_runs_through_actual_ui(workspace, company, display):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required to run the real UI renderer")
    client, view, _root = workspace
    if company != "Meridian Bank":
        response = client.post("/api/runs", json={"company": company})
        assert response.status_code == 200, response.text
        view = response.json()
    view = client.get(f"/api/runs/{view['trace']['run_id']}").json()
    assert view["company"]["annual_revenue"]["display"] == display
    assert view["company"]["why_now"]
    rendered = subprocess.run([node, "-e", r"""
        const assert = require('node:assert/strict');
        const fs = require('node:fs');
        const vm = require('node:vm');
        const source = fs.readFileSync(process.argv[1], 'utf8');
        const context = vm.createContext({URL, URLSearchParams, payload:JSON.parse(fs.readFileSync(0,'utf8'))});
        const run = code => vm.runInContext(code, context);
        run(source.slice(0, source.indexOf("document.addEventListener('click'")));
        run('state.view=payload');
        const research = run('renderResearch()');
        assert.ok(research.includes(run('state.view.company.annual_revenue.display')));
        assert.ok(research.includes('(SGD)'));
        assert.equal((research.match(/class="panel report-section"/g) || []).length,6);
        assert.ok(run('renderWhyNow().includes(escape(state.view.company.why_now[0].text))'));
        const maya = run('person("c_maya")');
        if (maya) {
            run('state.contact="c_maya"');
            const contacts = run('renderContacts()');
            assert.ok(contacts.includes('Maya Chen'));
            assert.ok(contacts.includes(run('`${selected().length} selected`')));
            assert.equal(run('nextStep("c_maya").id'),maya.linked_intro.draft_id);
            assert.equal(run('outreachTarget(person("c_maya")).id'),maya.linked_intro.target_contact_id);
            assert.ok(run('renderOutreach().includes("Introduction for Linh Tran.")'));
        }
        process.stdout.write(JSON.stringify({approval:run('approvalContactIDs()')}));
    """, str(Path(__file__).resolve().parents[1] / "agent/static/app.js")],
        input=json.dumps(view), text=True, capture_output=True, check=False, timeout=15)
    assert rendered.returncode == 0, rendered.stderr
    if company == "Meridian Bank":
        ids = json.loads(rendered.stdout)["approval"]
        assert "c_linh" in ids and "c_maya" in ids
        checks = post(client, view, "checks", contact_ids=ids)
        assert checks and not any(check["result"] == "fail" for check in checks)


def test_saved_report_exposes_names_roles_and_reporting_lines(workspace):
    client, view, _root = workspace
    saved = client.get(f"/api/runs/{view['trace']['run_id']}").json()
    people = {row["id"]: row for row in saved["trace"]["contacts"]}
    assert people["c_linh"]["reports_to"] == "c_priya"
    assert set(saved["contacts"]["direct_reports"]["c_priya"]) == {"c_linh", "c_james"}
    for rows in saved["contacts"]["buying_centres"].values():
        for row in rows:
            assert row["name"] == people[row["id"]]["name"]
            assert row["title"] == people[row["id"]]["title"]
            for child in saved["contacts"]["direct_reports"][row["id"]]:
                assert people[child]["name"] and people[child]["title"]


def test_meridian_evidence_copy_names_the_batch_job(workspace):
    _, view, _ = workspace
    migration = next(card for card in view["evidence"]["cards"] if card["signal"] == "named_migration")
    assert "batch job" in migration["why_it_matters"]


def test_meridian_api_labels_mock_crm_and_ambiguous_tool_evidence(workspace):
    _, view, _ = workspace
    crm_view = view["company"]["crm"]
    assert crm_view["label"] == "proprietary"
    assert {row["status"] for row in crm_view["relationships"]} == {"past_champion", "current_user", "replied"}
    assert all(row["owner"] for row in crm_view["relationships"])
    footprint = view["evidence"]["ai_footprint"]
    assert footprint["tools"] == ["AI coding assistant"]
    assert footprint["devin_position"] == "unknown"
    assert footprint["devin_position_basis"]


def test_meridian_detailed_report_fields_through_get(workspace):
    client, started, _ = workspace
    view = client.get(f"/api/runs/{started['trace']['run_id']}").json()
    report = view["company"]
    stack = {row["name"]: row for row in report["tech_stack"]}
    assert {"COBOL", "Java 8", "Core ledger migration"} <= stack.keys()
    assert all(stack[name]["claim"] and stack[name]["url"].startswith("https://") and stack[name]["event_date"]
               for name in ("COBOL", "Java 8", "Core ledger migration"))
    assert stack["Java 8"]["lifecycle"]["url"] == "https://endoflife.date/oracle-jdk"
    assert "Premier Support EOL" in stack["Java 8"]["lifecycle"]["claim"]
    assert report["tech_stack"] == sorted(view["trace"]["tech_stack"], key=lambda row: row["name"].casefold())
    assert view["evidence"]["tech_stack"][0]["url"] == "https://endoflife.date/oracle-jdk"
    news = report["recent_news"]
    assert news and news == sorted(news, key=lambda row: (-int(row["event_date"].replace("-", "")), row["fact_id"]))
    rewrite, = (row for row in news if row["url"].endswith("/engineering/interest-batch"))
    assert rewrite["event_date"] == "2026-09-18" and "rewrite" in rewrite["claim"]
    facts = {row["id"]: row for row in view["trace"]["facts"]}
    urls = {row["id"]: row["url"] for row in view["trace"]["sources"] if row.get("url")}
    for row in news:
        fact = facts[row["fact_id"]]
        assert (row["claim"], row["url"], row["event_date"]) == (fact["claim"], urls[fact["source"]], fact["event_date"])
    assert report["what_we_dont_know"]

    case, = view["evidence"]["lookalike_rows"]
    assert case == view["evidence"]["lookalike"]
    assert (case["name"], case["mock_label"], case["label"], case["status"]) == (
        "Nubank", "Mock fixture", "example — verify before use", "ongoing",
    )
    assert all(case[key] for key in ("why", "mock_why", "work_summary", "work_date", "impact", "deal_size"))
    rows = {row["id"]: row for group in view["contacts"]["buying_centres"].values() for row in group}
    lin = rows["c_linh"]
    assert lin["reach_out_rank"] == lin["rank"] == 1
    assert lin["buyer_role"] == "champion" and lin["likely_cares"]
    assert lin["relationship"] == "past_champion" and lin["relationship_label"] == "Mock fixture"
    assert lin["last_touch"]["date"] == "2026-08-12" and lin["last_touch"]["label"] == "Mock fixture"
    assert lin["channel"] == "warm_intro"
    assert rows["c_maya"]["buyer_role"] == "connector" and rows["c_maya"]["channel"] == "email"
    assert rows["c_priya"]["buyer_role"] == "economic_buyer"
    assert rows["c_james"]["relationship"] is rows["c_james"]["last_touch"] is None
    assert "last_touch" not in view["trace"]["contacts"][0]
    assert "Discussed batch-job test coverage" not in str(view["trace"])


def test_contact_channel_follows_current_route_after_reroute(workspace):
    client, view, _ = workspace

    def channels(view):
        return {row["id"]: row["channel"] for group in view["contacts"]["buying_centres"].values() for row in group}

    assert channels(view)["c_linh"] == "warm_intro"
    assert channels(view)["c_maya"] == "email"
    assert post(client, view, "reroute", band="small", reason="Review direct outreach")["name"] == "direct"
    run_id = view["trace"]["run_id"]
    rerouted = client.get(f"/api/runs/{run_id}").json()
    assert channels(rerouted)["c_linh"] == "email"
    assert channels(rerouted)["c_maya"] is None


def test_saved_uob_history_and_private_context_through_http(workspace, monkeypatch):
    client, _view, root = workspace
    response = client.post('/api/runs', json={'company': 'UOB'})
    assert response.status_code == 200, response.text
    saved = response.json()
    run_id = saved['trace']['run_id']
    public_customers = (crm.ROOT / 'data/crm.yml').read_text(encoding='utf-8')
    (root / 'data').mkdir()
    (root / 'data/crm.yml').write_text(public_customers, encoding='utf-8')
    (root / 'data/crm.local.yml').write_text(
        'accounts:\n  uob.com.sg:\n    proprietary_info: Private CRM test note\n', encoding='utf-8',
    )
    monkeypatch.setattr(crm, 'ROOT', root)
    rows = client.get('/api/runs').json()
    row = next(item for item in rows if item['run_id'] == run_id)
    reopened = client.get(f'/api/runs/{run_id}').json()
    assert row['company'] == reopened['trace']['input']['name']
    assert row['draft_count'] == len(reopened['trace']['drafts']) > 0
    assert reopened['company']['proprietary_info'] == 'Private CRM test note'
    assert reopened['evidence']['icp_strength'] == 'strong'
    assert reopened['evidence']['lookalike']['name'] == 'Nubank'
    case, = reopened['evidence']['lookalike_rows']
    assert (case["status"], case["mock_label"]) == ("ongoing", "Mock fixture")
    relationships = {row["name"]: row for row in reopened["company"]["crm"]["relationships"]}
    assert "Devon Lim" in relationships and "Fictional UOB contact" in relationships
    relationship = relationships["Fictional UOB contact"]
    assert relationship["event_attendance"] and relationship["trials"] and relationship["rep_notes"]
    assert relationship["product_usage"] and relationship["flags"] and relationship["label"] == "Mock fixture"
    touches = reopened["company"]["crm"]["prior_touches"]
    assert [row["date"] for row in touches] == ["2026-09-10", "2026-08-18", "2026-08-06"]
    assert all(row["type"] and row["owner"] and row["what"] and row["outcome"] for row in touches)
    assert reopened["company"]["recent_news"]
    assert any(p["name"] == "FPT" and p["on_devin_partner_list"] is False for p in reopened["company"]["partners"])
    stack = {row["name"]: row for row in reopened["company"]["tech_stack"]}
    for name in ("IBM WebSphere", "Ansible Automation Platform"):
        row = stack[name]
        assert name in row["claim"]
        assert row["url"].endswith("JR100732")
        assert row["event_date"] == "2026-11-16"
    assert reopened['evidence']['ai_footprint']['devin_position'] == 'unknown'
    assert 'not proof of absence' in reopened['evidence']['ai_footprint']['devin_position_basis']
    assert 'not evidence of a relationship' in reopened['evidence']['lookalike']['why']
    assert all(draft['signal_strength_label'] in {'Strong signal', 'Light-touch opener'}
               for draft in reopened['trace']['drafts'])
    assert 'Private CRM test note' not in str(rows)
    assert 'Private CRM test note' not in client.get(f'/api/runs/{run_id}/trace').text
    for format in ('md', 'csv'):
        exported = client.get(f'/api/runs/{run_id}/export?format={format}')
        assert exported.status_code == 200
        assert 'Private CRM test note' not in exported.text


def test_partner_evidence_reaches_contacts_without_changing_core_values(workspace):
    client, view, _root = workspace
    assert view["contacts"]["partner_evidence"]
    assert {row["status"] for row in view["contacts"]["partner_evidence"]} == {"none"}
    rows = [
        {"id": "example-confirmed", "partner": "Example Consulting", "status": "confirmed-with-source",
         "source_url": "https://example.com/account-work", "event_date": "2026-06-14",
         "summary": "The partner delivered platform work for this account."},
        {"id": "example-possible", "partner": "Example Technology", "status": "possible-unconfirmed",
         "source_url": None, "event_date": None, "summary": None},
        {"id": "example-none", "partner": "Example Services", "status": "none",
         "source_url": None, "event_date": None, "summary": None},
    ]
    rows.sort(key=lambda row: row["id"])
    trace = core.load_trace(view["trace"]["run_id"])
    trace["partner_evidence"] = rows
    core.save_trace(trace)
    response = client.get(f"/api/runs/{trace['run_id']}")
    assert response.status_code == 200
    assert response.json()["contacts"]["partner_evidence"] == rows
    assert response.json()["trace"]["partner_evidence"] == rows


def test_contacts_remain_available_for_traces_before_partner_research(workspace):
    client, view, _root = workspace
    trace = core.load_trace(view["trace"]["run_id"])
    del trace["partner_evidence"]
    core.save_trace(trace)
    response = client.get(f"/api/runs/{trace['run_id']}")
    assert response.status_code == 200
    assert response.json()["contacts"]["partner_evidence"] == []
    assert response.json()["contacts"]["buying_centres"] == view["contacts"]["buying_centres"]


def test_real_comments_and_bug_reports_survive_a_reload(workspace):
    client, view, _root = workspace
    assert not view["unavailable"]
    assert view["trace"]["drafts"][0]["contact"]
    assert view["sequence"][0]["contact"]
    fact = view["trace"]["facts"][0]
    note = post(client, view, "comment", quote=fact["claim"], section="evidence", author="Rep",
                text="Use this when planning the outreach", fact_id=fact["id"])
    account_note = post(client, view, "comment", quote="Meridian Bank", section="account", author="Rep",
                        text="Ask about the team’s priorities")
    bug = post(client, view, "bug-feedback", text="Please check the small-screen layout")
    run_id = view["trace"]["run_id"]
    reloaded = client.get(f"/api/runs/{run_id}").json()
    assert {row["id"] for row in reloaded["notes"]} == {note["id"], account_note["id"]}
    assert note["timestamp"] and note["quote"] == fact["claim"]
    assert reloaded["research_feedback"] == [bug]
    assert bug["section"] == "Application bug" and bug["status"] == "pending"
    assert reloaded["rules"]["candidates"] == []
    assert reloaded["contacts"]["partner_evidence"] == reloaded["trace"]["partner_evidence"]
    assert client.get(f"/api/runs/{run_id}/trace").json() == reloaded["trace"]


def test_real_source_failure_blocks_send_even_when_every_warning_is_acknowledged(workspace):
    client, view, root = workspace
    draft = next(row for row in view["trace"]["drafts"] if row["id"] == "d_c_james_01")
    post(client, view, "edit-draft", contact_id="c_james", channel="email", touch=1,
         text=draft["text"] + "\nOur product eliminates all business risk.")
    scope = {"contact_ids": ["c_james"], "touch": 1}
    checks = post(client, view, "checks", **scope)
    assert next(row for row in checks if row["id"] == "sourced_claims")["result"] == "fail"
    result = post(client, view, "send", **scope, approved=True,
                  acknowledged_warnings=[row["id"] for row in checks])
    assert not result["outcomes"] and not result["exports"]
    assert any(row["result"] == "fail" for row in result["checks"])
    assert not (root / "outbox").exists()
    assert not (root / "runs" / view["trace"]["run_id"] / "sent-log.yml").exists()


def test_real_dry_run_exports_then_reply_pauses_sequence(workspace):
    client, view, _root = workspace
    scope = {"contact_ids": ["c_james"], "touch": 1}
    checks = post(client, view, "checks", **scope)
    result = post(client, view, "send", **scope, approved=True,
                  acknowledged_warnings=[row["id"] for row in checks if row["result"] == "warn"])
    assert result["send_mode"] == "dry_run" and result["outcomes"][0]["status"] == "sent"
    assert set(result["exports"]) == {"md", "csv"}
    assert all(Path(path).is_file() for path in result["exports"].values())
    reply = post(client, view, "outcome", contact_id="c_james", touch=1,
                 status="replied", reply_tag="Interested")
    assert reply["suggested_referral"] == "c_linh"
    sequence = post(client, view, "sequence", contact_id="c_james")
    assert [step["status"] for step in sequence] == ["replied", "paused", "paused"]
