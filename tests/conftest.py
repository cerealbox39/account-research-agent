"""Optional live-recording harness for offline model snapshots.

Set RECORD_MODEL_SNAPSHOTS=1 to run the suite in recording mode:

- Model calls to the configured provider endpoint bypass the offline
  network guards and hit the live API; their results are written into
  the repo snapshot files via the normal Snapshots recording path.
- Every other network operation (Exa, web pages, positioning fetches)
  still hits the offline guard exactly as in normal test runs, so the
  recordings exercise the same deterministic research state the offline
  suite replays.

Never enabled by default; CI and normal runs are unaffected.
"""

import os

if os.environ.get("RECORD_MODEL_SNAPSHOTS") == "1":
    import json as _json

    from agent import model, sources

    _real_request = sources.request
    _orig_json_request = sources.json_request

    def _recording_json_request(url, *, headers=None, payload=None):
        if "generativelanguage.googleapis.com" in url or "api.openai.com" in url:
            # Offline traces key snapshots by the fixture model name (gpt-4o-mini),
            # which the Gemini endpoint does not serve. Transcribe the request to
            # the configured live model; the snapshot key is unaffected because
            # keys are computed from the offline inputs, and snapshots do not
            # store the model name.
            if payload and "generativelanguage" in url:
                from agent._keys import _resolve_key_group
                configured = _resolve_key_group("GEMINI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL").get("OPENAI_MODEL")
                if configured:
                    payload = dict(payload, model=configured)
            code, _headers, body = _real_request(url, headers=headers, payload=payload)
            if not 200 <= code < 300:
                return sources.source_result("blocked", f"HTTP {code}" if code else "Request failed or timed out")
            data = _json.loads(body) if body else {}
            return sources.source_result("ok", "JSON response", data=data)
        return _orig_json_request(url, headers=headers, payload=payload)

    sources.json_request = _recording_json_request
    model.json_request = _recording_json_request

    _orig_call = sources.Snapshots.call

    def _recording_call(self, operation, inputs, live, *, reuse=False):
        if operation == "model":
            key = sources.stable_key(*inputs)
            path = self.root / "snapshots" / operation / f"{key}.json"
            if not path.is_file():
                # Flip to live mode for this instance: the missing input is
                # executed against the provider and written through the normal
                # recording path, keyed exactly as offline replay expects.
                self.offline = False
                log = os.environ.get("RECORD_MODEL_SNAPSHOTS_LOG")
                if log:
                    with open(log, "a", encoding="utf-8") as stream:
                        stream.write(f"{os.environ.get('PYTEST_CURRENT_TEST', '')}\t{path.name}\n")
        return _orig_call(self, operation, inputs, live, reuse=reuse)

    sources.Snapshots.call = _recording_call
