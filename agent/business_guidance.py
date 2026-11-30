"""Search and synthesis guidance for the four Detailed Report sections."""
from urllib.parse import urlsplit


TOPICS = {
    "company": ("official company profile core products services business segments geographic footprint",
                "business model products customers markets operations"),
    "industry": ("industry market outlook regulation sector trends", "market position direct competitors peer comparison"),
    "financial": ("latest annual report and interim quarterly financial results revenue total income net profit",
                  "investor relations earnings dividend latest funding round stock exchange filing"),
    "news": ("newsroom latest dated company announcements earnings partnerships expansion",
             "recent material news product launches technology strategy leadership"),
}

SECTION_GUIDANCE = {
    "company": "Cover core products and services, business segments or revenue model, customer groups, and geographic footprint. Prioritize current operations over historical milestones.",
    "industry": "Cover named competitors and how they compare, market position, and sector-wide shifts or regulation. Omit standalone company earnings, spending, and announcements.",
    "financial": "For public companies, prioritize the latest annual and interim results, currency, fiscal period, and meaningful changes in income, profit, or dividends. For private companies, cover disclosed financials and the latest priced funding. Preserve qualified ranges and distinguish earnings from funding.",
    "news": "Cover material, dated developments in the last 12 months, newest first. Start each bullet with the event date or month and year. Omit static company facts, awards without material relevance, and undated items.",
}


def report_source_priority(url, domain):
    host = (urlsplit(url).hostname or "").removeprefix("www.")
    domain = domain.removeprefix("www.")
    if host and (host == domain or host.endswith("." + domain)):
        return 2
    if not host or any(host == blocked or host.endswith("." + blocked)
                       for blocked in ("sitesmm.com", "tavily.com", "exa.ai")):
        return -1
    if host in {"sgx.com", "links.sgx.com", "sec.gov", "hkexnews.hk", "asx.com.au", "mas.gov.sg"}:
        return 2
    return 0 if host.endswith(".wikipedia.org") else 1
