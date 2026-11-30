"""Temperature-zero structured outputs with exact snapshot keys."""
import json
import time
from urllib.parse import urlsplit, urlunsplit

from ._keys import _KeyStoreError, _resolve_key_group
from .sources import ResearchError, _check_required_live_keys, json_request, redact, source_result, stable_key

DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_BASE_URL = "https://api.openai.com/v1"
GPT_4O_MINI_RATES = (0.15 / 1_000_000, 0.60 / 1_000_000)
RATES = {
    DEFAULT_MODEL: GPT_4O_MINI_RATES,
    "openai/gpt-4o-mini": GPT_4O_MINI_RATES,
    "gemini-3.1-flash-lite": (0.25 / 1_000_000, 1.50 / 1_000_000),
}
INVALID_OPENAI_BASE_URL = "OPENAI_BASE_URL must be an absolute HTTPS URL without credentials or a fragment"
INVALID_OPENAI_MODEL = "OPENAI_MODEL must be one of: " + ", ".join(RATES)
MAX_COMPLETION_TOKENS = 2400
TRANSIENT_ERRORS = {"HTTP 500", "HTTP 502", "HTTP 503", "HTTP 504", "Request failed or timed out"}


def _openai_connection():
    try:
        return _resolve_key_group("GEMINI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL")
    except _KeyStoreError as exc:
        raise ResearchError(str(exc)) from None


def configured_model(config_model, *, offline):
    if not offline and (override := _openai_connection()["OPENAI_MODEL"]):
        try:
            _validate_openai_model(override)
        except ValueError as exc:
            raise ResearchError(str(exc)) from None
        return override
    return config_model or DEFAULT_MODEL


def _validate_openai_model(model):
    if not isinstance(model, str) or model not in RATES:
        raise ValueError(INVALID_OPENAI_MODEL)


def _parse_openai_base_url(base_url):
    try:
        if not isinstance(base_url, str):
            raise ValueError
        parts = urlsplit(base_url)
        if (parts.scheme != "https" or not parts.hostname or parts.port == 0
                or parts.username is not None or parts.fragment or "\\" in base_url
                or any(c.isspace() or ord(c) < 32 for c in base_url)):
            raise ValueError
    except ValueError:
        raise ValueError(INVALID_OPENAI_BASE_URL) from None
    return parts


def _completions_url(base_url):
    try:
        parts = _parse_openai_base_url(base_url or DEFAULT_BASE_URL)
    except ValueError as exc:
        raise ResearchError(str(exc)) from None
    return urlunsplit(parts._replace(path=f"{parts.path.rstrip('/')}/chat/completions"))


FACTS_SCHEMA = {
    "name": "company_facts",
    "schema": {
        "type": "object",
        "properties": {
            "facts": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "section": {
                            "type": "string",
                            "enum": ["build", "engineering", "pressure", "hook", "industry", "hq", "employees", "funding"],
                        },
                        "source_url": {"type": "string"},
                        "event_date": {"type": "string"},
                        "quote": {"type": "string"},
                        "value": {"anyOf": [{"type": "string"}, {"type": "integer"}]},
                    },
                    "required": ["section", "source_url", "event_date", "quote"],
                },
            },
        },
        "required": ["facts"],
    },
}
CONTACTS_SCHEMA = {
    "name": "contacts_response",
    "schema": {
        "type": "object",
        "properties": {
            "contacts": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "title": {"type": "string"},
                        "source_url": {"type": "string"},
                    },
                    "required": ["name", "title", "source_url"],
                },
            },
        },
        "required": ["contacts"],
    },
}
FEEDBACK_SCHEMA = {
    "name": "rule_candidates",
    "schema": {
        "type": "object",
        "properties": {
            "candidates": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "origin": {"type": "string"},
                        "kind": {"type": "string"},
                    },
                    "required": ["text", "origin", "kind"],
                },
            },
        },
        "required": ["candidates"],
    },
}


def response_format_for(prompt, inputs, schema=None):
    if schema is None and isinstance(inputs, dict):
        if "pages" in inputs and "account" in inputs and "facts" in prompt:
            schema = FACTS_SCHEMA
        elif "pages" in inputs and "contacts" in prompt:
            schema = CONTACTS_SCHEMA
        elif isinstance(inputs.get("cards"), list) and inputs["cards"] and all(
            isinstance(card, dict) and isinstance(card.get("signal"), str) for card in inputs["cards"]
        ):
            signals = [card["signal"] for card in inputs["cards"]]
            schema = {
                "name": "evidence_wording",
                "schema": {
                    "type": "object",
                    "properties": {
                        "cards": {
                            "type": "object",
                            "properties": {
                                signal: {
                                    "type": "object",
                                    "properties": {
                                        "why_it_matters": {"type": "string"},
                                        "suggested_pilot": {"type": "string"},
                                    },
                                    "required": ["why_it_matters", "suggested_pilot"],
                                } for signal in signals
                            },
                            "required": signals,
                        },
                    },
                    "required": ["cards"],
                },
            }
        elif isinstance(inputs.get("slots"), list) and inputs["slots"] and all(
            isinstance(slot, dict) and isinstance(slot.get("id"), str) for slot in inputs["slots"]
        ):
            slot_ids = [slot["id"] for slot in inputs["slots"]]
            schema = {
                "name": "outreach_drafts",
                "schema": {
                    "type": "object",
                    "properties": {
                        "drafts": {
                            "type": "object",
                            "properties": {
                                slot_id: {
                                    "type": "object",
                                    "properties": {"text": {"type": "string"}, "subject": {"type": "string"}},
                                    "required": ["text", "subject"],
                                } for slot_id in slot_ids
                            },
                            "required": slot_ids,
                        },
                    },
                    "required": ["drafts"],
                },
            }
        elif {"contact_id", "tags", "text", "edits"} <= inputs.keys():
            schema = FEEDBACK_SCHEMA
    return {"type": "json_schema", "json_schema": schema} if schema else {"type": "json_object"}


def model_snapshot_identity(snapshots, model, prompt, inputs):
    inputs = redact(inputs)
    key = stable_key(model, prompt, inputs)
    if snapshots is not None and snapshots.offline:
        for candidate in (model, *(alt for alt in RATES if alt != model)):
            candidate_key = stable_key(candidate, prompt, inputs)
            if (snapshots.root / "snapshots" / "model" / f"{candidate_key}.json").is_file():
                return candidate, candidate_key
    return model, key


def model_json(snapshots, spend, model, prompt, inputs, *, schema=None):
    model, _ = model_snapshot_identity(snapshots, model, prompt, inputs)
    inputs = redact(inputs)
    response_format = response_format_for(prompt, inputs, schema)

    def live():
        connection = _openai_connection()
        _check_required_live_keys(connection, "GEMINI_API_KEY")
        key = connection["GEMINI_API_KEY"]
        try:
            _validate_openai_model(model)
        except ValueError as exc:
            raise ResearchError(str(exc)) from None
        input_rate, output_rate = RATES[model]
        data = json.dumps(inputs, ensure_ascii=False, sort_keys=True)
        max_input = len((prompt + data).encode("utf-8")) + 64
        estimate = max_input * input_rate + MAX_COMPLETION_TOKENS * output_rate
        url = _completions_url(connection["OPENAI_BASE_URL"])
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        payload = {
            "model": model, "temperature": 0, "response_format": response_format,
            "max_completion_tokens": MAX_COMPLETION_TOKENS,
            "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": data}],
        }
        try:
            for attempt in range(2):
                spend.check(estimate)
                reply = json_request(url, headers=headers, payload=payload)
                if attempt or "data" in reply or reply["reason"] not in TRANSIENT_ERRORS:
                    break
                time.sleep(1)
        except ValueError:
            raise ResearchError("Unable to send the model request; check OPENAI_BASE_URL and GEMINI_API_KEY.") from None
        if "data" not in reply:
            raise ResearchError(f"OpenAI extraction failed: {reply['reason']}")
        data = reply["data"]
        try:
            tokens_in, tokens_out = data["usage"]["prompt_tokens"], data["usage"]["completion_tokens"]
            cost = round(tokens_in * input_rate + tokens_out * output_rate, 8)
        except (KeyError, TypeError, ValueError):
            raise ResearchError("OpenAI did not return valid token usage") from None
        usage = {"tokens_in": tokens_in, "tokens_out": tokens_out, "cost_usd": cost}
        try:
            choice = data["choices"][0]
            result = json.loads(choice["message"]["content"])
            if not isinstance(result, dict) or choice.get("finish_reason") == "length":
                raise ValueError
        except (KeyError, IndexError, TypeError, ValueError):
            spend.add(usage)
            raise ResearchError("OpenAI did not return a complete JSON object") from None
        return source_result("ok", "Structured model response", data=result, **usage)

    record = snapshots.call("model", (model, prompt, inputs), live, reuse=True)
    if not snapshots.offline and not record["cached"]:
        spend.add(record)
    return record["data"]
