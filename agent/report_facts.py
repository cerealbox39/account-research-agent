"""Deterministic report views over sourced facts, annual revenue, why-now triggers, and tech mentions."""
from datetime import date
import re
from urllib.parse import urlparse

from .config import load_yaml
from .evidence_sources import iso_day, recorded_research_date, signal_recency
from .outreach_copy import PHOTO_POSITION_NOTE
from .sources import public_url, redact, scope

TECHNOLOGIES = {
    "COBOL": r"\bcobol\b",
    "Mainframe": r"\bmainframes?\b",
    "AS/400": r"\bas/400\b",
    "Java 8": r"\bjava\s*8\b",
    ".NET Framework": r"(?<!\w)\.net framework\b",
    "AngularJS": r"\bangularjs\b",
    "Oracle Forms": r"\boracle forms\b",
    "IBM WebSphere": r"\bibm websphere\b",
    "Red Hat JBoss EAP": r"\b(?:red hat )?jboss eap\b",
    "Apache HTTP Server": r"\bapache http server\b",
    "Ansible Automation Platform": r"\bansible automation platform\b",
    "OpenShift": r"\bopenshift\b",
    "Kubernetes": r"\bkubernetes\b",
    "PostgreSQL": r"\bpostgresql\b",
    "Hadoop": r"\bhadoop\b",
    "Python": r"\bpython\b",
    "Core ledger migration": r"\bcore[- ]ledger migration\b",
}
TECH_PATTERNS = {name: re.compile(pattern, re.I) for name, pattern in TECHNOLOGIES.items()}
ENGINEERING_AI_TOOLS = {
    name: re.compile(rf"(?<!\w){re.escape(name)}(?!\w)", re.I)
    for name in ("Gemini", "NotebookLM", "Vertex AI", "GitHub Copilot", "Cursor", "Claude Code",
                 "Windsurf", "Devin", "OpenCode", "Amazon Q Developer", "ChatGPT", "Tabnine", "Codex")
}
ENGINEERING_TOOL_LIST = re.compile(
    r"\s+(?P<tools>(?:" + "|".join(pattern.pattern for pattern in ENGINEERING_AI_TOOLS.values())
    + r")(?:(?:\s+(?:on|via|and)\s+|,\s*(?:and\s+)?)(?:"
    + "|".join(pattern.pattern for pattern in ENGINEERING_AI_TOOLS.values()) + r"))*)",
    re.I,
)
INTERNAL_AI_USE = re.compile(
    r"\b(?:us(?:e|es|ed|ing)|employ(?:s|ed|ing)?|adopt(?:s|ed|ing)?|deploy(?:s|ed|ing)?|"
    r"roll(?:s|ed|ing)? out|integrat(?:es|ed|ing))\b", re.I,
)
ENGINEERING_WORK = re.compile(
    r"\b(?:engineering productivity|developer productivity|software development|"
    r"(?:engineers|developers|engineering teams)|(?:generat\w*|writ\w*|review\w*)\b.{0,45}\b(?:tests?|code))\b",
    re.I,
)
NON_INTERNAL_AI_USE = re.compile(
    r"\b(?:not|never|no longer|plans?|planning|will|would|may|might|can|could|evaluat\w*|"
    r"customers?|users?|third[- ]party|integrations?|partners? (?:with|use)|formerly|discontinued)\b",
    re.I,
)
LIFECYCLE_URLS = {
    "Java 8": "https://endoflife.date/oracle-jdk",
    "AngularJS": "https://endoflife.date/angularjs",
}
ACTIVITY_CATEGORIES = {"pressure", "hook", "evidence", "funding", "news"}
ACTIVITY_DATE_PREFIX = re.compile(r"^\s*(\d{4}-\d{2}-\d{2})(?:T\d\d:\d\d)?\s*[—–:-]\s*")
MONTH_NAMES = (
    ("January", "Jan"), ("February", "Feb"), ("March", "Mar"), ("April", "Apr"),
    ("May",), ("June", "Jun"), ("July", "Jul"), ("August", "Aug"),
    ("September", "Sept", "Sep"), ("October", "Oct"), ("November", "Nov"), ("December", "Dec"),
)
MONTH_NUMBERS = {
    name.casefold(): number for number, names in enumerate(MONTH_NAMES, 1) for name in names
}
MONTH_PATTERN = rf"(?:{'|'.join(MONTH_NUMBERS)})\.?"
ORDINAL = r"(?:st|nd|rd|th)"
DAY_PATTERN = rf"\d{{1,2}}{ORDINAL}?"
EXPLICIT_DAY = re.compile(
    rf"\b(?:\d{{4}}-\d{{2}}-\d{{2}}(?:\b|(?=T\d{{2}}:\d{{2}}))"
    rf"|{MONTH_PATTERN}\s+{DAY_PATTERN},?\s+\d{{4}}"
    rf"|{DAY_PATTERN}\s+{MONTH_PATTERN}\s+\d{{4}})\b",
    re.I,
)
CITY_DATELINE_PREFIX = re.compile(
    rf"^\s*[A-Z][A-Za-z .'-]{{1,35}},\s+(?:{DAY_PATTERN}\s+{MONTH_PATTERN}\s+\d{{4}}"
    rf"|{MONTH_PATTERN}\s+{DAY_PATTERN},?\s+\d{{4}})\s*[—–:-]\s*",
    re.I,
)
CITY_DATELINE_INLINE = re.compile(
    rf"(?:^|\s)[A-Z][A-Za-z.'-]{{1,25}}(?:\s+[A-Z][A-Za-z.'-]{{1,20}})?,\s+"
    rf"(?P<date>(?i:{DAY_PATTERN}\s+{MONTH_PATTERN}\s+\d{{4}}|{MONTH_PATTERN}\s+{DAY_PATTERN},?\s+\d{{4}}))\s*[—–-]\s+",
)
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"“'‘])|\n+")
FIRST_PARTY_TYPES = {"newsroom", "ir", "annual_report", "edgar", "company_site", "careers", "blog", "sec"}
GENERIC_COMPANY_TOKENS = {
    "bank", "group", "corp", "corporation", "inc", "incorporated", "ltd", "limited", "pte", "llc",
    "plc", "holdings", "holding", "technologies", "technology", "systems", "solutions", "services",
    "company", "co", "the", "of", "and", "international", "global", "financial", "capital",
}
SELF_REFERENTIAL = re.compile(
    r"\b(?:we|our|the\s+(?:company|bank|group|firm|organisation|organization|team|core[- ]systems\s+team|"
    r"engineering\s+team|platform\s+team|partnership|collaboration)|under\s+the\s+mou|"
    r"total\s+annual\s+(?:revenue|income)|annual\s+(?:total\s+)?(?:revenue|income)|full[- ]year\s+(?:total\s+)?(?:revenue|income))\b",
    re.I,
)
IMPERSONAL_FIRST_PARTY_SUBJECT = re.compile(
    r"^(?:core|payment|payments|batch|platform|service|services|system|systems|api|apis|database|network|"
    r"ledger|settlement|portal|mobile|online|banking|engineering|checkout|login|production|total|annual|full[- ]year)\b",
    re.I,
)
LEADING_ENTITY = re.compile(
    r"^(?:\d{4}-\d{2}-\d{2}\s*[—–-]\s*)?(?:(?:partner|rival|competitor|vendor|supplier|customer)\s+)?"
    r"(?P<entity>[A-Z][A-Za-z0-9&.'-]*(?:\s+[A-Z][A-Za-z0-9&.'-]*){0,3})\s+"
    r"(?:reported|posted|recorded|generated|reached|announced|raised|secured|closed|appointed|named|hired|"
    r"faced|suffered|experienced|disclosed|confirmed|logged|saw|invested|launched|signed|committed|expanded|"
    r"is\s+hiring|plans|will|has)\b",
)


def _company_aliases(company_name, domain):
    aliases = []
    if isinstance(company_name, str) and company_name.strip():
        full = " ".join(company_name.split()).strip()
        aliases.append(full)
        for token in re.findall(r"[A-Za-z0-9]+", full):
            if len(token) >= 3 and token.casefold() not in GENERIC_COMPANY_TOKENS:
                aliases.append(token)
    if isinstance(domain, str) and domain.strip():
        host = domain.strip().casefold().removeprefix("www.").split("/")[0]
        stem = host.split(".")[0]
        if len(stem) >= 3:
            aliases.append(stem)
    seen, out = set(), []
    for item in aliases:
        key = item.casefold()
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def _sentence_mentions_company(sentence, aliases):
    for alias in aliases:
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(alias)}(?![A-Za-z0-9])", sentence, re.I):
            return True
    return False


def _is_company_host(url, domain, aliases):
    if domain and scope(url, domain):
        return True
    host = (urlparse(url).hostname or "").casefold().removeprefix("www.")
    stem = host.split(".")[0] if host else ""
    return bool(stem and any(alias.casefold() in stem for alias in aliases if len(alias) >= 3))


def _belongs_to_company(sentence, *, company_name, domain, url, first_party):
    if not company_name and not domain:
        return True
    aliases = _company_aliases(company_name, domain)
    if not aliases:
        return True
    if _sentence_mentions_company(sentence, aliases):
        return True
    own_site = first_party or _is_company_host(url, domain, aliases)
    if not own_site:
        return False
    cleaned = _clean_plain_sentence(sentence)
    if match := LEADING_ENTITY.match(cleaned):
        entity = match.group("entity").strip()
        if not SELF_REFERENTIAL.match(entity) and not IMPERSONAL_FIRST_PARTY_SUBJECT.match(entity):
            return False
    if match := re.match(
        r"^As\s+(?:a|an|the)\s+[^,]{3,120},\s+(?P<entity>[A-Z][A-Za-z0-9&.'-]*(?:\s+[A-Z][A-Za-z0-9&.'-]*){0,3})\s+"
        r"(?:is|are|was|were|has|have|had|brings|provides|offers|delivers|operates|serves|announced|launched|partnered)\b",
        cleaned,
    ):
        entity = match.group("entity").strip()
        if not SELF_REFERENTIAL.match(entity) and not IMPERSONAL_FIRST_PARTY_SUBJECT.match(entity):
            return False
    if re.match(r"^(?:Mr|Ms|Mrs|Dr)\.?\s+[A-Z][^:]{0,120}\bsaid\s*:", cleaned):
        return False
    return True

CURRENCY_MAP = {
    "s$": "SGD", "sg$": "SGD", "sgd": "SGD",
    "us$": "USD", "usd": "USD", "$": "USD",
    "€": "EUR", "eur": "EUR",
    "£": "GBP", "gbp": "GBP",
    "a$": "AUD", "au$": "AUD", "aud": "AUD",
    "c$": "CAD", "ca$": "CAD", "cad": "CAD",
    "hk$": "HKD", "hkd": "HKD",
    "¥": "JPY", "jpy": "JPY",
    "cny": "CNY", "rmb": "CNY",
    "chf": "CHF",
    "₹": "INR", "inr": "INR",
    "rm": "MYR", "myr": "MYR",
    "idr": "IDR", "thb": "THB", "vnd": "VND", "krw": "KRW", "nzd": "NZD", "twd": "TWD", "php": "PHP",
}
SCALE_MAP = {
    "trillion": 1_000_000_000_000, "tn": 1_000_000_000_000, "t": 1_000_000_000_000,
    "billion": 1_000_000_000, "bn": 1_000_000_000, "b": 1_000_000_000,
    "million": 1_000_000, "mn": 1_000_000, "m": 1_000_000,
    "thousand": 1_000, "k": 1_000,
}
CURRENCY_TOKEN = (
    r"(?:US\$|SG\$|AU\$|CA\$|HK\$|S\$|A\$|C\$|€|£|¥|₹|\$"
    r"|\b(?:USD|SGD|EUR|GBP|AUD|CAD|HKD|JPY|CNY|RMB|CHF|INR|MYR|RM|IDR|THB|VND|KRW|NZD|TWD|PHP)\b)"
)
AMOUNT_PATTERN = re.compile(
    rf"(?P<display>(?P<currency>{CURRENCY_TOKEN})\s*"
    rf"(?P<number>\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    rf"(?:\s*(?P<scale>trillion|billion|million|thousand|tn|bn|mn|[TBK]|M)\b)?)",
)
REVENUE_SIGNAL = re.compile(
    r"\b(?:annual(?:ised|ized)?\s+(?:recurring\s+)?revenue|full[- ]year\s+(?:total\s+)?(?:revenue|income)"
    r"|total\s+annual\s+(?:revenue|income)|annual\s+total\s+income|yearly\s+revenue"
    r"|fiscal[- ]year\s+(?:total\s+)?revenue|FY\s*(?:20)?\d{2}\s+(?:total\s+)?(?:revenue|income)"
    r"|(?:total\s+)?revenue(?:\s+for\s+(?:FY\s*(?:20)?\d{2}|fiscal\s+year|full[- ]year|20\d{2}))"
    r"|(?:total\s+)?revenue\s+(?:of|was|reached|stood\s+at|grew\s+to|rose\s+to|surpassed|exceeded|hit|at)\b"
    rf"|(?:total\s+)?revenue\s+to\s+(?:nearly\s+|about\s+|approximately\s+|over\s+|roughly\s+)?(?={CURRENCY_TOKEN})"
    r"|annual\s+recurring\s+revenue|\bARR\b)",
    re.I,
)
ANNUAL_PERIOD_MARKER = re.compile(
    r"\b(?:annual(?:ised|ized)?|yearly|full[- ]year|fiscal[- ]year|FY\s*(?:20)?\d{2}|trailing\s+twelve\s+months|TTM|ARR)\b",
    re.I,
)
SUB_ANNUAL_MARKER = re.compile(
    r"\b(?:[1-4]Q\d{2}|Q[1-4](?:\s*20\d{2})?|[12]H\d{2}|H[12]\s*20\d{2}"
    r"|(?:first|second|third|fourth)\s+quarter|quarter(?:ly)?|half[- ]year|six[- ]month|nine[- ]month|monthly|MRR)\b",
    re.I,
)
NON_REVENUE_ONLY = re.compile(
    r"\b(?:net\s+profit|operating\s+profit|net\s+interest\s+income|net\s+fee\s+income|trading\s+income"
    r"|assets\s+under\s+management|\bAUM\b|dividend|valuation|market\s+cap|FDI|raised\b.{0,40}\bfunding"
    r"|AI\s+investment|supplementary\s+payout)\b",
    re.I,
)
ESTIMATED_REVENUE = re.compile(
    r"(?:~|\b(?:estimat(?:ed|es|ing)|approx(?:imately|\.)?|about|around|roughly|nearly"
    r"|projected|forecast(?:ed)?|guidance|unofficial|expected|run[- ]rate)\b)",
    re.I,
)
PERIOD_PATTERNS = (
    (re.compile(r"\bFY\s*(20\d{2})\b", re.I), lambda m: f"FY{m[1]}"),
    (re.compile(r"\bFY\s*(\d{2})\b", re.I), lambda m: f"FY{m[1]}"),
    (re.compile(r"\bfiscal\s+year(?:\s+ended\s+[^,.;)]{1,30})?\s+(20\d{2})\b", re.I), lambda m: f"FY{m[1]}"),
    (re.compile(r"\bfull[- ]year\s+(20\d{2})\b", re.I), lambda m: f"FY{m[1]}"),
    (re.compile(r"\b(?:for|in)\s+(20\d{2})\b", re.I), lambda m: m[1]),
    (re.compile(r"\b(?:trailing\s+twelve\s+months|TTM)\b", re.I), lambda _m: "TTM"),
    (re.compile(r"\b(?:annual\s+recurring\s+revenue|ARR)\b", re.I), lambda _m: "ARR"),
)

WHY_NOW_LABELS = {
    "outage_incident": "Outage / incident",
    "ai_investment": "AI investment",
    "funding_round": "Funding round",
    "leadership_change": "Leadership change",
    "legacy_migration_hiring": "Legacy / migration hiring",
}
WHY_NOW_PRIORITY = {
    "outage_incident": 0,
    "ai_investment": 1,
    "funding_round": 2,
    "leadership_change": 3,
    "legacy_migration_hiring": 4,
}
OUTAGE_TRIGGER = re.compile(
    r"\b(?:outages?|downtime|service\s+disruptions?|major\s+incidents?|system\s+failures?"
    r"|disrupted\s+(?:payments|banking|settlement|services|operations)|failed\s+batch)\b",
    re.I,
)
OUTAGE_NEGATION = re.compile(r"\b(?:no|zero|without|avoid(?:ing)?|prevent(?:ing)?)\s+(?:major\s+)?(?:outages?|downtime|disruptions?)\b", re.I)
AI_TERM = re.compile(r"\b(?:AI|artificial\s+intelligence|generative\s+AI|genAI)\b", re.I)
AI_COMMITMENT = re.compile(
    r"\b(?:invest(?:ment|ing|ed|s)?|committ?(?:ed|ing|ment)|spend(?:ing)?|budget|fund(?:ed|ing)"
    r"|moderni[sz](?:e|ing|ation)|transformation|partnership|initiative|scaling\s+AI)\b",
    re.I,
)
FUNDING_TRIGGER = re.compile(
    r"\b(?:raised|secured|closed|announced)\b.{0,100}\b(?:funding|series\s+[a-f]|seed\s+round|pre-seed|venture\s+round|growth\s+round)\b",
    re.I,
)
LEADERSHIP_ACTION = re.compile(r"\b(?:appoint(?:ed|s|ing|ment)|nam(?:ed|es)|joins|joined|hired|promoted)\b", re.I)
LEADERSHIP_ROLE = re.compile(
    r"\b(?:CIO|CTO|CISO|chief\s+(?:technology|information(?:\s+security)?|digital|AI)\s+officer"
    r"|(?:head|vp|vice\s+president|svp|evp)\s+of\s+(?:software\s+|platform\s+|core\s+)?(?:engineering|technology|platform|digital))\b",
    re.I,
)
LEGACY_HIRING_VERB = re.compile(
    r"\b(?:hir(?:e|es|ing)|open\s+[\w\s-]{0,30}role|recruiting|job\s+post|vacanc\w*)\b",
    re.I,
)
LEGACY_HIRING_TARGET = re.compile(
    r"\b(?:cobol|mainframes?|as/400|java\s*8|\.net\s+framework|angularjs|oracle\s+forms"
    r"|migrat\w*|moderni[sz]\w*|legacy|core[- ](?:systems|ledger|banking)|platform\s+engineer)\b",
    re.I,
)
MIGRATION_INITIATIVE_VERB = re.compile(
    r"\b(?:multi-year|strategic\s+priority|needs\s+to\s+rewrite|rewrit(?:e|ing)|replatform\w*)\b",
    re.I,
)
MIGRATION_INITIATIVE_TARGET = re.compile(
    r"\b(?:core[- ](?:ledger|systems|banking)|legacy|batch\s+job|monolith|migrat\w*|moderni[sz]\w*)\b",
    re.I,
)


def fact_sources(trace):
    urls = {row["id"]: public_url(row.get("url")) for row in trace["sources"]}
    for fact in trace["facts"]:
        if url := urls.get(fact["source"]):
            parts = fact["id"].split("_", 2)
            yield (parts[1] if len(parts) == 3 and parts[0] == "f" else None), fact, url


def _tech_snippet(text, pattern):
    for sentence in _split_sentences(text):
        if pattern.search(sentence):
            cleaned = _clean_plain_sentence(sentence)
            if cleaned and len(cleaned) <= 280:
                return redact(cleaned)
    plain = " ".join(re.sub(r"\*\*|^\s*(?:[-*•]|#{1,6})\s+", "", text, flags=re.M).split())
    match = pattern.search(plain)
    if not match:
        return ""
    start = max(0, match.start() - 120)
    end = min(len(plain), match.end() + 140)
    if start > 0:
        space = plain.find(" ", start, match.start())
        start = space + 1 if space != -1 else start
    if end < len(plain):
        space = plain.rfind(" ", match.end(), end)
        end = space if space != -1 else end
    snippet = plain[start:end].strip()
    if start > 0:
        snippet = "…" + snippet
    if end < len(plain):
        snippet = snippet + "…"
    return redact(snippet)


def tech_stack(trace, observations=()):
    reference = recorded_research_date(trace)
    detected, lifecycle = {}, {}
    account = trace.get("input", {})
    domain = account.get("domain")
    aliases = _company_aliases(account.get("name"), domain)
    company_actor = re.compile(
        r"^(?:" + "|".join(re.escape(alias) for alias in sorted(aliases, key=len, reverse=True))
        + r")(?:['’]s)?(?:\s+(?:engineers|developers|engineering teams?|team|is|are|has|have|also|now|currently|already))*\s*$",
        re.I,
    ) if aliases else None

    def observe(url, day, text):
        if not public_url(url) or (reference and day and day > reference):
            return
        for name, pattern in TECH_PATTERNS.items():
            if pattern.search(text):
                claim = _tech_snippet(text, pattern)
                if not claim:
                    continue
                date = day.isoformat() if day else None
                key = (date or "", url, claim)
                if name not in detected or key > detected[name][0]:
                    detected[name] = (key, {"name": name, "url": url, "event_date": date, "claim": claim})
        if not company_actor:
            return
        for sentence in _split_sentences(text):
            claim = _clean_plain_sentence(sentence)
            if not claim or len(claim) > 320 or claim != redact(claim) or NON_INTERNAL_AI_USE.search(claim):
                continue
            adoption = INTERNAL_AI_USE.search(claim)
            if not adoption or not ENGINEERING_WORK.search(claim):
                continue
            tools_used = ENGINEERING_TOOL_LIST.match(claim, adoption.end())
            if not tools_used:
                continue
            actor = claim[:adoption.start()]
            if not company_actor.fullmatch(actor) and not (
                domain and scope(url, domain) and re.fullmatch(
                    r"(?:we|our (?:engineers|developers|engineering teams?))(?:\s+(?:are|have|also|now|currently|already))*\s*",
                    actor, re.I)
            ):
                continue
            for name, pattern in ENGINEERING_AI_TOOLS.items():
                if not pattern.search(tools_used["tools"]):
                    continue
                key = (day.isoformat() if day else "", url, claim)
                if name not in detected or key > detected[name][0]:
                    detected[name] = (key, {"name": name, "url": url, "claim": claim,
                                            "event_date": None, "usage_status": "confirmed_engineering_use"})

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


def recent_news(trace, *, categories=ACTIVITY_CATEGORIES):
    reference = recorded_research_date(trace)
    news = {}
    for category, fact, url in sorted(fact_sources(trace), key=lambda row: row[1]["id"]):
        day = iso_day(fact.get("event_date"))
        if category not in categories or not day or signal_recency(day, reference) not in {"current", "unknown"}:
            continue
        claim = fact["claim"]
        event_date = day.isoformat()
        prefix = ACTIVITY_DATE_PREFIX.match(claim)
        normalized = claim[prefix.end():] if prefix and prefix[1] == event_date else claim
        key = (event_date, url, " ".join(normalized.casefold().split()))
        news.setdefault(key, {"fact_id": fact["id"], "event_date": key[0], "url": url, "claim": claim,
                              **{field: fact[field] for field in ("topic", "published_date", "date_basis") if field in fact}})
    return sorted(news.values(), key=lambda row: (-iso_day(row["event_date"]).toordinal(), row["fact_id"]))


def _parse_day(token):
    cleaned = re.sub(rf"(?<=\d){ORDINAL}\b|[.,]", "", token.strip(), flags=re.I)
    if "-" in cleaned and len(cleaned) >= 10:
        return iso_day(cleaned[:10])
    parts = cleaned.split()
    if len(parts) != 3:
        return None
    first, second, year = parts
    try:
        day_num, month_name = (int(first), second) if first.isdecimal() else (int(second), first)
        return date(int(year), MONTH_NUMBERS[month_name.casefold()], day_num)
    except (KeyError, ValueError):
        return None


def _extract_days(text):
    days = []
    for match in EXPLICIT_DAY.finditer(text):
        day = _parse_day(match.group(0))
        if day and day not in days:
            days.append(day)
    return days


def _page_default_day(text, url, publication_dates):
    if publication_dates and (pub := iso_day(publication_dates.get(url))):
        return pub
    head = text[:700]
    if prefix := ACTIVITY_DATE_PREFIX.match(head):
        if day := iso_day(prefix[1]):
            return day
    if dateline := CITY_DATELINE_INLINE.search(text[:4000]):
        if day := _parse_day(dateline.group("date")):
            return day
    head_days = _extract_days(head)
    return head_days[0] if len(head_days) == 1 else None


def _split_sentences(text):
    blocks = re.split(r"\n+(?=\s*(?:[-*•]\s+|\d+[.)]\s+|#{1,6}\s+))|\n{2,}", text)
    parts = []
    for block in blocks:
        cleaned = " ".join(block.split())
        if not cleaned:
            continue
        parts.extend(part.strip() for part in SENTENCE_SPLIT.split(cleaned) if part.strip())
    return parts


def _clean_plain_sentence(sentence):
    text = " ".join(sentence.split()).strip()
    text = PHOTO_POSITION_NOTE.sub("", text)
    text = re.sub(r"^(?:[-*•]\s+|#{1,6}\s+)", "", text).strip()
    text = text.replace("**", "")
    text = ACTIVITY_DATE_PREFIX.sub("", text).strip()
    text = CITY_DATELINE_PREFIX.sub("", text).strip()
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    if text[-1] not in ".!?":
        text += "."
    return text


NON_ANNUAL_REVENUE = re.compile(
    r"\b(?:ARR|annual\s+recurring\s+revenue|annual(?:ized|ised)\s+revenue|revenue\s+run[- ]rate|run[- ]rate\s+revenue)\b",
    re.I,
)


def _parse_revenue_sentence(sentence):
    if NON_ANNUAL_REVENUE.search(sentence):
        return None
    if (ANNUAL_PERIOD_MARKER.search(sentence) and not SUB_ANNUAL_MARKER.search(sentence)
            and re.search(r"\btotal income\b", sentence, re.I)):
        sentence = re.sub(r"\btotal income\b", "annual total income", sentence, flags=re.I)
    if not REVENUE_SIGNAL.search(sentence):
        return None
    if SUB_ANNUAL_MARKER.search(sentence) and not ANNUAL_PERIOD_MARKER.search(sentence):
        return None
    if NON_REVENUE_ONLY.search(sentence) and not re.search(r"\b(?:annual\s+(?:total\s+)?(?:revenue|income)|total\s+annual\s+(?:revenue|income)|full[- ]year\s+(?:total\s+)?(?:revenue|income)|FY\s*(?:20)?\d{2}\s+(?:total\s+)?(?:revenue|income))\b", sentence, re.I):
        return None
    matches = list(AMOUNT_PATTERN.finditer(sentence))
    best = None
    for idx, match in enumerate(matches):
        prev_end = matches[idx - 1].end() if idx > 0 else 0
        next_start = matches[idx + 1].start() if idx + 1 < len(matches) else len(sentence)
        before = sentence[prev_end:match.start()]
        after = sentence[match.end():next_start]
        rev_before = [m.end() for m in REVENUE_SIGNAL.finditer(before + match.group("currency"))]
        bad_before = [m.end() for m in NON_REVENUE_ONLY.finditer(before)]
        sub_before = [m.end() for m in SUB_ANNUAL_MARKER.finditer(before)]
        ann_before = [m.end() for m in ANNUAL_PERIOD_MARKER.finditer(before)]
        after_clause = re.split(r"[,;.]", after, maxsplit=1)[0]
        ann_after = ANNUAL_PERIOD_MARKER.search(after_clause[:40])
        sub_modifies_revenue = bool(re.search(
            rf"{SUB_ANNUAL_MARKER.pattern}\s+(?:total\s+)?(?:revenue|income)", before, re.I,
        ))
        if bad_before and (not rev_before or bad_before[-1] > rev_before[-1]):
            continue
        if sub_before and (sub_modifies_revenue or (not ann_after and (not ann_before or sub_before[-1] > ann_before[-1]))):
            continue
        if not rev_before and not REVENUE_SIGNAL.search(after[:60]):
            continue
        currency_raw = match.group("currency").strip().casefold()
        currency = CURRENCY_MAP.get(currency_raw)
        if not currency:
            continue
        raw_num = match.group("number").replace(",", "")
        try:
            base = float(raw_num)
        except ValueError:
            continue
        scale_raw = (match.group("scale") or "").casefold()
        multiplier = SCALE_MAP.get(scale_raw, 1)
        value = base * multiplier
        if multiplier == 1 and value < 100_000:
            continue
        if value <= 0:
            continue
        numeric = int(round(value)) if abs(value - round(value)) < 1e-6 else round(value, 2)
        display = " ".join(match.group("display").split())
        best = (numeric, display, currency)
        break
    if best is None:
        return None
    period = "Annual"
    for pattern, formatter in PERIOD_PATTERNS:
        if hit := pattern.search(sentence):
            period = formatter(hit)
            break
    estimated = bool(ESTIMATED_REVENUE.search(sentence))
    return {
        "value": best[0],
        "display": best[1],
        "currency": best[2],
        "period": period,
        "estimated": estimated,
    }


REVENUE_TABLE_ROW = re.compile(
    rf"^\|\s*(?P<label>[^|]*\btotal\s+(?:annual\s+)?(?:income|revenue)\s*\(\s*(?P<currency>{CURRENCY_TOKEN})\s*"
    rf"(?P<scale>trillion|billion|million|thousand|tn|bn|mn)\s*\))[^|]*\|(?P<cells>[^\n]+)",
    re.I | re.M,
)
TABLE_PERIOD_TOKEN = re.compile(r"\b(?:20\d{2}|[1-4]Q\d{2}|[12]H\d{2}|9M\d{2}|FY\d{2,4})\b", re.I)


def _table_header_periods(before):
    lines = [line.strip() for line in before.splitlines() if line.strip()]
    for line in reversed(lines[-10:]):
        if re.fullmatch(r"[\s|:-]+", line):
            continue
        if "|" in line:
            cols = [col.strip() for col in line.strip("|").split("|")]
            periods = []
            for col in cols:
                hits = TABLE_PERIOD_TOKEN.findall(col)
                periods.extend(hits)
            if any(re.fullmatch(r"(?:FY)?20\d{2}", p, re.I) for p in periods):
                return periods
        tokens = TABLE_PERIOD_TOKEN.findall(line)
        if any(re.fullmatch(r"(?:FY)?20\d{2}", t, re.I) for t in tokens):
            return tokens
    return []


def _parse_revenue_tables(text):
    results = []
    for match in REVENUE_TABLE_ROW.finditer(text):
        cells = [cell.strip() for cell in match.group("cells").split("|") if cell.strip()]
        numbers = [cell for cell in cells if re.fullmatch(r"\d{1,3}(?:,\d{3})*(?:\.\d+)?", cell)]
        if not numbers:
            continue
        before = text[max(0, match.start() - 700):match.start()]
        periods = _table_header_periods(before)
        if not periods:
            continue
        # Align the trailing period headers from the right against the trailing numeric columns.
        period_cols = [p for p in periods if p]
        if not period_cols:
            continue
        aligned = list(zip(reversed(period_cols), reversed(numbers)))
        annual_pair = None
        for period_tok, num_tok in aligned:
            if m_year := re.fullmatch(r"(?:FY)?(20\d{2})", period_tok, re.I):
                annual_pair = (m_year.group(1), num_tok)
                break
        if not annual_pair:
            continue
        year, raw_num = annual_pair
        currency_raw = match.group("currency").strip()
        currency = CURRENCY_MAP.get(currency_raw.casefold())
        scale_raw = match.group("scale").strip()
        multiplier = SCALE_MAP.get(scale_raw.casefold(), 1)
        if not currency:
            continue
        try:
            value = float(raw_num.replace(",", "")) * multiplier
        except ValueError:
            continue
        if value <= 0:
            continue
        numeric = int(round(value)) if abs(value - round(value)) < 1e-6 else round(value, 2)
        period = f"FY{year}"
        label = " ".join(match.group("label").split())
        display = f"{currency_raw}{raw_num} {scale_raw}" if currency_raw.endswith("$") or currency_raw in {"€", "£", "¥", "₹"} else f"{currency_raw} {raw_num} {scale_raw}"
        results.append({
            "value": numeric,
            "display": display,
            "currency": currency,
            "period": period,
            "estimated": False,
            "claim": f"{label}: {raw_num} ({period}).",
        })
    return results


def extract_annual_revenue(pages, sources, *, publication_dates=None, reference=None, company_name=None, domain=None):
    source_types = {row["id"]: row.get("type", "") for row in sources}
    candidates = []
    for url, (source_id, text) in sorted(pages.items()):
        if not public_url(url) or not isinstance(text, str) or not text.strip():
            continue
        default_day = _page_default_day(text, url, publication_dates)
        first_party = source_types.get(source_id, "") in FIRST_PARTY_TYPES
        aliases = _company_aliases(company_name, domain)
        own_table_source = (
            (not company_name and not domain)
            or first_party
            or _is_company_host(url, domain, aliases)
        )
        for parsed in (_parse_revenue_tables(text) if own_table_source else ()):
            if reference and default_day and default_day > reference:
                continue
            event_date = default_day.isoformat() if default_day else None
            claim = parsed["claim"]
            if claim != redact(claim):
                continue
            row = {
                "value": parsed["value"],
                "display": parsed["display"],
                "currency": parsed["currency"],
                "period": parsed["period"],
                "claim": claim,
                "url": url,
                "event_date": event_date,
                "recency": signal_recency(default_day, reference),
                "estimated": False,
            }
            rank = (0, 0 if event_date else 1, -(default_day.toordinal()) if default_day else 0, 0 if first_party else 1, url, claim)
            candidates.append((rank, row))
        for raw_sentence in _split_sentences(text):
            if len(raw_sentence) > 500 or raw_sentence != redact(raw_sentence):
                continue
            if not _belongs_to_company(raw_sentence, company_name=company_name, domain=domain, url=url, first_party=first_party):
                continue
            parsed = _parse_revenue_sentence(raw_sentence)
            if not parsed:
                continue
            sentence_days = _extract_days(raw_sentence)
            day = sentence_days[0] if len(sentence_days) == 1 else default_day
            if reference and day and day > reference:
                continue
            event_date = day.isoformat() if day else None
            claim = _clean_plain_sentence(raw_sentence)
            row = {
                "value": parsed["value"],
                "display": parsed["display"],
                "currency": parsed["currency"],
                "period": parsed["period"],
                "claim": claim,
                "url": url,
                "event_date": event_date,
                "recency": signal_recency(day, reference),
                "estimated": parsed["estimated"],
            }
            rank = (
                1 if row["estimated"] else 0,
                0 if event_date else 1,
                -(day.toordinal()) if day else 0,
                0 if first_party else 1,
                url,
                claim,
            )
            candidates.append((rank, row))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    return candidates[0][1]


def annual_revenue(trace):
    reference = recorded_research_date(trace)
    saved = trace.get("annual_revenue")
    if isinstance(saved, dict):
        url = public_url(saved.get("url"))
        value = saved.get("value")
        currency = saved.get("currency")
        period = saved.get("period")
        claim = saved.get("claim")
        if (url and isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0
                and isinstance(currency, str) and currency.strip()
                and isinstance(period, str) and period.strip()
                and isinstance(claim, str) and claim.strip()
                and not NON_ANNUAL_REVENUE.search(f"{period} {claim}")):
            day = iso_day(saved.get("event_date"))
            if not (reference and day and day > reference):
                return {
                    "value": value,
                    "display": saved.get("display") or f"{currency} {value:,}",
                    "currency": currency,
                    "period": period,
                    "claim": redact(claim.strip()),
                    "url": url,
                    "event_date": day.isoformat() if day else None,
                    "recency": signal_recency(day, reference),
                    "estimated": bool(saved.get("estimated", False)),
                }
        return None
    # Financial research can finish after the initial company extraction.
    rows = ((trace.get("business_report") or {}).get("sections") or {}).get("financial", [])
    account = trace.get("input") or {}
    for row in sorted(rows, key=lambda item: item.get("event_date") or "", reverse=True):
        url = public_url(row.get("url"))
        if not url or not isinstance(row.get("claim"), str):
            continue
        revenue = extract_annual_revenue({url: ("financial", row["claim"])}, [],
            publication_dates={url: row.get("event_date")}, reference=reference,
            company_name=account.get("name"), domain=account.get("domain"))
        if revenue:
            return revenue
    # Also check individually sourced facts, including on previously completed runs.
    candidates = []
    for _, fact, url in fact_sources(trace):
        claim_text = fact.get("claim", "")
        if not isinstance(claim_text, str) or claim_text != redact(claim_text):
            continue
        if not _belongs_to_company(claim_text, company_name=account.get("name"), domain=account.get("domain"),
                                   url=url, first_party=False):
            continue
        parsed = _parse_revenue_sentence(claim_text)
        if not parsed:
            continue
        day = iso_day(fact.get("event_date"))
        if reference and day and day > reference:
            continue
        event_date = day.isoformat() if day else None
        claim = _clean_plain_sentence(claim_text)
        row = {
            "value": parsed["value"],
            "display": parsed["display"],
            "currency": parsed["currency"],
            "period": parsed["period"],
            "claim": claim,
            "url": url,
            "event_date": event_date,
            "recency": signal_recency(day, reference),
            "estimated": parsed["estimated"],
        }
        rank = (1 if row["estimated"] else 0, 0 if event_date else 1, -(day.toordinal()) if day else 0, url, claim)
        candidates.append((rank, row))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    return candidates[0][1]


def _classify_why_now_trigger(sentence):
    if OUTAGE_TRIGGER.search(sentence) and not OUTAGE_NEGATION.search(sentence):
        return "outage_incident"
    if FUNDING_TRIGGER.search(sentence):
        return "funding_round"
    if AI_TERM.search(sentence) and AI_COMMITMENT.search(sentence):
        return "ai_investment"
    if LEADERSHIP_ACTION.search(sentence) and LEADERSHIP_ROLE.search(sentence):
        return "leadership_change"
    if ((LEGACY_HIRING_VERB.search(sentence) and LEGACY_HIRING_TARGET.search(sentence))
            or (MIGRATION_INITIATIVE_VERB.search(sentence) and MIGRATION_INITIATIVE_TARGET.search(sentence))):
        return "legacy_migration_hiring"
    return None


def _select_why_now_rows(candidates, reference, limit=5, *, company_name=None, domain=None):
    deduped = {}
    for row in candidates:
        url = public_url(row.get("url"))
        day = iso_day(row.get("event_date"))
        trigger = row.get("trigger")
        claim = row.get("claim", "")
        if not url or not day or trigger not in WHY_NOW_LABELS or not isinstance(claim, str) or not claim.strip():
            continue
        recency = signal_recency(day, reference)
        if recency not in {"current", "unknown"}:
            continue
        text = _clean_plain_sentence(row.get("text") or claim)
        if len(text.split()) < 4 or len(text) > 320 or text != redact(text):
            continue
        if unresolved_partnership_reference(text, company_name=company_name, domain=domain):
            continue
        event_date = day.isoformat()
        norm = " ".join(re.findall(r"\w+", text.casefold()))
        key = (norm, url, event_date)
        entry = {
            "trigger": trigger,
            "label": WHY_NOW_LABELS[trigger],
            "text": text,
            "claim": redact(claim.strip()),
            "url": url,
            "event_date": event_date,
            "recency": recency,
        }
        existing = deduped.get(key)
        if existing is None or WHY_NOW_PRIORITY[trigger] < WHY_NOW_PRIORITY[existing["trigger"]]:
            deduped[key] = entry
    ordered = sorted(
        deduped.values(),
        key=lambda r: (
            0 if r["recency"] == "current" else 1,
            -iso_day(r["event_date"]).toordinal(),
            WHY_NOW_PRIORITY[r["trigger"]],
            r["url"],
            r["text"],
        ),
    )
    selected, remaining, seen_triggers, seen_url_trigger = [], [], set(), set()
    for row in ordered:
        ut = (row["url"], row["trigger"])
        if ut in seen_url_trigger:
            continue
        seen_url_trigger.add(ut)
        if row["trigger"] not in seen_triggers:
            seen_triggers.add(row["trigger"])
            selected.append(row)
        else:
            remaining.append(row)
    return (selected + remaining)[:limit]


def extract_why_now(pages, sources, *, publication_dates=None, reference=None, company_name=None, domain=None):
    source_types = {row["id"]: row.get("type", "") for row in sources}
    candidates = []
    for url, (source_id, text) in sorted(pages.items()):
        if not public_url(url) or not isinstance(text, str) or not text.strip():
            continue
        default_day = _page_default_day(text, url, publication_dates)
        first_party = source_types.get(source_id, "") in FIRST_PARTY_TYPES
        is_job_page = (
            source_types.get(source_id, "") in {"careers_site", "ats_job"}
            or bool(re.search(r"career|vacanc|/job(?:s|/)", urlparse(url).path, re.I))
        )
        for raw_sentence in _split_sentences(text):
            if len(raw_sentence) > 360:
                continue
            trigger = _classify_why_now_trigger(raw_sentence)
            if not trigger or (is_job_page and trigger != "legacy_migration_hiring"):
                continue
            if raw_sentence != redact(raw_sentence) or not _belongs_to_company(
                raw_sentence, company_name=company_name, domain=domain, url=url, first_party=first_party,
            ):
                continue
            sentence_days = _extract_days(raw_sentence)
            day = sentence_days[0] if len(sentence_days) == 1 else default_day
            if signal_recency(day, reference) not in {"current", "unknown"}:
                continue
            candidates.append({
                "trigger": trigger,
                "text": _clean_plain_sentence(raw_sentence),
                "claim": raw_sentence.strip(),
                "url": url,
                "event_date": day.isoformat(),
            })
    return _select_why_now_rows(candidates, reference, company_name=company_name, domain=domain)


def why_now(trace):
    reference = recorded_research_date(trace)
    candidates = []
    if isinstance(trace.get("why_now"), list):
        candidates.extend(row for row in trace["why_now"] if isinstance(row, dict))
    for category, fact, url in fact_sources(trace):
        if category in {"lifecycle", "regulation", "proof", "aitool"}:
            continue
        claim = fact.get("claim", "")
        day = iso_day(fact.get("event_date"))
        if not day or not isinstance(claim, str) or claim != redact(claim):
            continue
        cleaned = _clean_plain_sentence(claim)
        trigger = _classify_why_now_trigger(cleaned)
        if not trigger:
            continue
        candidates.append({
            "trigger": trigger,
            "text": cleaned,
            "claim": claim,
            "url": url,
            "event_date": day.isoformat(),
        })
    account = trace.get("input", {})
    company_name = account.get("name", "")
    selected = _select_why_now_rows(candidates, reference, company_name=company_name, domain=account.get("domain"))
    if company_name:
        from .outreach_copy import plain_fact_opener
        formatted = []
        for row in selected:
            plain = plain_fact_opener(row, company_name)
            if plain and plain != row.get("text"):
                formatted.append({**row, "text": plain, "claim": plain})
            else:
                formatted.append(row)
        return formatted
    return selected


PARTNER_STOPWORDS = {
    "the", "this", "that", "these", "those", "our", "we", "they", "it", "a", "an",
    "its", "their", "key", "new", "global", "local", "regional", "strategic", "leading",
    "bank", "group", "company", "enterprise", "singapore", "asia", "vietnam",
}
PARTNER_ENTITY = r"[A-Z][A-Za-z0-9&+.'-]*(?:\s+(?:[A-Z][A-Za-z0-9&+.'-]*|of|and|&)){0,3}"
PARTNER_ROLE_PATTERNS = (
    (
        re.compile(
            rf"(?P<name>{PARTNER_ENTITY})\s+(?:is|serves as|acts as|was named|appointed as)\s+"
            rf"(?:the\s+|a\s+|an\s+)?(?:named\s+|primary\s+|lead\s+)?(?P<role>delivery partner|implementation partner|systems? integrator|SI|cloud partner|technology partner|strategic partner)\b",
        ),
        None,
    ),
    (
        re.compile(
            rf"\b(?:named\s+|primary\s+|lead\s+)?(?P<role>delivery partner|implementation partner|systems? integrator|cloud partner|technology partner|strategic partner)\s+"
            rf"(?P<name>{PARTNER_ENTITY})\b",
        ),
        None,
    ),
    (
        re.compile(
            rf"\b(?:partnered|partnering|partnership|collaborat(?:ed|ing|ion)|signed\s+(?:an?\s+)?(?:MoU|memorandum of understanding|agreement)|teamed up)\s+with\s+"
            rf"(?P<name>{PARTNER_ENTITY})\b",
        ),
        "strategic partner",
    ),
    (
        re.compile(
            rf"\b(?:MoU|memorandum of understanding|partnership|collaboration)\s+between\s+[^,.]{{2,40}}?\s+and\s+(?P<name>{PARTNER_ENTITY})\b",
        ),
        "strategic partner",
    ),
    (
        re.compile(
            rf"\b(?:CEO|Head|President|Director|MD)\s+of\s+(?P<name>{PARTNER_ENTITY})(?:,\s*[A-Z][A-Za-z0-9&+.'\s-]{{1,30}})?\s*(?:\([^)]*\))?\s+signed\s+(?:an?\s+)?(?:MoU|memorandum of understanding|partnership)\b",
        ),
        "strategic partner",
    ),
)
PARTNER_ROLE_CANONICAL = {
    "delivery partner": "delivery partner",
    "implementation partner": "delivery partner",
    "system integrator": "SI",
    "systems integrator": "SI",
    "si": "SI",
    "cloud partner": "cloud",
    "technology partner": "technology partner",
    "strategic partner": "strategic partner",
}
TECH_PARTNER_ROLES = ("delivery partner", "SI", "cloud", "technology partner")
PARTNER_YEAR_ONLY = re.compile(r"(?:^|\b(?:in|since|during)\s+)(?:19|20)\d{2}\b", re.I)
PARTNER_SUFFIX_STRIP = re.compile(
    r"\s+(?:Asia\s+Pacific|Corporation|Corp\.?|Inc\.?|Ltd\.?|Limited|Pte\.?\s*Ltd\.?|LLC|Group|Holdings)$",
    re.I,
)


def _devin_partner_lookup():
    lookup = {}
    for row in load_yaml("config/partners.yml").get("partners", []):
        pid = row.get("id")
        if not pid:
            continue
        for alias in (row.get("name"), *(row.get("aliases") or ())):
            if isinstance(alias, str) and alias.strip():
                lookup[alias.strip().casefold()] = pid
    return lookup


def _infer_partner_role(sentence, default_role):
    low = sentence.casefold()
    if default_role and default_role.casefold() in PARTNER_ROLE_CANONICAL:
        base = PARTNER_ROLE_CANONICAL[default_role.casefold()]
        if base != "strategic partner":
            return base
    if re.search(r"\b(?:cloud|aws|azure|gcp|google cloud)\b", low):
        return "cloud"
    if re.search(r"\b(?:delivery|implementation)\b", low):
        return "delivery partner"
    if re.search(r"\b(?:systems?\s+integrat(?:ors?|ion)|si)\b", low):
        return "SI"
    if re.search(r"\b(?:ai|technology|digital|modernis|moderniz|automation|software)\b", low):
        return "technology partner"
    return "strategic partner"


PARTNER_NEGATION = re.compile(
    r"\b(?:no|not|never|without|denied|denies|deny|ended|ends|terminated|terminates|declined|rumoured|rumored|considering|no\s+longer)\b"
    r"(?:\s+\w+){0,4}\s+\b(?:partner\w*|collaborat\w*|mou|memorandum|alliance|agreement|deliver\w*)\b"
    r"|\b(?:partner\w*|collaborat\w*|alliance|agreement)\b(?:\s+\w+){0,3}\s+\b(?:ended|terminated|cancelled|canceled|denied|rejected|expired)\b",
    re.I,
)
PARTNER_FIRST_PARTY_SUBJECTS = {"we", "our", "the bank", "the group", "the company", "bank", "group", "company"}
PARTNER_SUBJECT_VERB = re.compile(
    r"\b(?P<subject>(?:The\s+)?[A-Z][A-Za-z0-9&.'-]*(?:\s+[A-Z][A-Za-z0-9&.'-]*){0,3})\s+"
    r"(?:has\s+|have\s+)?(?:partnered|teamed\s+up|collaborated|signed\s+(?:a|an)\s+(?:MOU|memorandum\s+of\s+understanding|partnership|strategic\s+agreement)|entered\s+into\s+(?:a|an)\s+(?:partnership|strategic\s+partnership|alliance|MOU))\b"
)


def _clause_belongs_to_account(clause, company_aliases, *, first_party):
    company_cf = {a.casefold() for a in company_aliases if a}
    subject_match = PARTNER_SUBJECT_VERB.search(clause)
    if subject_match:
        subject = subject_match.group("subject").strip().casefold()
        if subject in PARTNER_FIRST_PARTY_SUBJECTS:
            return first_party or any(alias in clause.casefold() for alias in company_cf if len(alias) >= 3)
        return any(subject == alias or alias in subject.split() for alias in company_cf if len(alias) >= 2)
    if first_party:
        return True
    low = clause.casefold()
    return any(re.search(rf"\b{re.escape(alias)}\b", low) for alias in company_cf if len(alias) >= 2)


INLINE_BULLET = re.compile(r"(?:^|\s+)[•▪▫●◦‣]\s+")


def _bullet_claim(cleaned, pos):
    start, end = 0, len(cleaned)
    for mark in INLINE_BULLET.finditer(cleaned):
        if mark.end() <= pos:
            start = mark.end()
        elif mark.start() >= pos:
            end = mark.start()
            break
    if start == 0 and end == len(cleaned):
        return cleaned
    return _clean_plain_sentence(cleaned[start:end])


def _extract_partner_mentions(sentence, company_aliases, *, first_party=False, patterns=PARTNER_ROLE_PATTERNS):
    cleaned = _clean_plain_sentence(sentence)
    if not cleaned:
        return []
    company_cf = {a.casefold() for a in company_aliases if a}
    found = []
    cursor = 0
    for raw_clause in re.split(r";|\s+while\s+|\s+whereas\s+", cleaned, flags=re.I):
        offset = cleaned.find(raw_clause, cursor)
        cursor = offset + len(raw_clause)
        clause = raw_clause.strip()
        offset += len(raw_clause) - len(raw_clause.lstrip())
        if not clause or PARTNER_NEGATION.search(clause):
            continue
        if not _clause_belongs_to_account(clause, company_aliases, first_party=first_party):
            continue
        for pattern, fallback_role in patterns:
            for match in pattern.finditer(clause):
                raw_name = match.group("name").strip(" .,;:\"'()[]")
                name = PARTNER_SUFFIX_STRIP.sub("", raw_name).strip()
                if not name or len(name) < 2 or len(name) > 48:
                    continue
                words = name.split()
                if words[0].casefold() in PARTNER_STOPWORDS or name.casefold() in company_cf:
                    continue
                if any(alias and (name.casefold() == alias or alias in name.casefold().split()) for alias in company_cf if len(alias) >= 3):
                    continue
                raw_role = match.groupdict().get("role") or fallback_role
                role = _infer_partner_role(_bullet_claim(clause, match.start("name")), raw_role)
                found.append((name, role, _bullet_claim(cleaned, offset + match.start("name"))))
    return found


_PARTNERSHIP_PARTIES = r"\b(?:[Mm][Oo][Uu]|memorandum of understanding|partnership|collaboration)(?:\s+between|,?\s+signed\s+by)\s+"
_PARTNERSHIP_REFERENCE_PATTERNS = PARTNER_ROLE_PATTERNS + (
    (re.compile(rf"{_PARTNERSHIP_PARTIES}(?P<name>{PARTNER_ENTITY}?)\s+and\s+{PARTNER_ENTITY}\b"), "strategic partner"),
    (re.compile(rf"{_PARTNERSHIP_PARTIES}{PARTNER_ENTITY}?\s+and\s+(?P<name>{PARTNER_ENTITY})\b"), "strategic partner"),
)


def unresolved_partnership_reference(claim, *, company_name=None, domain=None):
    text = _clean_plain_sentence(claim)
    return bool(re.match(
        r"^(?:(?:under|through|as part of)\s+)?(?:the|this|that|its|our|their)\s+"
        r"(?:(?:strategic|technology)\s+)?(?:partnership|collaboration|MoU|memorandum of understanding)\b",
        text, re.I,
    )) and not _extract_partner_mentions(
        text, _company_aliases(company_name, domain), first_party=True, patterns=_PARTNERSHIP_REFERENCE_PATTERNS,
    )


def merge_account_partner_mentions(mentions):
    rows = {}
    for row in mentions:
        if not isinstance(row, dict) or not row.get("name"):
            continue
        key = (row["name"].casefold(), row.get("role") in TECH_PARTNER_ROLES)
        if key not in rows or (row.get("event_date") or "") > (rows[key].get("event_date") or ""):
            rows[key] = row
    return [rows[key] for key in sorted(rows)]


def _partner_event_day(claim, fallback):
    days = _extract_days(claim)
    if len(days) == 1:
        return days[0]
    if PARTNER_YEAR_ONLY.search(EXPLICIT_DAY.sub("", claim)):
        return None
    return fallback


def extract_account_partners(pages, sources, *, publication_dates=None, reference=None, company_name=None, domain=None):
    source_types = {row["id"]: row.get("type", "") for row in sources}
    aliases = _company_aliases(company_name, domain)
    lookup = _devin_partner_lookup()
    mentions = []
    for url, (source_id, text) in sorted(pages.items()):
        if not public_url(url) or not isinstance(text, str) or not text.strip():
            continue
        default_day = _page_default_day(text, url, publication_dates)
        first_party = source_types.get(source_id, "") in FIRST_PARTY_TYPES
        own_site = first_party or _is_company_host(url, domain, aliases)
        for raw_sentence in _split_sentences(text):
            if len(raw_sentence) > 360 or raw_sentence != redact(raw_sentence):
                continue
            if not _belongs_to_company(raw_sentence, company_name=company_name, domain=domain, url=url, first_party=first_party):
                continue
            sentence_days = _extract_days(raw_sentence)
            fallback = sentence_days[0] if len(sentence_days) == 1 else default_day
            for name, role, claim in _extract_partner_mentions(raw_sentence, aliases, first_party=own_site):
                day = _partner_event_day(claim, fallback)
                if reference and day and day > reference:
                    continue
                devin_id = lookup.get(name.casefold())
                mentions.append({
                    "name": name,
                    "role": role,
                    "claim": claim,
                    "url": url,
                    "event_date": day.isoformat() if day else None,
                    "on_devin_partner_list": devin_id is not None,
                    "devin_partner_id": devin_id,
                })
    return merge_account_partner_mentions(mentions)


def _eligible_account_partner(role, day, reference):
    recency = signal_recency(day, reference)
    return recency != "future" and (role in TECH_PARTNER_ROLES or recency == "current")


def account_partners(trace):
    reference = recorded_research_date(trace)
    company_name = trace.get("input", {}).get("name")
    domain = trace.get("input", {}).get("domain")
    aliases = _company_aliases(company_name, domain)
    lookup = _devin_partner_lookup()
    rows = {}
    for item in (trace.get("account_partners") or ()):
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        url = public_url(item.get("url"))
        claim = item.get("claim")
        if not (isinstance(name, str) and name.strip() and url and isinstance(claim, str) and claim.strip()):
            continue
        day = _partner_event_day(claim, iso_day(item.get("event_date")))
        role = item.get("role") or "strategic partner"
        if not _eligible_account_partner(role, day, reference):
            continue
        key = name.strip().casefold()
        event_date = day.isoformat() if day else None
        if key in rows and (event_date or "") <= (rows[key]["event_date"] or ""):
            continue
        devin_id = lookup.get(key)
        rows[key] = {
            "name": name.strip(),
            "role": role,
            "claim": redact(claim.strip()),
            "url": url,
            "event_date": event_date,
            "on_devin_partner_list": devin_id is not None,
            "devin_partner_id": devin_id,
        }
    for category, fact, url in fact_sources(trace):
        if category in {"lifecycle", "regulation", "proof", "aitool"}:
            continue
        claim_text = fact.get("claim", "")
        if not isinstance(claim_text, str) or claim_text != redact(claim_text):
            continue
        for name, role, claim in _extract_partner_mentions(claim_text, aliases):
            day = _partner_event_day(claim, iso_day(fact.get("event_date")))
            if not _eligible_account_partner(role, day, reference):
                continue
            event_date = day.isoformat() if day else None
            key = name.casefold()
            devin_id = lookup.get(key)
            entry = {
                "name": name,
                "role": role,
                "claim": claim,
                "url": url,
                "event_date": event_date,
                "on_devin_partner_list": devin_id is not None,
                "devin_partner_id": devin_id,
            }
            existing = rows.get(key)
            if existing is None or ((event_date or "") > (existing["event_date"] or "")):
                rows[key] = entry
    return [rows[k] for k in sorted(rows)]
