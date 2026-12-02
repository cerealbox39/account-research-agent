"""Structured model outputs with exact snapshot keys."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
import json
import os
import re
import time
from threading import Lock
from urllib.parse import urlsplit, urlunsplit

from ._keys import _KeyStoreError, _resolve_key_group
from .openai_pricing import OPENAI_PRIMARY_MODEL, OPENAI_REASONING_EFFORT, OPENAI_TOKEN_RATES, terra_cost, terra_reserve
from .research_execution import EXECUTION
from .sources import ResearchError, Spend, _live_keys, _required_live_keys, json_request, redact, snapshot_read_path, source_result, stable_key

DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_BASE_URL = "https://api.openai.com/v1"
GPT_4O_MINI_RATES = (0.15 / 1_000_000, 0.60 / 1_000_000)
RATES = {
    DEFAULT_MODEL: GPT_4O_MINI_RATES,
    "openai/gpt-4o-mini": GPT_4O_MINI_RATES,
    OPENAI_PRIMARY_MODEL: OPENAI_TOKEN_RATES,
    "gemini-3.1-flash-lite": (0.25 / 1_000_000, 1.50 / 1_000_000),
}
INVALID_OPENAI_BASE_URL = "OPENAI_BASE_URL must be an absolute HTTPS URL without credentials or a fragment"
INVALID_OPENAI_MODEL = "OPENAI_MODEL must be one of: " + ", ".join(RATES)
MAX_COMPLETION_TOKENS = 2400
RECOVERY_COMPLETION_TOKENS = 4800
TRANSIENT_ERRORS = {"HTTP 500", "HTTP 502", "HTTP 503", "HTTP 504", "Request failed or timed out"}
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
GEMINI_FALLBACK_MODEL = "gemini-3.1-flash-lite"
GEMINI_FALLBACK_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
OPENROUTER_LIMITS = {"HTTP 402", "HTTP 429"}


@dataclass
class ModelFallback:
    openrouter_unavailable: bool = False
    used: bool = False
    report_spend: Spend | None = None
    reserved_cost: float = 0.0
    lock: Lock = field(default_factory=Lock)


FALLBACK = ContextVar("research_model_fallback", default=None)


@contextmanager
def model_fallback_scope():
    token = FALLBACK.set(ModelFallback())
    try:
        yield
    finally:
        FALLBACK.reset(token)


class ModelUnavailable(ResearchError):
    """The model endpoint could not supply usable output for this run."""


class OpenRouterUnavailable(ModelUnavailable):
    pass


def note_openrouter_failure():
    if state := FALLBACK.get():
        state.openrouter_unavailable = True


def using_gemini_fallback():
    state = FALLBACK.get()
    return bool(state and state.openrouter_unavailable)


def gemini_fallback_json(snapshots, spend, prompt, inputs, *, schema=None):
    key = _live_keys("GEMINI_API_KEY")["GEMINI_API_KEY"]
    if not key:
        raise ModelUnavailable("Set GEMINI_API_KEY in the environment or config/local-keys.yml to use the Gemini fallback.")
    state = FALLBACK.get()
    spend = spend if spend is not None else (state.report_spend if state and state.report_spend else Spend(0))
    inputs = redact(inputs)
    payload = {
        "model": GEMINI_FALLBACK_MODEL, "temperature": 0, "max_tokens": RECOVERY_COMPLETION_TOKENS,
        "response_format": response_format_for(prompt, inputs, schema),
        "messages": [{"role": "system", "content": prompt},
                     {"role": "user", "content": json.dumps(inputs, ensure_ascii=False, sort_keys=True)}],
    }
    in_rate, out_rate = RATES[GEMINI_FALLBACK_MODEL]

    def live():
        estimate = ((len(json.dumps(payload, ensure_ascii=False).encode("utf-8")) + 64) * in_rate
                    + payload["max_tokens"] * out_rate)
        try:
            spend.check(estimate)
        except ResearchError:
            raise ModelUnavailable("The run's spend cap blocks Gemini fallback.") from None
        reply = json_request(GEMINI_FALLBACK_URL,
                             headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, payload=payload)
        if "data" not in reply:
            raise ModelUnavailable(f"Gemini fallback failed: {reply['reason']}")
        data = reply["data"]
        try:
            usage = data["usage"]
            tokens_in, tokens_out = usage["prompt_tokens"], usage["completion_tokens"]
            cost = round(tokens_in * in_rate + tokens_out * out_rate, 8)
        except (KeyError, TypeError, ValueError):
            raise ModelUnavailable("Gemini fallback did not report token usage.") from None
        billed = {"tokens_in": tokens_in, "tokens_out": tokens_out, "cost_usd": cost}
        value = structured_object(data, payload["response_format"])
        if value is None:
            spend.add(billed)
            raise ModelUnavailable("Gemini fallback did not return a complete JSON object.")
        return source_result("ok", "Gemini fallback response", data=value, **billed)

    with state.lock if state else Lock():
        record = snapshots.call("gemini-fallback", (GEMINI_FALLBACK_MODEL, prompt, inputs, schema), live)
        spend.add(record)
        if state:
            state.used = True
    return record["data"]


def _openai_connection():
    try:
        return _resolve_key_group("GEMINI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL")
    except _KeyStoreError as exc:
        raise ResearchError(str(exc)) from None


def configured_model(config_model, *, offline):
    return (config_model or DEFAULT_MODEL) if offline else live_model()


def live_model(keys=None):
    keys = _live_keys("OPENAI_API_KEY") if keys is None else keys
    return OPENAI_PRIMARY_MODEL if keys.get("OPENAI_API_KEY") else free_model()


def free_model():
    model = os.environ.get("ACCOUNT_REPORT_OPENROUTER_MODEL") or "openrouter/free"
    if model != "openrouter/free" and not re.fullmatch(r"[\w.-]+/[\w.-]+:free", model):
        raise ResearchError("Use openrouter/free or an OpenRouter model ID ending in :free.")
    return model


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
        for candidate in dict.fromkeys((model, *RATES, "openrouter/free")):
            candidate_key = stable_key(candidate, prompt, inputs)
            if snapshot_read_path(snapshots.root, f"snapshots/model/{candidate_key}.json").is_file():
                return candidate, candidate_key
    return model, key


def structured_object(data, response_format=None):
    try:
        choice = data["choices"][0]
        if choice.get("finish_reason") in {"length", "content_filter", "error"}:
            return None
        content = choice["message"]["content"].strip()
        value = json.loads(re.sub(r"^\x60\x60\x60(?:json)?\s*|\s*\x60\x60\x60$", "", content, flags=re.I))
    except (AttributeError, KeyError, IndexError, TypeError, ValueError):
        return None
    if not isinstance(value, dict):
        return None
    schema = (response_format or {}).get("json_schema", {}).get("schema", {})
    types = {"array": list, "object": dict, "string": str}
    for field in schema.get("required", ()):
        expected = types.get(schema.get("properties", {}).get(field, {}).get("type"), object)
        if field not in value or not isinstance(value[field], expected):
            return None
    return value


def openai_json(snapshots, spend, key, prompt, inputs, *, schema=None):
    state = FALLBACK.get()
    spend = spend if spend is not None else (state.report_spend if state and state.report_spend else Spend(0))
    inputs = redact(inputs)
    response_format = response_format_for(prompt, inputs, schema)
    schema_fields = response_format.get("json_schema", {}).get("schema")
    system = prompt + "\nReturn exactly one complete JSON object."
    if schema_fields:
        system += "\nExpected JSON structure: " + json.dumps(schema_fields, ensure_ascii=False)
    user = {"role": "user", "content": json.dumps(inputs, ensure_ascii=False, sort_keys=True)}
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    lock = state.lock if state else Lock()

    def live():
        for attempt, max_tokens in enumerate((MAX_COMPLETION_TOKENS, RECOVERY_COMPLETION_TOKENS)):
            instruction = system + (" Keep the answer concise enough to finish." if attempt else "")
            payload = {
                "model": OPENAI_PRIMARY_MODEL, "reasoning_effort": OPENAI_REASONING_EFFORT,
                "max_completion_tokens": max_tokens, "store": False, "service_tier": "default",
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": instruction}, user],
            }
            estimate = terra_reserve(len(json.dumps(payload, ensure_ascii=False).encode("utf-8")) + 64, max_tokens)
            with lock:
                try:
                    spend.check(estimate + (state.reserved_cost if state else 0))
                except ResearchError:
                    raise ModelUnavailable("The run’s spend cap prevents OpenAI analysis.") from None
                if state:
                    state.reserved_cost += estimate
            usage = {}
            try:
                if attempt and (execution := EXECUTION.get()):
                    execution.activity("OpenAI", calls=0, retries=1)
                reply = json_request(f"{DEFAULT_BASE_URL}/chat/completions", headers=headers, payload=payload)
                data = reply.get("data")
                usage = chat_completion_usage(data)
                billed = data.get("usage") if isinstance(data, dict) else None
                details = billed.get("prompt_tokens_details") if isinstance(billed, dict) else None
                details = details if isinstance(details, dict) else {}
                usage["cost_usd"] = terra_cost(usage.get("tokens_in", 0), usage.get("tokens_out", 0),
                                              cached=details.get("cached_tokens"), cache_write=details.get("cache_write_tokens"))
            except ValueError:
                raise ModelUnavailable("Unable to send the OpenAI request.") from None
            finally:
                with lock:
                    spend.add(usage)
                    if state:
                        state.reserved_cost = max(0.0, state.reserved_cost - estimate)
            if "data" not in reply:
                reason = reply.get("reason") or "no response"
                if not attempt and reason in TRANSIENT_ERRORS | {"Invalid JSON response"}:
                    continue
                raise ModelUnavailable(f"OpenAI analysis could not complete ({reason}).")
            if (result := structured_object(data, response_format)) is not None:
                return source_result("ok", "Structured OpenAI response", data=result, **usage)
        raise ModelUnavailable("OpenAI did not return a complete JSON object.")

    record = snapshots.call("model", (OPENAI_PRIMARY_MODEL, prompt, inputs), live, reuse=True)
    return record["data"]


def model_json(snapshots, spend, model, prompt, inputs, *, schema=None):
    if not snapshots.offline:
        if key := _live_keys("OPENAI_API_KEY").get("OPENAI_API_KEY"):
            return openai_json(snapshots, spend, key, prompt, inputs, schema=schema)
        if using_gemini_fallback():
            return gemini_fallback_json(snapshots, spend, prompt, inputs, schema=schema)
        model = free_model()
    model, _ = model_snapshot_identity(snapshots, model, prompt, inputs)
    inputs = redact(inputs)
    response_format = response_format_for(prompt, inputs, schema)

    def live():
        key = _required_live_keys("OPENROUTER_API_KEY")["OPENROUTER_API_KEY"]
        data = json.dumps(inputs, ensure_ascii=False, sort_keys=True)
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        payload = {
            "model": model, "temperature": 0, "response_format": response_format,
            "max_tokens": MAX_COMPLETION_TOKENS, "provider": {"require_parameters": True},
            "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": data}],
        }
        execution = EXECUTION.get()
        attempts = 0

        def send(body):
            nonlocal attempts
            if attempts and execution:
                execution.activity("OpenRouter", calls=0, retries=1)
            attempts += 1
            return json_request(OPENROUTER_URL, headers=headers, payload=body)

        try:
            for attempt in range(2):
                reply = send(payload)
                if attempt or "data" in reply or reply["reason"] not in TRANSIENT_ERRORS:
                    break
                time.sleep(1)
            if "data" not in reply and response_format["type"] == "json_schema" and reply["reason"] in {
                "HTTP 400", "HTTP 404", "HTTP 422",
            }:
                # The free pool may not have a route that supports strict schemas.
                payload = {**payload, "response_format": {"type": "json_object"}}
                reply = send(payload)
            if "data" not in reply and reply["reason"] in {"HTTP 400", "HTTP 404", "HTTP 422"}:
                plain = {k: v for k, v in payload.items() if k not in {"response_format", "provider", "temperature"}}
                shape = json.dumps(response_format.get("json_schema", {}).get("schema", {}))
                plain["messages"] = [{"role": "system", "content": f"{prompt}\nReturn only a JSON object. Schema: {shape}"},
                                     payload["messages"][1]]
                payload = plain
                reply = send(payload)
            for attempt in range(2):
                if "data" not in reply and reply["reason"] != "Invalid JSON response":
                    break
                data = reply.get("data")
                usage = chat_completion_usage(data)
                if (result := structured_object(data, response_format)) is not None:
                    return source_result("ok", "Structured model response", data=result, **usage)
                spend.add(usage)
                if attempt:
                    raise OpenRouterUnavailable("OpenRouter did not return a complete JSON object")
                system, user = payload["messages"]
                correction = "Return one complete JSON object. Omit lower-priority entries if needed to fit."
                reply = send({**payload, "max_tokens": RECOVERY_COMPLETION_TOKENS,
                              "messages": [{**system, "content": f"{system['content']}\n{correction}"}, user]})
        except ValueError:
            raise ResearchError("Unable to send the OpenRouter request.") from None
        reason = reply["reason"]
        error_type = OpenRouterUnavailable if reason in OPENROUTER_LIMITS | TRANSIENT_ERRORS else ResearchError
        raise error_type(f"OpenRouter request failed: {reason}")

    try:
        record = snapshots.call("model", (model, prompt, inputs), live, reuse=True)
    except OpenRouterUnavailable:
        if not _live_keys("GEMINI_API_KEY")["GEMINI_API_KEY"]:
            raise
        note_openrouter_failure()
        return gemini_fallback_json(snapshots, spend, prompt, inputs, schema=schema)
    if not snapshots.offline and not record["cached"]:
        spend.add(record)
    return record["data"]


def chat_completion_usage(data):
    usage = data.get("usage") if isinstance(data, dict) else None
    totals = {"cost_usd": 0}
    if isinstance(usage, dict):
        for field, key in (("tokens_in", "prompt_tokens"), ("tokens_out", "completion_tokens")):
            count = usage.get(key)
            if type(count) is int and count >= 0:
                totals[field] = count
    return totals
