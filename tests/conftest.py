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

import os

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
            if not path.is_file():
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
