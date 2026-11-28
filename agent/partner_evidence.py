"""Account-specific evidence for the configured partner list."""
import re
from typing import Literal, TypedDict
from unicodedata import category

from .contact_research import DATES, event_date
from .evidence_sources import iso_day
from .sources import host, public_url, redact


class PartnerEvidence(TypedDict):
    id: str
    partner: str
    status: Literal["confirmed-with-source", "possible-unconfirmed", "none"]
    source_url: str | None
    event_date: str | None
    summary: str | None


SENTENCE = re.compile(r"(?<=[.!?])\s+")
UNNAMED_CLIENTS = re.compile(
    r"\b(?:(?:unnamed|undisclosed|unidentified) (?:end )?(?:clients?|customers?|banks?)"
    r"|(?:its|their|across|without naming) (?:end )?(?:clients?|customers?)|top \d+ (?:global )?banks)\b", re.I,
)
NEGATION_TOKENS = {"no", "not", "never", "nothing", "none", "neither", "nor", "without", "denied", "deny", "ended", "terminated"}
NON_NEGATING_COMPOUND = re.compile(r"(?<![\w-])no-(?:code|cost|fee|frills|touch)(?![\w-])")
WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)*")
COGNITION_ALLIANCE = re.compile(
    r"\bCognition\b.*\b(?:partnership|partnering|collaboration|alliance)\b"
    r"|\b(?:partnership|partnering|collaboration|alliance)\b.*\bCognition\b", re.I,
)
DATE_PREFIX = rf"(?:(?P<leading_date>{DATES.pattern})\s*[:–—-]\s*)?"
DATE_SUFFIX = rf"(?:\s+(?:on|since|as of) (?P<service_date>{DATES.pattern}))?"
LTM_DELIVERY = re.compile(
    r"\b(?:(?-i:LTM) (?:(?:to|has|is|was|did|does|will|may) )?(?:(?:not|never) )?"
    r"(?:serve(?:s|d)?|serving|(?:deliver|deploy|implement|partner)(?:s|ed|ing)?|"
    r"(?:provid|collaborat)(?:e|es|ed|ing)|built|builds?)|"
    r"(?:partner(?:s|ed|ing)?|collaborat(?:e|es|ed|ing)) with (?-i:LTM)|"
    r"(?:served by|services from) (?-i:LTM))\b", re.I,
)


def name_pattern(name):
    return rf"(?<![\w+]){re.escape(name)}(?![\w+])"


def partner_name_pattern(name):
    pattern = name_pattern(name)
    return rf"(?-i:{pattern})" if len(name) <= 5 and name.isalpha() and name.isupper() else pattern


def relationship_pattern(partner, account, kind):
    services = r"(?:(?:consulting|technology|engineering|moderni[sz]ation|integration|managed) )?services"
    role = r"(?:the |a )?(?:named )?(?:systems integrator|delivery partner|service provider)"
    delivers = (
        rf"(?:serves|served|(?:provides|provided|delivers|delivered) {services} (?:to|for)|"
        rf"(?:is|was|has been) {role} for|(?:implemented|deployed|built) "
        r"(?:[\w-]+ ){0,5}(?:platform|system|application|software|infrastructure) for)"
    )
    receives = rf"(?:is|was) served by|receives {services} from|received {services} from"
    if kind == "technology":
        receives += r"|uses|used"
    return re.compile(rf"{DATE_PREFIX}(?:{partner} {delivers} {account}|{account} (?:{receives}) {partner})"
                      rf"{DATE_SUFFIX}[.!]?", re.I)


def sentence_key(text):
    return " ".join(text.split()).rstrip(".!")


def has_negation(sentence):
    text = "".join("-" if category(char) == "Pd" or char == "−" else char for char in sentence.casefold())
    text = NON_NEGATING_COMPOUND.sub(" ", text).replace("-", " ").replace("’", "'").replace("ʼ", "'")
    return any(word in NEGATION_TOKENS or word.endswith("n't") for word in WORD.findall(text))


def detect_partner_evidence(account, pages, facts, config) -> list[PartnerEvidence]:
    domain = account["domain"]
    name = account["name"]
    domain_input = name.lower().removeprefix("https://").removeprefix("http://").removeprefix("www.").rstrip("/.") == domain
    rows = []
    dated_sentences = {}
    for source, day, text in facts:
        if (url := public_url(source.get("url"))) and source.get("status") == "ok":
            dated_sentences.setdefault((url, sentence_key(text)), set()).add(day)
    statements = []
    site_names = set()
    for source, text in pages:
        url = public_url(source.get("url"))
        if url and source.get("status") == "ok":
            statements.extend((url, sentence) for sentence in SENTENCE.split(" ".join(text.split())) if sentence)
            if (domain_input and host(url).removeprefix("www.") == domain
                    and (site_name := source.get("homepage_site_name"))):
                site_names.add(site_name)
    names = {name, domain}
    if len(site_names) == 1:
        names.update(site_names)

    for partner in sorted(config["partners"], key=lambda row: row["id"]):
        key, label = partner["id"], partner["name"]
        row: PartnerEvidence = {"id": key, "partner": label, "status": "none",
                                "source_url": None, "event_date": None, "summary": None}
        hits = []
        aliases = partner.get("aliases", ())
        partner_names = {value.casefold() for value in (label, *aliases)}
        partner_pattern = "(?:" + "|".join(partner_name_pattern(value) for value in (*aliases, label)) + ")"
        alias_pattern = re.compile("|".join(partner_name_pattern(value) for value in aliases), re.I) if aliases else None
        pattern = "|".join(name_pattern(value) for value in sorted(names) if value and value.casefold() not in partner_names)
        mentions = re.compile(rf"(?:{partner_pattern}.*(?:{pattern})|(?:{pattern}).*{partner_pattern})", re.I)
        relationship = relationship_pattern(partner_pattern, rf"(?:{pattern})", partner.get("kind"))

        if any(item.get("partner_id") == key and item.get("account_domain") == domain
               and public_url(item.get("source_url")) for item in config.get("partner_accounts", [])):
            row["status"] = "possible-unconfirmed"

        for url, sentence in statements:
            if not pattern or not mentions.search(sentence):
                continue
            dates = dated_sentences.get((url, sentence_key(sentence)), ())
            fact_day = next(iter(dates)) if len(dates) == 1 else None
            match = relationship.fullmatch(sentence)
            if match and not has_negation(sentence):
                explicit_date = match["service_date"] or match["leading_date"]
                day = iso_day(event_date(explicit_date)) if explicit_date else fact_day
                if day:
                    hits.append((day, url, redact(sentence)))
                    continue
            has_partner_context = label != "LTM" or match or LTM_DELIVERY.search(sentence) or (
                alias_pattern and alias_pattern.search(sentence)
            )
            if has_partner_context and not any(pattern.search(sentence) for pattern in (UNNAMED_CLIENTS, COGNITION_ALLIANCE)):
                row["status"] = "possible-unconfirmed"
        if hits:
            day, url, summary = min(hits, key=lambda hit: (-hit[0].toordinal(), hit[1], hit[2]))
            row.update(status="confirmed-with-source", source_url=url, event_date=day.isoformat(), summary=summary)
        rows.append(row)
    return rows
