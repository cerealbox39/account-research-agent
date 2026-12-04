"""Exercise the real offline Core through the UI's HTTP boundary."""
from collections import defaultdict
from datetime import datetime
from functools import partial
from html.parser import HTMLParser
from pathlib import Path
import json
import re
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from agent import approval, config, core, crm, routing, run, sources, trace
from agent.web import create_app


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline UI accessed the network"))
    with TestClient(create_app(offline=True), base_url="http://localhost") as client:
        result = client.post("/api/runs", json={"company": "UOB"})
        assert result.status_code == 200, result.text
        yield client, result.json(), tmp_path


@pytest.fixture
def sequence_workspace(tmp_path, warm_sequence):
    run_id, _ = warm_sequence()
    with TestClient(create_app(offline=True), base_url="http://localhost") as client:
        result = client.get(f"/api/runs/{run_id}")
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


def test_offline_research_claims_have_one_home_and_contact_cards_are_compact(tmp_path, monkeypatch):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required to run the real UI renderer")
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Offline UI accessed the network"))
    with TestClient(create_app(offline=True), base_url="http://localhost") as client:
        response = client.post("/api/runs", json={"company": "UOB"})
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
        const partners = run('(state.view.company.partners || []).slice(0, 3)');
        for (const partner of partners) {
            context.partner=partner;
            assert.ok(table.includes(run('escape(partner.name)')));
            assert.ok(table.includes(run('safeURL(partner.url)')));
            if (partner.event_date) assert.ok(table.includes(partner.event_date));
        }
        if (partners.length) {
            assert.ok(partners.some(row=>row.name === 'FPT'));
        } else assert.ok(table.includes('No sourced existing partner found'));
        if (context.payload.trace.input.name === 'UOB') {
            assert.ok(table.includes('FPT'));
            assert.ok(!table.includes('OurCrowd'));
        }
        for (const person of run('contacts()')) {
            context.contactID=person.id;
            const card = run('renderContactCard(person(contactID))');
            const [glance,detail] = card.split('<details class="contact-card-details">');
            assert.ok(glance.includes(run('escape(person(contactID).name)')));
            assert.ok(glance.includes('data-action="rank-contact"'));
            assert.ok(detail.startsWith('<summary>Details</summary>'));
            assert.ok(detail.includes('<summary>Direct reports'));
            for (const label of ['Relationship:','Channel:','Last touch:','Email: not enriched']) {
                assert.ok(detail.includes(label),label);
                assert.ok(!glance.includes(label),label);
            }
            for (const label of ['Why this person','What they likely care about','Additional contact context']) {
                assert.ok(detail.includes(label),label);
            }
            assert.match(detail, /<h4>(Cold outreach|[^<]+ can connect us)<\/h4>/);
            if (person.channel) assert.ok(detail.includes(run('escape(label(person(contactID).channel))')));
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
        assert len(homes) <= 1, f"UOB: {sentence!r} repeats in {homes}"
    assert "See Why now ↗" in result["research"]


def test_offline_report_payload_runs_through_actual_ui(workspace):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required to run the real UI renderer")
    client, view, _root = workspace
    view = client.get(f"/api/runs/{view['trace']['run_id']}").json()
    assert view["company"]["annual_revenue"]["display"] == "S$13,808 million"
    assert view["company"]["why_now"]
    assert not [row for row in view["company"]["why_now"] if "seated" in row["text"]]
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
        assert.equal((research.match(/class="panel report-section"/g) || []).length,4);
        assert.ok(research.includes('AI Overview'));
        assert.ok(run('renderWhyNow().replace(/<[^>]+>/g, "").includes(escape(state.view.company.why_now[0].text))'));
    """, str(Path(__file__).resolve().parents[1] / "agent/static/app.js")],
        input=json.dumps(view), text=True, capture_output=True, check=False, timeout=15)
    assert rendered.returncode == 0, rendered.stderr


def test_uob_draft_page_and_editor_show_core_why_now_signals(workspace, monkeypatch):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required to run the real UI renderer")
    client, view, _root = workspace
    assert view["trace"]["drafts"] == []
    assert view["sequence"] == []
    contact = next(row for row in view["trace"]["contacts"] if row["include_in_plan"])
    generated = post(client, view, "regenerate", contact_id=contact["id"], only_if_missing=True)
    assert {row["contact"] for row in generated} == {contact["id"]}
    monkeypatch.setattr(core, "research_drafts", lambda *a, **kw: pytest.fail("Replaced saved drafts"))
    assert post(client, view, "regenerate", contact_id=contact["id"], only_if_missing=True) == generated
    view = client.get(f"/api/runs/{view['trace']['run_id']}").json()
    assert view["trace"]["input"]["domain"] == "uob.com.sg"
    rendered = subprocess.run([node, "-e", r"""
        const fs = require('node:fs');
        const vm = require('node:vm');
        const source = fs.readFileSync(process.argv[1], 'utf8');
        const context = vm.createContext({URL, URLSearchParams, payload:JSON.parse(fs.readFileSync(0,'utf8'))});
        const run = code => vm.runInContext(code, context);
        run(source.slice(0, source.indexOf("document.addEventListener('click'")));
        run('state.view=payload; state.contact=contactId(trace().drafts[0])');
        process.stdout.write(JSON.stringify({
            page: run('renderSequence()'),
            editor: run('state.editingDraft=draftKey(activeDraft()); renderSequence()'),
            expected: run('whyNowRows().slice(0,3).map(row => escape(row.text))'),
        }));
    """, str(Path(__file__).resolve().parents[1] / "agent/static/app.js")],
        input=json.dumps(view), text=True, capture_output=True, check=False, timeout=15)
    assert rendered.returncode == 0, rendered.stderr
    result = json.loads(rendered.stdout)
    texts = [row["text"] for row in view["company"]["why_now"]]
    assert any("JBoss and WebSphere" in text for text in texts)
    assert result["expected"]
    for html, opener in ((result["page"], '<aside class="panel draft-why-now"'),
                         (result["editor"], '<aside class="panel draft-why-now"')):
        markup = html.split(opener)[1].split("</aside>")[0]
        card = re.sub(r"<[^>]+>", "", markup)
        assert re.findall(r'aria-hidden="true">(\d)</span>', markup) == [str(n) for n in range(1, len(result["expected"]) + 1)]
        positions = [card.index(text) for text in result["expected"]]
        assert positions == sorted(positions)
        assert markup.count("<li>") == len(result["expected"])
    assert '<form id="edit-draft-form">' in result["editor"].split('<aside')[0]


def test_saved_report_exposes_names_roles_and_reporting_lines(workspace):
    client, view, _root = workspace
    saved = client.get(f"/api/runs/{view['trace']['run_id']}").json()
    people = {row["id"]: row for row in saved["trace"]["contacts"]}
    by_name = {row["name"]: row["id"] for row in people.values()}
    lead, manager = by_name["Federico Burgoni"], by_name["Lawrence Goh"]
    assert people[lead]["reports_to"] == manager
    assert lead in saved["contacts"]["direct_reports"][manager]
    for rows in saved["contacts"]["buying_centres"].values():
        for row in rows:
            assert row["name"] == people[row["id"]]["name"]
            assert row["title"] == people[row["id"]]["title"]
            for child in saved["contacts"]["direct_reports"][row["id"]]:
                assert people[child]["name"] and people[child]["title"]


def test_deprioritise_contact_persists_excludes_and_restores(workspace):
    client, view, _ = workspace
    run_id = view["trace"]["run_id"]
    contact = next(row for row in view["trace"]["contacts"] if row["include_in_plan"])
    contact_id = contact["id"]
    trace_url = f"/api/runs/{run_id}/trace"

    def saved_contact():
        return next(row for row in client.get(trace_url).json()["contacts"] if row["id"] == contact_id)

    response = client.post(f"/api/runs/{run_id}/deprioritise-contact",
                           json={"data": {"contact_id": contact_id, "reason": "   "}})
    assert response.status_code == 400
    assert saved_contact()["include_in_plan"] is True

    post(client, view, "deprioritise-contact", contact_id=contact_id, reason="  Revisit next quarter.  ")
    saved = saved_contact()
    assert saved["include_in_plan"] is False
    assert saved["deprioritised_reason"] == "Revisit next quarter."
    assert datetime.fromisoformat(saved["deprioritised_at"]).utcoffset() is not None
    post(client, view, "reroute")
    assert not any(draft["contact"] == contact_id for draft in core.regenerate(run_id))

    post(client, view, "restore-contact", contact_id=contact_id)
    saved = saved_contact()
    assert saved["include_in_plan"] is True
    assert "deprioritised_reason" not in saved
    assert "deprioritised_at" not in saved


def test_contact_channel_follows_current_route_after_reroute(sequence_workspace):
    client, view, _ = sequence_workspace

    def channels(view):
        return {row["id"]: row["channel"] for group in view["contacts"]["buying_centres"].values() for row in group}

    assert channels(view)["c_linh"] == "warm_intro"
    assert channels(view)["c_maya"] == "email"
    assert post(client, view, "reroute", band="small", reason="Review direct outreach")["name"] == "direct"
    run_id = view["trace"]["run_id"]
    rerouted = client.get(f"/api/runs/{run_id}").json()
    assert channels(rerouted)["c_linh"] == "email"
    assert channels(rerouted)["c_maya"] is None


def test_manual_contact_rank_survives_reload_verify_and_add(workspace):
    client, view, _ = workspace
    run_url = f"/api/runs/{view['trace']['run_id']}"
    original = sorted(view["trace"]["contacts"], key=lambda row: row["rank"])
    lead, manager, *others = original
    assert (lead["name"], manager["name"]) == ("Federico Burgoni", "Lawrence Goh")

    def saved_order():
        return sorted(client.get(run_url).json()["trace"]["contacts"], key=lambda row: row["rank"])

    for invalid in (0, True, 1.5, len(original) + 1):
        response = client.post(f"{run_url}/rank-contact",
                               json={"data": {"contact_id": manager["id"], "rank": invalid}})
        assert response.status_code == 400
    assert saved_order() == original

    post(client, view, "rank-contact", contact_id=manager["id"], rank=1)
    expected = [manager["id"], lead["id"], *(row["id"] for row in others)]
    ranked = saved_order()
    assert [row["id"] for row in ranked] == expected
    assert [row["rank"] for row in ranked] == list(range(1, len(original) + 1))
    assert {row["id"]: row["include_in_plan"] for row in ranked} == {
        row["id"]: row["include_in_plan"] for row in original
    }
    assert lead["id"] in client.get(run_url).json()["contacts"]["direct_reports"][manager["id"]]

    post(client, view, "verify-contact", contact_id=manager["id"])
    added = post(client, view, "add-contact", name="New Test Rep", title="Chief Information Officer")
    assert [row["id"] for row in saved_order()] == [*expected, added["id"]]


def test_deprioritised_connector_cannot_route_or_approve_intro(sequence_workspace):
    client, view, _ = sequence_workspace
    run_id = view["trace"]["run_id"]
    intro = next(row for row in view["trace"]["drafts"] if row["kind"] == "intro_note")
    assert approval.current_route(view["trace"], intro)

    post(client, view, "deprioritise-contact", contact_id="c_maya", reason="Do not ask this connector")
    assert not approval.current_route(core.load_trace(run_id), intro)
    post(client, view, "reroute")
    assert not any(row["id"] == "c_maya" and row["intro_gate"]
                   for row in core.load_trace(run_id)["paths"]["connectors"])

    post(client, view, "restore-contact", contact_id="c_maya")
    post(client, view, "reroute")
    assert approval.current_route(core.load_trace(run_id), intro)


def test_reranking_and_reroute_preserve_the_existing_warm_intro(sequence_workspace):
    client, view, _ = sequence_workspace
    run_id = view["trace"]["run_id"]
    drafts = view["trace"]["drafts"]
    intro = next(row for row in drafts if row["kind"] == "intro_note")
    assert intro["contact"] == "c_linh"

    post(client, view, "rank-contact", contact_id="c_james", rank=1)
    ranked = core.load_trace(run_id)
    assert next(row["rank"] for row in ranked["contacts"] if row["id"] == "c_james") == 1
    assert ranked["drafts"] == drafts
    post(client, view, "reroute")
    rerouted = core.load_trace(run_id)
    assert rerouted["drafts"] == drafts
    assert {path["target_id"] for path in rerouted["paths"]["connectors"] if path["intro_gate"]} == {"c_linh"}
    checks = post(client, view, "checks", contact_ids=["c_linh"], touch=intro["touch"])
    assert next(row["result"] for row in checks if row["id"] == "route_current") == "pass"

    post(client, view, "deprioritise-contact", contact_id="c_linh", reason="Buyer not pursuing this")
    post(client, view, "reroute")
    assert {path["target_id"] for path in core.load_trace(run_id)["paths"]["connectors"] if path["intro_gate"]} == {"c_james"}


def test_reroute_falls_back_to_top_buyer_when_saved_target_has_no_valid_connector(sequence_workspace, monkeypatch):
    client, view, _ = sequence_workspace
    run_id = view["trace"]["run_id"]
    load_yaml = routing.load_yaml

    def replace_connector(path):
        config = load_yaml(path)
        if path == "config/connectors.yml":
            config = {**config, "connectors": [{**config["connectors"][0], "name": "Linh Tran"}]}
        return config

    monkeypatch.setattr(routing, "load_yaml", replace_connector)
    post(client, view, "rank-contact", contact_id="c_james", rank=1)
    post(client, view, "reroute")
    trace = core.load_trace(run_id)
    assert trace["drafts"] == view["trace"]["drafts"]
    assert [(path["name"], path["target_id"]) for path in trace["paths"]["connectors"] if path["intro_gate"]] == [
        ("Linh Tran", "c_james")
    ]


def test_saved_uob_history_and_private_context_through_http(workspace, monkeypatch):
    client, saved, root = workspace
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
    assert row['draft_count'] == len(reopened['trace']['drafts']) == 0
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
    assert view["trace"]["contacts"]
    fact = view["trace"]["facts"][0]
    note = post(client, view, "comment", quote=fact["claim"], section="evidence", author="Rep",
                text="Use this when planning the outreach", fact_id=fact["id"])
    account_note = post(client, view, "comment", quote="UOB", section="account", author="Rep",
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


def test_real_source_failure_blocks_send_even_when_every_warning_is_acknowledged(sequence_workspace):
    client, view, root = sequence_workspace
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


def test_real_dry_run_exports_then_reply_pauses_sequence(sequence_workspace):
    client, view, _root = sequence_workspace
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
    assert [step["status"] for step in sequence] == ["replied", "paused", "paused", "paused"]


def test_dbs_demo_replays_the_same_account_in_two_clean_workspaces(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("DBS demo accessed the network"))
    for key in ("OPENAI_API_KEY", "OPENROUTER_API_KEY", "TAVILY_API_KEY", "EXA_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    snapshots = []
    for laptop in ("first", "second"):
        if laptop == "second":
            # Exercise the Windows default when a loader omits the file encoding.
            for module in (config, trace):
                monkeypatch.setattr(module, "open", partial(open, encoding="cp1252"), raising=False)
        monkeypatch.setattr(run, "ROOT", tmp_path / laptop)
        with TestClient(create_app(offline=True), base_url="http://localhost") as client:
            response = client.post("/api/runs", json={"company": "DBS", "domain": "dbs.com"})
            assert response.status_code == 200, response.text
            view = response.json()
            rid = view["trace"]["run_id"]
            assert client.get(f"/api/runs/{rid}").json() == view
            assert view["company"]["display_name"] == "DBS Group Holdings Ltd (DBS)"
            assert "payment API changes" in view["company"]["proprietary_info"]
            assert view["company"]["crm"]["notes_label"] == "Mock fixture"
            assert all(row["rep_notes"] for row in view["company"]["crm"]["relationships"])
            assert len(view["company"]["crm"]["prior_touches"]) == 3
            assert view["trace"]["source_run_id"] == "r_040128_e232"
            assert view["trace"]["mode"] == "offline"
            assert len(view["trace"]["sources"]) == 109
            assert len(view["trace"]["facts"]) == 15
            assert view["trace"]["report_summary"]["why_now"]
            assert view["business_report"]["sections"]
            assert view["sequence"] == view["trace"]["drafts"] == []
            history = client.get(f"/api/runs/{rid}/outreach-history").json()["entries"]
            assert history == []
            roster = {row["name"]: row for row in view["trace"]["contacts"]}
            assert set(roster) == {"Soh Kian Tiong", "Derrick Goh", "Nimish Panchmatia", "Eugene Huang"}
            eugene = roster["Eugene Huang"]
            assert eugene["title"] == "Chief Information Officer"
            assert eugene["role_status"] == "confirmed"
            assert eugene["id"] in view["ai_overview"]["key_contact_ids"]
            assert "eugene huang" not in view["ai_overview"]["excluded_profile_names"]
            assert any(row["person"] == "Eugene Huang, CIO" for row in view["ai_overview"]["reporting_lines"])
            assert any("Sameer Gupta, formerly DBS" in row["claim"] for row in view["trace"]["ai_overview"]["sections"]["org"])
            assert roster["Nimish Panchmatia"]["linkedin_url"].endswith("/in/nimish-panchmatia-998919")
            if laptop == "second":
                # Exercises opening an existing contact card saved before title normalization.
                saved = run.load_trace(rid)
                old = next(row for row in saved["contacts"] if row["name"] == "Soh Kian Tiong")
                old.update(name="Soh Kian Tiong, CRO", title="Risk Management", id="legacy-soh")
                # Simulate an earlier pilot that stored the incorrect CIO exclusion.
                saved["contacts"] = [row for row in saved["contacts"] if row["id"] != eugene["id"]]
                saved["ai_overview"]["key_contact_ids"].remove(eugene["id"])
                saved["ai_overview"]["excluded_profile_names"].append("eugene huang")
                run.save_trace(saved)
                assert eugene in client.get(f"/api/runs/{rid}").json()["trace"]["contacts"]
            contact_id = "legacy-soh" if laptop == "second" else roster["Soh Kian Tiong"]["id"]
            generated = post(client, view, "regenerate", contact_id=contact_id, only_if_missing=True)
            assert len(generated) == 4
            assert all(row["text"].startswith("Hi Kian Tiong,") for row in generated)
            bodies = {0: set(), 3: set(), 7: set()}
            notes = set()
            for name, contact in roster.items():
                recipient = contact_id if name == "Soh Kian Tiong" else contact["id"]
                drafts = post(client, view, "regenerate", contact_id=recipient, only_if_missing=True)
                note = next(row for row in drafts if row["channel"] == "linkedin")
                body = note["text"].split(", ", 1)[1]
                assert body not in notes and len(note["text"]) <= 300
                notes.add(body)
                emails = [row for row in drafts if row["channel"] == "email"]
                assert [row["day"] for row in emails] == [0, 3, 7]
                assert all(row["writing_pass"]["text"] == row["text"] for row in emails)
                if name == "Eugene Huang":
                    scope = {"contact_ids": [recipient], "touch": 1, "prefer_email": True}
                    checks = {row["id"]: row for row in post(client, view, "checks", **scope)}
                    assert all(checks[key]["result"] == "pass" for key in
                               ("sourced_claims", "verified_numbers", "swap_the_name", "domain_match", "role_status"))
                    checks = {row["id"]: row for row in post(client, view, "checks", **scope,
                                                           recipient_emails={recipient: "test@example.org"})}
                    assert checks["domain_match"]["result"] == "fail"
                    assert "differs from dbs.com" in checks["domain_match"]["detail"]
                for row in emails:
                    body = row["text"].split("\n", 1)[1].strip()
                    assert body not in bodies[row["day"]]
                    bodies[row["day"]].add(body)
                changed = post(client, view, "regenerate", contact_id=recipient)
                original = {r["id"]: r["text"] for r in drafts}
                assert len(changed) == 4
                assert all(r["text"] != original[r["id"]] for r in changed)
                reopened = post(client, view, "regenerate", contact_id=recipient, only_if_missing=True)
                assert [r["text"] for r in changed] == [r["text"] for r in reopened]
            snapshots.append(json.dumps([view, history], sort_keys=True).replace(rid, "RUN"))
    assert snapshots[0] == snapshots[1]


def test_saved_dbs_opener_refreshes_on_reopen_and_regenerate(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    from agent.web_core import CoreBackend
    backend = CoreBackend(offline=True)
    view = backend.start("DBS", domain="dbs.com")
    rid = view["trace"]["run_id"]
    contact = next(c["id"] for c in view["trace"]["contacts"] if c["name"] == "Derrick Goh")
    backend.action(rid, "regenerate", {"contact_id": contact})
    for reopen in (True, False):
        trace = run.load_trace(rid)
        opener = next(d for d in trace["drafts"] if d["kind"] == "first_email")
        assert opener["text"].startswith("Hi Derrick,\n\nI see that DBS and Stripe")
        old = opener["text"].replace("I see that DBS", "DBS", 1)
        opener["text"] = opener["original"]["text"] = opener["writing_pass"]["text"] = old
        opener["guide"]["dbs_email_revision"] = 1
        run.save_trace(trace)
        assert backend.get(rid)["stale_openers"][contact] == [opener["id"]]
        backend.action(rid, "regenerate", {"contact_id": contact, "only_if_missing": reopen})
        saved = backend.get(rid)
        refreshed = next(d for d in saved["trace"]["drafts"] if d["id"] == opener["id"])
        assert refreshed["text"].startswith("Hi Derrick,\n\nI see that DBS and Stripe")
        assert contact not in saved["stale_openers"]


def test_feedback_preferences_and_disputed_facts_reach_next_dbs_draft(tmp_path, monkeypatch):
    from agent import drafts, outreach_feedback, outreach_writer

    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(outreach_feedback, "ROOT", tmp_path)
    for folder in ("config", "knowledge", "rules"):
        (tmp_path / folder).mkdir()
    for file in ("knowledge/positioning.md", "rules/rep-rules.md"):
        shutil.copy(drafts.ROOT / file, tmp_path / file)
    monkeypatch.setattr(drafts, "ROOT", tmp_path)
    monkeypatch.setattr(core, "ROOT", tmp_path)
    updates = {"section": "drafts", "changes": {"email_signals": 2, "include_case_studies": False, "length": "standard"}}
    with TestClient(create_app(offline=True), base_url="http://localhost") as client:
        view = client.post("/api/runs", json={"company": "DBS", "domain": "dbs.com"}).json()
        rid = view["trace"]["run_id"]
        cid = next(c["id"] for c in view["trace"]["contacts"] if c["name"] == "Derrick Goh")
        rows = post(client, view, "regenerate", contact_id=cid)
        assert rows[0]["proof"]
        for lang, greeting in (("id", "Halo"), ("vi", "Chào"), ("en", "Hi")):
            lengths = []
            for length in ("short", "standard"):
                saved = client.post("/api/settings", json={"data": {"section": "drafts", "changes": {
                    "language": lang, "length": length}}})
                assert saved.is_success
                generated = post(client, view, "regenerate", contact_id=cid)
                assert len(generated) == 4
                assert all(r["text"].startswith(greeting + " Derrick,") for r in generated)
                lengths.append(generated[0]["word_count"])
            assert lengths[1] > lengths[0]
            for contact in view["trace"]["contacts"]:
                if contact["id"] == cid or contact["name"] not in {"Eugene Huang", "Soh Kian Tiong", "Nimish Panchmatia"}:
                    continue
                seq = post(client, view, "regenerate", contact_id=contact["id"])
                assert len(seq) == 4, (contact["name"], lang, [r["kind"] for r in seq])


        assert client.post("/api/settings", json={"data": updates}).is_success
    with TestClient(create_app(offline=True), base_url="http://localhost") as client:
        settings = client.get("/api/settings").json()["drafts"]
        assert all(settings[k] == v for k, v in updates["changes"].items())
        rows = post(client, view, "regenerate", contact_id=cid, only_if_missing=True)
        first = rows[0]
        assert "Stripe" in first["text"] and "credit memo" in first["text"]
        assert all(not r["proof"] and "EBANX" not in r["text"] and "devin.ai/customers" not in r["text"] for r in rows)
        facts = drafts.evidence_facts(core.load_trace(rid))
        assert not outreach_writer.missing_signal(first, first["text"], facts)
        assert outreach_writer.missing_signal(first, "I noticed your Stripe agreement.", facts)
        key = first["guide"]["trigger"]
        review = core.submit_research_feedback(rid, kind="wrong", section="Why now", fact_id=key, text="This report was withdrawn.")
        assert review["quote"] and review["status"] == "pending"
        checks = core.run_checks(rid, contact_ids=[cid], touch=1)
        assert any(c["id"] == "disputed_fact" and c["result"] == "fail" for c in checks)
        refreshed = post(client, view, "regenerate", contact_id=cid, only_if_missing=True)
        assert all(key not in r["facts_used"] and "Stripe" not in r["text"] for r in refreshed)
        core.approve_research_feedback(rid, review["id"])
        second = client.post("/api/runs", json={"company": "DBS", "domain": "dbs.com"}).json()
        fresh = post(client, second, "regenerate", contact_id=cid)
        assert all(key not in r["facts_used"] and "Stripe" not in r["text"] for r in fresh)
        assert not outreach_feedback.disputed_research({"input": {"domain": "other.test"}})[0]


def test_live_regeneration_validates_saved_language_and_length(tmp_path, monkeypatch):
    from agent import drafts, outreach_writer

    monkeypatch.setattr(run, "ROOT", tmp_path)
    (tmp_path / "config").mkdir()
    monkeypatch.setattr(core, "ROOT", tmp_path)
    for name in ("knowledge/positioning.md", "rules/rep-rules.md"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        shutil.copy(drafts.ROOT / name, tmp_path / name)
    monkeypatch.setattr(drafts, "ROOT", tmp_path)
    monkeypatch.setattr(outreach_writer, "_live_keys", lambda *_: {"OPENAI_API_KEY": "test"})
    responses = []
    def provider(snapshots, spend, key, prompt, payload):
        if prompt == outreach_writer.SHORTEN:
            assert payload["language"] == "Indonesian" and payload["maximum_words"] == 60
            assert len(payload["body"].split()) == 64
            return {"concise": payload["body"], "compact": payload["body"].replace(
                "Saya ingin memahami prioritas tim operasi Anda saat ini. ", "")}
        assert payload["preferences"]["language"] == "id"
        if "proposals" in payload:
            return {ident: True for ident in payload["proposals"]}
        result = {}
        for ident, touch in payload["touches"].items():
            text = "Halo Derrick,\n\nSaya melihat DBS dan Stripe menjajaki AI untuk nasabah. Di mana Devin bisa membantu tim Anda?\n\nSalam,"
            if touch["day"] == 3:
                text = "Halo Derrick,\n\nDevin bisa membantu tim menguji perubahan.\nApakah Anda punya 15 menit minggu ini untuk membahasnya?\n\nSalam,"
            elif touch["day"] == 7:
                text = "Halo Derrick,\n\nApakah modernisasi platform menjadi prioritas tim Anda?\n\nSalam,"
            elif touch["channel"] == "linkedin":
                text = "Halo Derrick, saya melihat DBS dan Stripe menjajaki AI untuk nasabah. Di mana Devin bisa membantu tim Anda?"
            elif payload["preferences"]["length"] == "short":
                text = text.replace("Di mana", "Jika perubahan pada satu layanan memerlukan pengujian ulang di beberapa tim, Devin bisa membantu menyiapkan pengujian yang dapat dipakai bersama. Dengan begitu, para insinyur bisa memeriksa perubahan sebelum peluncuran dan tetap punya waktu untuk pekerjaan lain. Saya ingin memahami prioritas tim operasi Anda saat ini. Di mana")
                assert len(text.split()) == 64
            elif payload["preferences"]["length"] == "standard" and "revision_notes" in payload:
                assert "opening email has" in payload["revision_notes"][ident]["fix"]
                assert "Add about" in payload["revision_notes"][ident]["fix"]
                text = text.replace("Di mana", "Jika perubahan pada satu layanan memerlukan pengujian ulang di beberapa tim, Devin bisa membantu menyiapkan pengujian yang dapat dipakai bersama. Dengan begitu, para insinyur bisa memeriksa perubahan sebelum peluncuran dan tetap punya waktu untuk pekerjaan lain. Saya ingin memahami apakah pendekatan ini akan berguna bagi tim operasi Anda. Di mana")
            result[ident] = {"subject": "Kapasitas tim", "text": text}
        responses.append(payload)
        return result
    monkeypatch.setattr(outreach_writer, "openai_json", provider)
    with TestClient(create_app(offline=True), base_url="http://localhost") as client:
        view = client.post("/api/runs", json={"company": "DBS", "domain": "dbs.com"}).json()
        trace = view["trace"]
        trace["mode"] = "live"
        core.save_trace(trace)
        cid = next(c["id"] for c in trace["contacts"] if c["name"] == "Derrick Goh")
        for length in ("short", "standard"):
            response = client.post("/api/settings", json={"data": {"section": "drafts", "changes": {
                "length": length, "language": "id", "include_case_studies": False}}})
            assert response.is_success
            rows = post(client, view, "regenerate", contact_id=cid)
            assert all(r.get("writing_pass") and r["text"].startswith("Halo Derrick,") for r in rows)
            assert rows[0]["word_count"] == 55 if length == "short" else rows[0]["word_count"] > 61
        assert any("revision_notes" in p for p in responses)
        saved_copy = core.load_trace(trace["run_id"])["drafts"]
        monkeypatch.setattr(outreach_writer, "openai_json", lambda *args: {})
        failed = client.post(f"/api/runs/{trace['run_id']}/regenerate", json={"data": {"contact_id": cid}})
        assert failed.is_error and "Indonesian" in failed.text
        assert core.load_trace(trace["run_id"])["drafts"] == saved_copy
