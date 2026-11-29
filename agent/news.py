"""Deterministic rules for recent company news from one date-bounded Exa news search."""
import re
from datetime import date

from .evidence_sources import iso_day, recency_cutoff, recorded_research_date, signal_recency
from .report_facts import (
    AI_TERM, _belongs_to_company, _clean_plain_sentence, _company_aliases, _extract_days, _split_sentences,
)
from .sources import MissingSnapshot, public_url, redact, scope, stable_key

NEWS_RESULTS = 10
NEWS_TEXT_CHARS = 3000
NEWS_SENTENCES = 25
NEWS_PER_TOPIC = 2

PERIOD = re.compile(
    r"\b(?:Q[1-4]|[1-4]Q(?:\d{2})?|(?:first|second|third|fourth)[- ]quarter|(?:first|second)[- ]half|"
    r"half[- ]year|full[- ]year|nine[- ]months?|[12]H(?:\d{2})?|H[12]|interim|quarterly)\b",
    re.I,
)
RESULT = re.compile(r"\b(?:results?|net\s+profit|profit|earnings|revenue|net\s+income|margin\s+guidance)\b", re.I)
AI_ROLLOUT_TERM = re.compile(rf"{AI_TERM.pattern}|\b(?:machine\s+learning|large\s+language\s+models?|LLMs?|agentic)\b", re.I)
ROLLOUT = re.compile(
    r"\b(?:deploy\w*|roll(?:s|ed|ing)?\s+out|rollouts?|launch\w*|adopt\w*|introduc\w*|implement\w*|"
    r"integrat\w*|pilot\w*|plans?\s+to|partner\w*)\b",
    re.I,
)
LAUNCH = re.compile(
    r"\b(?:launch\w*|unveil\w*|introduc\w*|roll(?:s|ed|ing)?\s+out|debut\w*|pilot\w*|expand\w*|"
    r"moving|mov(?:es|ed)|push\w*|extend\w*|go(?:es)?\s+live|went\s+live)\b",
    re.I,
)
PRODUCT = re.compile(
    r"\b(?:tokeni[sz]ed|tokeni[sz]ation|blockchain|digital\s+assets?|deposits?|treasury|payments?|settlement|"
    r"app|platform|cards?|accounts?|wallets?|products?|services?|solutions?|corridors?)\b",
    re.I,
)
PAST_YEAR = re.compile(r"\b(?:in|since|from|during|back\s+in)\s+((?:19|20)\d{2})\b", re.I)
# (topic, required patterns, the pattern naming what the account did)
TOPICS = (
    ("quarterly_results", (PERIOD, RESULT), RESULT),
    ("ai_rollout", (AI_ROLLOUT_TERM, ROLLOUT), ROLLOUT),
    ("product_launch", (LAUNCH, PRODUCT), LAUNCH),
)


def _topic_match(sentence):
    for topic, patterns, action in TOPICS:
        if all(pattern.search(sentence) for pattern in patterns):
            return topic, action.search(sentence).start()
    return None, None


def news_topic(sentence):
    return _topic_match(sentence)[0]


def _account_leads(sentence, aliases, topic_start):
    starts = [m.start() for alias in aliases
              if (m := re.search(rf"(?<![A-Za-z0-9]){re.escape(alias)}(?![A-Za-z0-9])", sentence, re.I))]
    return not starts or min(starts) < topic_start


def news_reference(trace):
    if reference := recorded_research_date(trace):
        return reference
    fetched = [day for row in trace.get("sources", []) if (day := iso_day(row.get("fetched_at")))]
    return max(fetched) if fetched else date.today()


def news_query(trace, domain):
    return f"{trace['input'].get('name') or domain} latest news"


def _article_facts(hit, *, url, source_id, reference, company_name, domain):
    published = iso_day(hit.get("publishedDate"))
    title = hit.get("title") if isinstance(hit.get("title"), str) else ""
    text = hit.get("text") if isinstance(hit.get("text"), str) else ""
    first_party = bool(domain and scope(url, domain))
    aliases = _company_aliases(company_name, domain)
    oldest_year = recency_cutoff(reference).year
    facts = []
    for raw in [*_split_sentences(text)[:NEWS_SENTENCES], title]:
        raw = " ".join(raw.split())
        claim = _clean_plain_sentence(raw)
        if len(claim.split()) < 6 or len(claim) > 320 or raw != redact(raw):
            continue
        if not _belongs_to_company(raw, company_name=company_name, domain=domain, url=url, first_party=first_party):
            continue
        topic, topic_start = _topic_match(raw)
        if not topic or not _account_leads(raw, aliases, topic_start):
            continue
        if any(int(year) < oldest_year for year in PAST_YEAR.findall(raw)):
            continue
        days = _extract_days(raw)
        if len(days) > 1:
            continue
        day = days[0] if days else published
        if signal_recency(day, reference) != "current":
            continue
        event = day.isoformat()
        facts.append({
            "id": "f_news_" + stable_key(raw, url, event)[:12], "claim": claim, "source": source_id,
            "event_date": event, "extracted_by": "rules", "quote": raw, "topic": topic,
        })
        break
    return facts


def collect_recent_news(trace, domain, exa):
    """Run one Exa news search bounded to the last 12 months and keep dated, sourced company news."""
    reference = news_reference(trace)
    company_name = trace["input"].get("name") or ""
    search_id = "s_" + stable_key("exa_news_search", "https://api.exa.ai/search")[:12]
    try:
        result = exa.search(
            news_query(trace, domain), category="news", count=NEWS_RESULTS,
            start_published_date=recency_cutoff(reference).isoformat(), text_chars=NEWS_TEXT_CHARS,
        )
    except MissingSnapshot:
        if not exa.snapshots.offline:
            raise
        return [{"id": search_id, "type": "exa_news_search", "url": "https://api.exa.ai/search",
                 "status": "skipped", "reason": "No recorded news search for this offline replay"}], []
    sources = [{"id": search_id, "type": "exa_news_search", "url": "https://api.exa.ai/search",
                **{k: result[k] for k in ("status", "reason", "fetched_at", "snapshot", "cost_usd") if k in result}}]
    facts, per_topic = {}, {}
    for hit in result.get("results", []) if result.get("status") == "ok" else []:
        url = public_url(hit.get("url"))
        if not url:
            continue
        source_id = "s_" + stable_key("exa_news", url)[:12]
        found = _article_facts(hit, url=url, source_id=source_id, reference=reference,
                               company_name=company_name, domain=domain)
        found = [f for f in found if f["id"] not in facts and per_topic.get(f["topic"], 0) < NEWS_PER_TOPIC]
        if not found:
            continue
        if not any(row["id"] == source_id for row in sources):
            sources.append({"id": source_id, "type": "exa_news", "url": url, "status": "ok",
                            "reason": "Dated result from the Exa news search",
                            **{k: result[k] for k in ("fetched_at", "snapshot") if k in result}})
        for fact in found:
            per_topic[fact["topic"]] = per_topic.get(fact["topic"], 0) + 1
            facts[fact["id"]] = fact
    return sources, list(facts.values())
