"""Standard GPT-6.1 Terra prices in USD, including the long-context tier."""

OPENAI_PRIMARY_MODEL = "gpt-6.1-terra"
OPENAI_REASONING_EFFORT = "low"
OPENAI_TOKEN_RATES = (1 / 1_000_000, 5 / 1_000_000)


def terra_cost(tokens_in, tokens_out, *, cached=0, cache_write=0):
    cached = min(tokens_in, cached) if type(cached) is int and cached >= 0 else 0
    cache_write = min(tokens_in - cached, cache_write) if type(cache_write) is int and cache_write >= 0 else 0
    input_rate, output_rate = OPENAI_TOKEN_RATES
    long_context = tokens_in > 272_000
    input_cost = (tokens_in - cached - cache_write + cached * 0.05 + cache_write * 1.25) * input_rate
    output_cost = tokens_out * output_rate
    return input_cost * (2 if long_context else 1) + output_cost * (1.5 if long_context else 1)


def terra_reserve(tokens_in, max_output):
    return terra_cost(tokens_in, max_output, cache_write=tokens_in)
