"""Deterministic report views over sourced facts and technology mentions."""
import re

from .evidence_sources import iso_day, recorded_research_date
from .sources import public_url, redact

TECHNOLOGIES = {
    "COBOL": r"\bcobol\b",
    "Mainframe": r"\bmainframes?\b",
    "AS/400": r"\bas/400\b",
    "Java 8": r"\bjava\s*8\b",
    ".NET Framework": r"(?<!\w)\.net framework\b",
    "AngularJS": r"\bangularjs\b",
    "Oracle Forms": r"\boracle forms\b",
    "IBM WebSphere": r"\bibm websphere\b",
    "Ansible Automation Platform": r"\bansible automation platform\b",
    "Core ledger migration": r"\bcore[- ]ledger migration\b",
}
TECH_PATTERNS = {name: re.compile(pattern, re.I) for name, pattern in TECHNOLOGIES.items()}
LIFECYCLE_URLS = {
    "Java 8": "https://endoflife.date/oracle-jdk",
    "AngularJS": "https://endoflife.date/angularjs",
}
ACTIVITY_CATEGORIES = {"pressure", "hook", "evidence", "funding"}
ACTIVITY_DATE_PREFIX = re.compile(r"^\s*(\d{4}-\d{2}-\d{2})(?:T\d\d:\d\d)?\s*[—–:-]\s*")


def fact_sources(trace):
    urls = {row["id"]: public_url(row.get("url")) for row in trace["sources"]}
    for fact in trace["facts"]:
        if url := urls.get(fact["source"]):
            parts = fact["id"].split("_", 2)
            yield (parts[1] if len(parts) == 3 and parts[0] == "f" else None), fact, url


def tech_stack(trace, observations=()):
    reference = recorded_research_date(trace)
    detected, lifecycle = {}, {}

    def observe(url, day, text):
        if not public_url(url) or (reference and day and day > reference):
            return
        for name, pattern in TECH_PATTERNS.items():
            if match := pattern.search(text):
                start = max(0, match.start() - 150)
                claim = redact(text[start:match.end() + 150].strip())
                date = day.isoformat() if day else None
                key = (date or "", url, claim)
                if name not in detected or key > detected[name][0]:
                    detected[name] = (key, {"name": name, "url": url, "event_date": date, "claim": claim})

    for url, _, day, text, _ in observations:
        observe(url, day, text)
    for category, fact, url in fact_sources(trace):
        day = iso_day(fact.get("event_date"))
        if category == "lifecycle" and day and (not reference or day <= reference):
            lifecycle[url] = {"url": url, "event_date": day.isoformat(), "claim": fact["claim"]}
        elif category in ACTIVITY_CATEGORIES | {"engineering", "build"}:
            observe(url, day, fact["claim"])
    return [{**detected[name][1], "lifecycle": lifecycle.get(LIFECYCLE_URLS.get(name))}
            for name in sorted(detected, key=str.casefold)]


def recent_news(trace):
    reference = recorded_research_date(trace)
    news = {}
    for category, fact, url in sorted(fact_sources(trace), key=lambda row: row[1]["id"]):
        day = iso_day(fact.get("event_date"))
        if category not in ACTIVITY_CATEGORIES or not day or (reference and day > reference):
            continue
        claim = fact["claim"]
        event_date = day.isoformat()
        prefix = ACTIVITY_DATE_PREFIX.match(claim)
        normalized = claim[prefix.end():] if prefix and prefix[1] == event_date else claim
        key = (event_date, url, " ".join(normalized.casefold().split()))
        news.setdefault(key, {"fact_id": fact["id"], "event_date": key[0], "url": url, "claim": claim})
    return sorted(news.values(), key=lambda row: (-iso_day(row["event_date"]).toordinal(), row["fact_id"]))
