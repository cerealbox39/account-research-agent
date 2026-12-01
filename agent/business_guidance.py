"""Search and synthesis guidance for the four Detailed Report sections."""
from urllib.parse import urlsplit


TOPICS = {
    "company": ("official company profile founding year headquarters products business model leadership",
                "value proposition products operating metrics business model management"),
    "industry": ("direct competitors by product valuation comparable peers market position market share",
                 "latest industry-wide news regulation sector trends market outlook"),
    "financial": ("latest financial results revenue growth total income net profit and latest funding round",
                  "investor relations annual and interim earnings growth metrics funding announcement"),
    "news": ("newsroom latest dated market expansions product launches AI announcements and partnerships",
             "recent country expansion product launches artificial intelligence announcements strategic partnerships"),
}

SECTION_GUIDANCE = {
    "company": "Use up to five short bullets. Combine the founding year, headquarters, and core product in one sentence when supported. Then cover the main value proposition, key products and scale metrics, how the company makes money, and the current leaders in separate bullets. Omit unsupported details.",
    "industry": "Use separate short bullets for key competitors by overlapping product and comparable private valuations or public market capitalizations where sourced, the account's position relative to those peers, and recent industry-wide news. Date valuation comparisons and distinguish private valuation from market cap. Omit unsupported peers and standalone company earnings.",
    "financial": "Use separate bullets for the latest priced funding round, latest revenue growth, and other notable financial metrics. Give each metric's currency and fiscal period where disclosed. Keep only the latest reported value of each metric and omit earlier rounds, annual results, or valuations when superseded. Keep annualised revenue and year-over-year growth distinct.",
    "news": "Cover material, dated market expansions, product expansions, AI developments, and new or key partnerships in the last 12 months. Put each development in its own concise bullet, newest first, with its event date or month and year. Keep funding and financial results in Financial.",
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
