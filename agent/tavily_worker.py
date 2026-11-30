"""Run the pinned Company Research Agent collectors in their own Python environment."""
import asyncio
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys


FALLBACK_TOPICS = {
    "company": ("official company profile products services headquarters", "annual report employees headcount"),
    "industry": ("industry classification and market position", "industry trends and competitors"),
    "financial": ("latest annual report revenue earnings audited financial results", "latest funding round or stock exchange listing"),
    "news": ("recent company newsroom announcements", "recent engineering AI and technology news"),
}


def resilient_planner(generate, category):
    async def plan(context, prompt):
        try:
            async for event in generate(context, prompt):
                if event.get("type") == "queries_complete" and not event.get("queries"):
                    continue
                yield event
                if event.get("type") == "queries_complete":
                    return
        except Exception:
            # Provider errors can contain credentials or raw response bodies.
            pass
        company = context["company"]
        domain = context["company_url"].removeprefix("https://")
        topics = FALLBACK_TOPICS[category]
        queries = [f'"{company}" {topics[0]} site:{domain}', f'"{company}" {topics[1]}']
        yield {"type": "queries_complete", "queries": queries, "count": len(queries)}

    return plan


async def collect(payload):
    # The parent runs this worker with the upstream checkout as its working directory.
    sys.path.insert(0, str(Path.cwd()))
    from backend.llm import LLMConfig
    from backend.nodes.collector import Collector
    from backend.nodes.curator import Curator
    from backend.nodes.enricher import Enricher
    from backend.nodes.grounding import GroundingNode
    from backend.nodes.researchers import CompanyAnalyzer, FinancialAnalyst, IndustryAnalyzer, NewsScanner

    model = payload["model"]
    if model != "openrouter/free" and not model.endswith(":free"):
        raise ValueError("Expected a free OpenRouter model.")
    config = LLMConfig.resolve(payload["openrouter_key"], model)
    key = payload["tavily_key"]
    analysts = {"company": CompanyAnalyzer, "industry": IndustryAnalyzer,
                "financial": FinancialAnalyst, "news": NewsScanner}
    state = await GroundingNode().run(payload["account"])

    async def research(category, factory):
        try:
            analyst = factory(key, config)
            analyst.generate_queries = resilient_planner(analyst.generate_queries, category)
            search = analyst.search_documents

            def limited_search(context, queries):
                return search(context, list(dict.fromkeys(queries))[:3])

            analyst.search_documents = limited_search
            failed = False
            async for event in analyst.analyze(dict(state, messages=[])):
                if event.get("type") in {"error", "query_error"}:
                    failed = True
                if f"{category}_data" in event:
                    data = event[f"{category}_data"]
                    return data if data or not failed else None
        except Exception:
            # Keep any other categories that succeeded. Upstream exception bodies can contain account details.
            return None
        return {}

    results = await asyncio.gather(*(research(category, factory) for category, factory in analysts.items()))
    state.update({f"{category}_data": result or {} for category, result in zip(analysts, results)})
    state = await Collector().run(state)
    state = await Curator().run(state)
    state = await Enricher(key).run(state)
    return {
        "categories": {
            category: [{"url": url, "title": doc.get("title", ""),
                        "text": (doc.get("raw_content") or doc.get("content") or "")[:16000],
                        "full_text": bool(doc.get("raw_content"))}
                       for url, doc in state.get(f"curated_{category}_data", {}).items()]
            for category in analysts
        },
        "failed": [category for category, result in zip(analysts, results) if result is None],
    }


if __name__ == "__main__":
    with redirect_stdout(sys.stderr):
        output = asyncio.run(collect(json.load(sys.stdin)))
    json.dump(output, sys.stdout)
