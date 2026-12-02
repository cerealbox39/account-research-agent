"""Optional live-recording harness for offline model snapshots.

Set RECORD_MODEL_SNAPSHOTS=1 to run the suite in recording mode:

- Model calls to the configured provider endpoint bypass the offline
  network guards and hit the live API; their results are written into
  the repo snapshot files via the normal Snapshots recording path.
- Every other network operation (Exa, web pages, positioning fetches)
  still hits the offline guard exactly as in normal test runs, so the
  recordings exercise the same deterministic research state the offline
  suite replays.
- Set RECORD_MODEL_SNAPSHOTS_INTERVAL to the minimum number of seconds
  between live model requests when using a rate-limited provider.

Never enabled by default; CI and normal runs are unaffected.
"""

import json
import os

import pytest


@pytest.fixture
def positioning_replay_pages(tmp_path):
    from agent import positioning, sources

    directory = tmp_path / "snapshots" / "company-http"
    directory.mkdir(parents=True)
    for url, domain in positioning.PUBLIC_PAGES:
        filename = f"{sources.stable_key(url, domain)}.json"
        path = directory / filename
        if domain == "docs.devin.ai":
            page = sources.source_result(
                "ok", "Test release notes", url=url, links=[],
                text="2026-11-14 — The release notes describe a new migration workflow.",
            )
            path.write_text(json.dumps(page), encoding="utf-8")
        else:
            path.write_bytes((positioning.ROOT / "tests/fixtures/offline-replay" / "company-http" / filename).read_bytes())


@pytest.fixture
def warm_sequence(tmp_path, monkeypatch):
    """Start at the sequence stage with a known warm path and a cold backup."""
    from agent import core, drafts, routing, run, sources

    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(sources, "request", lambda *a, **kw: pytest.fail("Unit fixture attempted a network request"))

    def company(trace, *_):
        trace["input"].update(domain="example.test", domain_source="given", candidates=[
            {"name": trace["input"]["name"], "domain": "example.test"},
        ])

    def contacts(trace, *_):
        trace["contacts"] = [
            {"id": ident, "name": name, "title": title, "centre": centre, "rank": rank,
             "role_status": status, "include_in_plan": rank < 4, "reports_to": parent,
             "profile_url": f"https://example.test/team/{ident}" if centre != "connector" else None,
             "reason": "Test contact for outreach sequence."}
            for rank, (ident, name, title, centre, status, parent) in enumerate((
                ("c_linh", "Linh Tran", "Core Modernisation Lead", "modernisation_programme", "confirmed", "c_priya"),
                ("c_maya", "Maya Chen", "Staff Engineer, Platform", "connector", "rep-confirmed", "c_james"),
                ("c_james", "James Whitfield", "Head of Platform Engineering", "engineering_platform", "predicted", "c_priya"),
                ("c_priya", "Priya Natarajan", "Chief Information Officer", "executive_sponsor", "confirmed", None),
            ), 1)
        ]

    def evidence(trace, *_):
        trace.update(research_date="2026-11-28", inactive_evidence=[])
        for ident, claim in (
            ("hiring", "The platform team is hiring for Java maintenance."),
            ("project", "The team is planning a rewrite of the payments service."),
            ("tests", "The team announced a payments migration with regression testing."),
            ("ownership", "A platform engineering role is open."),
        ):
            url = f"https://example.test/updates/{ident}"
            trace["sources"].append({"id": f"s_{ident}", "url": url, "type": "newsroom", "status": "ok",
                                     "reason": "Test source"})
            trace["facts"].append({"id": f"f_evidence_{ident}", "source": f"s_{ident}", "claim": claim,
                                   "quote": claim, "event_date": "2026-11-09", "extracted_by": "rules"})
        trace["evidence"] = [
            {"id": f"e_{signal}", "signal": signal, "tier": tier, "score": score,
             "facts": [f"f_evidence_{item}" for item in fact_ids], "contacts": targets,
             "independent_sources": len(fact_ids), "why_it_matters": "A small test task has a clear owner.",
             "suggested_pilot": "Start with regression tests for one service."}
            for signal, tier, score, fact_ids, targets in (
                ("legacy_stack_hiring", "top", 16, ["hiring", "tests"], ["c_james"]),
                ("named_migration", "top", 15, ["project", "tests"], ["c_linh"]),
                ("missing_role", "mid", 6, ["ownership"], ["c_james"]),
            )
        ]

    def route(trace, *_):
        sizing = {
            "employees": {"value": 14000, "label": "confirmed"},
            "engineers": {"value": 800, "label": "predicted"},
            "regulated": {"value": True, "label": "confirmed"},
            "revenue_usd": {"value": 2800000000, "label": "confirmed"},
        }
        trace["deal_size"] = routing.estimate({
            key: {**row, "source": "s_hiring"} for key, row in sizing.items()
        }, routing.load_routing_config())
        trace["paths"].update(warm_path_checked="found", connectors=[
            {"id": "c_maya", "target_id": "c_linh", "intro_gate": True, "score": 50,
             "name": "Maya Chen", "title": "Staff Engineer, Platform", "level": "Likely",
             "cooldown": False, "manual_review": False, "evidence": "Rep-confirmed relationship"},
        ])
        trace["route"].update(name="partner_or_warm_intro", reason="Known connector", cold_fallback=True,
                              actions=["intro_note", "linkedin", "cold_backup_collapsed"])

    def model_answer(_snapshots, _spend, _model, _prompt, inputs, *, schema=None):
        target = inputs["target"]
        return {"drafts": {
            row["id"]: {"text": "\n\n".join(
                ([f"Could you introduce me to {target['name']}, {target['title']}?"]
                 if row["kind"] == "intro_note" else [])
                + (["{{proof}}"] if row["proof"] else [])
                + (["{{fact}}"] if row["fact"] else [])
                + ["{{offer}}"]
            ), "subject": ""}
            for row in inputs["slots"]
        }}

    load_yaml = routing.load_yaml

    def routing_config(path):
        config = load_yaml(path)
        if path == "config/connectors.yml":
            return {**config, "connectors": [
                {"name": "Maya Chen", "account_domain": "example.test", "title": "Staff Engineer, Platform",
                 "path_type": "former_teammate", "relationship": "Rep-confirmed relationship"},
            ]}
        return config

    monkeypatch.setattr(routing, "load_yaml", routing_config)
    monkeypatch.setattr(routing, "connection_rows", lambda *_: ([], True))
    monkeypatch.setattr(core, "research_company", company)
    monkeypatch.setattr(core, "research_contacts", contacts)
    monkeypatch.setattr(core, "research_evidence", evidence)
    old_route = core.research_route
    def route_stage(trace, *args, reuse=False, **kwargs):
        if reuse:
            return old_route(trace, *args, reuse=reuse, **kwargs)
        return route(trace, *args)

    monkeypatch.setattr(core, "research_route", route_stage)
    monkeypatch.setattr(drafts, "model_json", model_answer)
    return lambda **kwargs: core.start_run("Sequence test", domain="example.test", offline=True, **kwargs)


if os.environ.get("RECORD_MODEL_SNAPSHOTS") == "1":
    import json as _json
    from contextvars import ContextVar
    from time import monotonic, sleep
    from unittest.mock import patch

    from agent import model, sources

    _real_request = sources.request
    _orig_json_request = model.json_request
    _provider = model._openai_connection()
    _provider_url = model._completions_url(_provider["OPENAI_BASE_URL"])
    _recording = ContextVar("recording_model_snapshot", default=False)
    _orig_call = sources.Snapshots.call
    _interval = float(os.environ.get("RECORD_MODEL_SNAPSHOTS_INTERVAL", "0"))
    _last_request = None

    def _recording_json_request(url, *, headers=None, payload=None):
        global _last_request
        if _recording.get() and url == _provider_url:
            # Offline traces key snapshots by the fixture model name (gpt-4o-mini),
            # which the Gemini endpoint does not serve. Transcribe the request to
            # the configured live model; the snapshot key is unaffected because
            # keys are computed from the offline inputs, and snapshots do not
            # store the model name.
            if _provider["OPENAI_MODEL"]:
                payload = dict(payload, model=_provider["OPENAI_MODEL"])
            if _interval and _last_request is not None:
                sleep(max(0, _last_request + _interval - monotonic()))
            _last_request = monotonic()
            code, _headers, body = _real_request(url, headers=headers, payload=payload)
            if not 200 <= code < 300:
                return sources.source_result("blocked", f"HTTP {code}" if code else "Request failed or timed out")
            try:
                data = _json.loads(body) if body else {}
            except (ValueError, UnicodeError):
                return sources.source_result("blocked", "Invalid JSON response")
            return sources.source_result("ok", "JSON response", data=data)
        return _orig_json_request(url, headers=headers, payload=payload)

    model.json_request = _recording_json_request

    def _recording_call(self, operation, inputs, live, *, reuse=False):
        if self.offline and operation == "model":
            key = sources.stable_key(*inputs)
            path = self.root / "snapshots" / operation / f"{key}.json"
            if not sources.snapshot_read_path(self.root, path.relative_to(self.root)).is_file():
                log = os.environ.get("RECORD_MODEL_SNAPSHOTS_LOG")
                if log:
                    with open(log, "a", encoding="utf-8") as stream:
                        stream.write(f"{os.environ.get('PYTEST_CURRENT_TEST', '')}\t{path.name}\n")
                token = _recording.set(True)
                try:
                    # Install the recorder's connection only for the missing model call.
                    # Tests can stub or clear their own keys without affecting recording.
                    with patch.dict(os.environ, {key: value or "" for key, value in _provider.items()}):
                        _orig_call(sources.Snapshots(False, root=self.root), operation, inputs, live, reuse=reuse)
                finally:
                    _recording.reset(token)
        return _orig_call(self, operation, inputs, live, reuse=reuse)

    sources.Snapshots.call = _recording_call


@pytest.fixture
def fixture_page_transport(monkeypatch):
    """Exercise existing HTML fixtures with the same logical pages under the new pipeline."""
    from agent import sources

    monkeypatch.setattr(sources.ResearchSite, "fetch", sources.CompanySite.fetch)
