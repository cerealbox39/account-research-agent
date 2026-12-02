from agent.evidence_sources import recency_cutoff
from datetime import date

from agent.news import collect_preferred_news, collect_recent_news, news_topic
from agent.report_facts import _select_why_now_rows, recent_news
from agent.sources import Exa, MissingSnapshot

UOB_HITS = [
    {
        "url": "https://sbr.com.sg/videos/uob-pushes-tokenised-deposits-toward-commercial-treasury-use-0",
        "title": "UOB pushes tokenised deposits toward commercial treasury use",
        "publishedDate": "2026-11-20T02:00:00.000Z",
        "text": "UOB is moving tokenised deposits toward commercial treasury use and expanding blockchain-based "
                "settlement across ASEAN corridors on Swift's ledger. Watch the full interview.",
    },
    {
        "url": "https://www.uob.com.sg/uobgroup/newsroom/news-releases/2026/multilingual-ai.page",
        "title": "UOB to deploy A*STAR multilingual AI",
        "publishedDate": "2026-11-18T00:00:00.000Z",
        "text": "UOB announced plans to deploy A*STAR's multilingual AI solution to support customer engagement "
                "across ASEAN.",
    },
    {
        "url": "https://www.businesstimes.com.sg/companies-markets/uob-q3-2026-results",
        "title": "UOB Q3 profit",
        "publishedDate": "2026-11-04T09:00:00.000Z",
        "text": "UOB reported Q3 net profit of S$1.25 billion, supported by record fee income from wealth, cards, "
                "and loans, while trimming 2026 margin guidance amid higher funding costs.",
    },
    {
        "url": "https://www.businesstimes.com.sg/companies-markets/uob-q1-2025-results",
        "title": "UOB Q1 2025 profit",
        "publishedDate": "2025-05-02T09:00:00.000Z",
        "text": "UOB reported first-quarter net profit of S$1.49 billion on steady fee income.",
    },
    {
        "url": "https://example.com/uob-undated",
        "title": "UOB app",
        "text": "UOB launched a new digital wallet product for small businesses in Singapore.",
    },
    {
        "url": "https://example.com/uob-future",
        "title": "UOB future card",
        "publishedDate": "2027-03-01T00:00:00.000Z",
        "text": "UOB will launch a new travel card product for regional customers.",
    },
    {
        "url": "https://example.com/dbs-treasury",
        "title": "DBS treasury launch",
        "publishedDate": "2026-11-10T00:00:00.000Z",
        "text": "DBS launched a tokenised treasury deposit platform for corporate clients across Asia.",
    },
]


class FakeSnapshots:
    def __init__(self, offline=False, reply=None):
        self.offline = offline
        self.reply = reply
        self.calls = []

    def call(self, operation, inputs, live, **_):
        self.calls.append((operation, inputs[0]))
        if self.reply is None:
            raise MissingSnapshot(f"Missing offline snapshot for {operation}")
        return {**self.reply, "snapshot": "snapshots/exa-search/news.json"}


class FakeSpend:
    def add(self, record):
        pass


def trace(research_date="2026-11-30"):
    return {"input": {"name": "UOB", "domain": "uob.com.sg"}, "research_date": research_date,
            "sources": [], "facts": []}


def news_exa(hits, *, offline=False):
    reply = {"status": "ok", "reason": "Results returned", "results": hits, "cost_usd": 0.017,
             "fetched_at": "2026-11-30T01:00:00+00:00"}
    return Exa(FakeSnapshots(offline=offline, reply=reply), FakeSpend())


def test_news_search_is_one_date_bounded_exa_news_query():
    exa = news_exa([])
    collect_recent_news(trace(), "uob.com.sg", exa)
    assert len(exa.snapshots.calls) == 1
    operation, payload = exa.snapshots.calls[0]
    assert operation == "exa-search"
    assert payload["query"] == "UOB latest news"
    assert payload["category"] == "news"
    assert payload["startPublishedDate"] == "2025-11-30T00:00:00.000Z"
    assert payload["contents"] == {"text": {"maxCharacters": 3000}}
    assert "linkedin.com" in payload["excludeDomains"]


def test_exa_search_without_dates_keeps_existing_payload():
    exa = news_exa([])
    exa.search("uob.com.sg company newsroom", category="company")
    _, payload = exa.snapshots.calls[0]
    assert "startPublishedDate" not in payload and "contents" not in payload


def test_saved_serpapi_key_does_not_replace_exa_and_empty_opt_in_falls_back(monkeypatch):
    monkeypatch.delenv("ACCOUNT_SEARCH_PROVIDER", raising=False)
    monkeypatch.setenv("SERPAPI_API_KEY", "test-only")
    exa = news_exa([])
    google_calls = []

    def empty_google(*args):
        google_calls.append(args)
        return {"status": "empty", "results": []}

    monkeypatch.setattr(exa, "_google_search", empty_google)
    exa.search("UOB latest news")
    assert not google_calls
    monkeypatch.setenv("ACCOUNT_SEARCH_PROVIDER", "serpapi")
    exa.search("UOB latest news")
    assert len(google_calls) == 1
    assert len(exa.snapshots.calls) == 2


def test_serpapi_search_filters_domains_and_retains_only_dated_readable_news(tmp_path, monkeypatch):
    from urllib.parse import parse_qs, urlsplit
    from agent import sources

    monkeypatch.setenv("SERPAPI_API_KEY", "test-only")
    monkeypatch.setenv("ACCOUNT_SEARCH_PROVIDER", "serpapi")
    article = "https://techcrunch.com/airwallex"

    def google(url):
        params = parse_qs(urlsplit(url).query)
        assert params["tbm"] == ["nws"]
        assert "site:techcrunch.com" in params["q"][0]
        return {"data": {"news_results": [
            {"link": article, "title": "Airwallex funding", "date": "Jun 25, 2026"},
            {"link": "https://example.com/news", "title": "Unrelated", "date": "Jun 25, 2026"},
        ]}}

    monkeypatch.setattr(sources, "json_request", google)
    monkeypatch.setattr(sources.CompanySite, "fetch", lambda *args, **kwargs: {
        "status": "ok", "text": "Airwallex raised $320 million in Series H funding.",
    })
    exa = Exa(sources.Snapshots(False, tmp_path), sources.Spend(1))
    result = exa.search("Airwallex funding", category="news", start_published_date="2026-01-01",
                        include_domains=["techcrunch.com"], text_chars=200)
    assert result["results"] == [{
        "url": article, "title": "Airwallex funding", "publishedDate": "2026-06-25",
        "text": "Airwallex raised $320 million in Series H funding.",
    }]
    assert "test-only" not in (tmp_path / result["snapshot"]).read_text()


def test_preferred_news_uses_publishers_and_labels_macro_publication_dates():
    exa = news_exa([
        {"url": "https://techcrunch.com/uob-funding", "title": "UOB issues covered bonds to fund regional growth",
         "publishedDate": "2026-11-23"},
        {"url": "https://techwireasia.com/apac-policy", "title": "Asia Pacific regulators introduce new rules for digital infrastructure",
         "publishedDate": "2026-11-24"},
        {"url": "https://unrelated.example/apac-policy", "title": "Asia Pacific regulators introduce new rules for digital infrastructure",
         "publishedDate": "2026-11-24"},
    ])
    sources, facts = collect_preferred_news(trace(), "uob.com.sg", exa)
    assert [payload["includeDomains"] for _, payload in exa.snapshots.calls] == [
        ["techinasia.com"], ["techcrunch.com"], ["techcrunch.com"], ["links.sgx.com"],
        ["businesstimes.com.sg", "techwireasia.com", "techday.asia"],
    ]
    assert [fact["topic"] for fact in facts] == ["funding_round", "macro_news"]
    assert facts[1]["date_basis"] == "publication"
    assert all("unrelated.example" not in source["url"] for source in sources)


def test_recency_cutoff_handles_leap_day():
    assert recency_cutoff(date(2028, 2, 29)) == date(2027, 2, 28)


def test_collect_recent_news_keeps_uob_announcements_and_results():
    sources, facts = collect_recent_news(trace(), "uob.com.sg", news_exa(UOB_HITS))
    by_topic = {fact["topic"]: fact for fact in facts}
    assert set(by_topic) == {"product_launch", "ai_rollout", "quarterly_results"}
    assert by_topic["product_launch"]["event_date"] == "2026-11-20"
    assert "tokenised deposits toward commercial treasury use" in by_topic["product_launch"]["claim"]
    assert by_topic["ai_rollout"]["event_date"] == "2026-11-18"
    assert "A*STAR's multilingual AI" in by_topic["ai_rollout"]["claim"]
    assert by_topic["quarterly_results"]["event_date"] == "2026-11-04"
    assert "Q3 net profit of S$1.25 billion" in by_topic["quarterly_results"]["claim"]
    for fact in facts:
        assert fact["id"].startswith("f_news_") and fact["extracted_by"] == "rules"
        assert fact["quote"] in next(h["text"] for h in UOB_HITS if fact["claim"].rstrip(".") in h["text"])
    urls = {row["url"] for row in sources if row["type"] == "exa_news"}
    assert not any(skip in url for url in urls for skip in ("q1-2025", "undated", "future", "dbs"))
    assert sources[0]["type"] == "exa_news_search" and sources[0]["snapshot"]

    report_trace = {**trace(), "sources": sources, "facts": facts}
    news = recent_news(report_trace)
    assert [row["event_date"] for row in news] == ["2026-11-20", "2026-11-18", "2026-11-04"]


def test_missing_offline_news_snapshot_is_skipped_without_live_call():
    exa = Exa(FakeSnapshots(offline=True), FakeSpend())
    sources, facts = collect_recent_news(trace(), "uob.com.sg", exa)
    assert facts == []
    assert sources[0]["status"] == "skipped"


def test_offline_news_reference_falls_back_to_recorded_fetch_date():
    replay = {**trace(None), "sources": [{"id": "s_1", "type": "company_site", "fetched_at": "2026-06-15T03:00:00+00:00"}]}
    exa = news_exa([])
    collect_recent_news(replay, "uob.com.sg", exa)
    assert exa.snapshots.calls[0][1]["startPublishedDate"] == "2025-06-15T00:00:00.000Z"


def test_news_topics_cover_launches_ai_and_results():
    assert news_topic("UOB reported third-quarter earnings ahead of estimates.") == "quarterly_results"
    assert news_topic("UOB rolled out generative AI assistants to relationship managers.") == "ai_rollout"
    assert news_topic("UOB launched a tokenised treasury deposit service.") == "product_launch"
    assert news_topic("UOB sponsored a marathon in Singapore.") is None


def test_recent_news_drops_activity_older_than_twelve_months():
    report_trace = {
        **trace(),
        "sources": [{"id": "s_a", "url": "https://www.uob.com.sg/a"}, {"id": "s_b", "url": "https://www.uob.com.sg/b"}],
        "facts": [
            {"id": "f_hook_current", "claim": "UOB expanded cross-border income.", "source": "s_a", "event_date": "2026-01-10"},
            {"id": "f_hook_stale", "claim": "UOB expanded regional connectivity.", "source": "s_b", "event_date": "2025-11-29"},
            {"id": "f_news_boundary", "claim": "UOB launched a new card product.", "source": "s_b", "event_date": "2025-11-30"},
        ],
    }
    assert [row["fact_id"] for row in recent_news(report_trace)] == ["f_hook_current", "f_news_boundary"]


def test_why_now_drops_stale_triggers_instead_of_ranking_them_last():
    rows = [
        {"trigger": "ai_investment", "claim": "UOB announced a generative AI investment programme.",
         "url": "https://www.uob.com.sg/ai", "event_date": "2026-11-18"},
        {"trigger": "leadership_change", "claim": "UOB appointed a new Chief Technology Officer.",
         "url": "https://www.uob.com.sg/cto", "event_date": "2024-03-01"},
    ]
    selected = _select_why_now_rows(rows, date(2026, 11, 30), company_name="UOB", domain="uob.com.sg")
    assert [row["trigger"] for row in selected] == ["ai_investment"]
    assert selected[0]["recency"] == "current"


def test_news_skips_old_launches_and_competitor_results():
    hits = [
        {"url": "https://example.com/uob-tmrw", "title": "UOB digital bank",
         "publishedDate": "2026-11-12T00:00:00.000Z",
         "text": "UOB first launched its TMRW digital bank app in 2019 across ASEAN markets."},
        {"url": "https://example.com/sg-banks", "title": "Singapore banks",
         "publishedDate": "2026-11-06T00:00:00.000Z",
         "text": "DBS reported Q3 net profit of S$3.0 billion, ahead of rivals OCBC and UOB."},
    ]
    assert collect_recent_news(trace(), "uob.com.sg", news_exa(hits))[1] == []


def test_news_article_text_stays_readable_by_later_stages():
    from agent.contact_research import digest_pages

    exa = news_exa(UOB_HITS)
    sources, _ = collect_recent_news(trace(), "uob.com.sg", exa)
    exa.snapshots.read_source = lambda relative: exa.snapshots.reply
    pages = digest_pages(sources, exa.snapshots)
    assert "https://www.businesstimes.com.sg/companies-markets/uob-q3-2026-results" in pages


def test_news_keeps_period_first_results_and_large_figures():
    hits = [
        {"url": "https://example.com/uob-q3", "title": "UOB results",
         "publishedDate": "2026-11-04T00:00:00.000Z",
         "text": "For the third quarter, UOB reported net profit of S$1.25 billion on record fee income."},
        {"url": "https://example.com/uob-ai", "title": "UOB AI",
         "publishedDate": "2026-11-18T00:00:00.000Z",
         "text": "UOB will deploy generative AI tools to 2000 relationship managers across ASEAN."},
    ]
    facts = collect_recent_news(trace(), "uob.com.sg", news_exa(hits))[1]
    assert {fact["topic"] for fact in facts} == {"quarterly_results", "ai_rollout"}
