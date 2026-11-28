"""Temperature-zero structured outputs with exact snapshot keys."""
import json
import os

from .sources import ResearchError, json_request, redact, source_result

DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_BASE_URL = "https://api.openai.com/v1"
GPT_4O_MINI_RATES = (0.15 / 1_000_000, 0.60 / 1_000_000)
RATES = {DEFAULT_MODEL: GPT_4O_MINI_RATES, "openai/gpt-4o-mini": GPT_4O_MINI_RATES}
MAX_COMPLETION_TOKENS = 2400


def configured_model(config_model, *, offline):
    if not offline and (override := os.environ.get("OPENAI_MODEL")):
        return override
    return config_model or DEFAULT_MODEL


def model_json(snapshots, spend, model, prompt, inputs):
    inputs = redact(inputs)

    def live():
        key = os.environ.get("OPENAI_API_KEY")
        if not key:
            raise ResearchError("Live extraction requires OPENAI_API_KEY")
        if model not in RATES:
            raise ResearchError(f"No spend rates configured for OpenAI model {model!r}")
        input_rate, output_rate = RATES[model]
        data = json.dumps(inputs, ensure_ascii=False, sort_keys=True)
        max_input = len((prompt + data).encode("utf-8")) + 64
        spend.check(max_input * input_rate + MAX_COMPLETION_TOKENS * output_rate)
        base_url = os.environ.get("OPENAI_BASE_URL") or DEFAULT_BASE_URL
        reply = json_request(
            f"{base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            payload={
                "model": model, "temperature": 0, "response_format": {"type": "json_object"},
                "max_completion_tokens": MAX_COMPLETION_TOKENS,
                "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": data}],
            },
        )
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
    if not record["cached"]:
        spend.add(record)
    return record["data"]
