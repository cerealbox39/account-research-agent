"""Per-run checkpoints, provider activity, and extracted-page reuse."""
from collections import Counter, defaultdict
from concurrent.futures import Future
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit, urlunsplit


EXECUTION = ContextVar("research_execution", default=None)
STAGE = ContextVar("research_stage", default=None)
CALL_PURPOSE = ContextVar("provider_call_purpose", default=None)


@contextmanager
def call_purpose(name):
    token = CALL_PURPOSE.set(name)
    try:
        yield
    finally:
        CALL_PURPOSE.reset(token)


REPORT_PARTS = ("company", "industry", "financial", "news", "ai_overview", "summary")
PROVIDERS = {
    "api.tavily.com": "Tavily", "api.exa.ai": "Exa", "api.openai.com": "OpenAI",
    "openrouter.ai": "OpenRouter", "generativelanguage.googleapis.com": "Gemini", "serpapi.com": "SerpApi",
}


def overview_findings(overview):
    return bool(overview.get("snapshot_metrics") or any(
        rows for section, rows in (overview.get("sections") or {}).items() if section != "questions"
    ))


def report_findings(trace):
    return bool(any(((trace.get("business_report") or {}).get("sections") or {}).values())
                or overview_findings(trace.get("ai_overview") or {}) or trace.get("report_jobs"))


def useful_research(trace):
    return bool(trace.get("facts") or trace.get("contacts") or trace.get("evidence") or report_findings(trace))


class ResearchExecution:
    def __init__(self, save, *, first_result=None, ready=None, prior_stages=None):
        self.started = monotonic()
        self.save = save
        self.ready = ready
        self.state = "running"
        self.phase = "identifying_account"
        self.revision = 0
        self.first_result = first_result
        self.parts = dict.fromkeys(REPORT_PARTS, "pending")
        self.stages = {}
        self.prior_stages = prior_stages or {}
        self.calls = defaultdict(Counter)
        self.domain_overview_search = False
        self.early_people = None
        self.early_people_spend = None
        self.early_ai = None
        self.early_ai_spend = None
        self.early_detailed = None
        self.early_detailed_spend = None
        self.prefetch_pool = None
        self.overview_discovery = None
        self.company_news = None
        self.evidence_search = None
        self.contact_sources = None
        self.call_timings = defaultdict(list)
        self.retries = defaultdict(Counter)
        self.cache_hits = Counter()
        self.pages = {}
        self.in_flight = {}
        self.lock = Lock()

    def elapsed(self, started=None):
        return round(1000 * (monotonic() - (self.started if started is None else started)))

    @contextmanager
    def stage(self, name):
        started = monotonic()
        token = STAGE.set(name)
        try:
            yield
        finally:
            STAGE.reset(token)
            with self.lock:
                self.stages[name] = {
                    "elapsed_ms": self.elapsed(started),
                    "start_ms": round((started - self.started) * 1000),
                }

    def activity(self, provider, *, calls=1, retries=0):
        stage = STAGE.get()
        if stage:
            with self.lock:
                self.calls[stage][provider] += calls
                if retries:
                    self.retries[stage][provider] += retries

    def measurements(self):
        with self.lock:
            return {name: {**timing, "calls": dict(self.calls[name]),
                           "call_timings": list(self.call_timings[name]),
                           "retries": dict(self.retries[name]), "reused_pages": self.cache_hits[name]}
                    for name, timing in self.stages.items()}

    def checkpoint(self, trace, phase=None, *, state=None):
        if phase:
            self.phase = phase
        if state:
            self.state = state
        if self.first_result is None and useful_research(trace):
            self.first_result = self.elapsed()
        self.revision += 1
        trace["research_execution"] = {
            "state": self.state, "phase": self.phase, "revision": self.revision, "sections": dict(self.parts),
            "first_result_ms": self.first_result, "stages": {**self.prior_stages, **self.measurements()},
        }
        if self.state in {"complete", "failed"}:
            trace["research_execution"]["settled_ms"] = self.elapsed()
            if (self.state == "complete" and all(value == "ready" for value in self.parts.values())
                    and not trace.get("research_model_unavailable")
                    and not any((trace.get(field) or {}).get("status") for field in ("business_report", "ai_overview"))):
                trace["research_execution"]["full_report_ms"] = trace["research_execution"]["settled_ms"]
        self.save(trace)
        if self.ready and self.revision == 1:
            self.ready(trace["run_id"])

    def page_batch(self, urls, load):
        """Share successful raw extracts, including overlapping concurrent batches."""
        mine, waiting = {}, {}
        with self.lock:
            for url in dict.fromkeys(urls):
                key = page_key(url)
                if key in self.pages or key in self.in_flight:
                    waiting[url] = self.in_flight.get(key)
                    if stage := STAGE.get():
                        self.cache_hits[stage] += 1
                else:
                    mine[url] = self.in_flight[key] = Future()
        if mine:
            try:
                result = load(list(mine))
                found = {page_key(row["url"]): row for row in result.get("results", [])}
                with self.lock:
                    for url, task in mine.items():
                        key = page_key(url)
                        row = found.get(key)
                        if row and row.get("text"):
                            self.pages[key] = row
                        self.in_flight.pop(key)
                        task.set_result(row)
            except BaseException as exc:
                with self.lock:
                    for url, task in mine.items():
                        self.in_flight.pop(page_key(url))
                        task.set_exception(exc)
                raise
        else:
            result = {"status": "empty", "reason": "No extracted pages", "provider": "tavily"}
        for task in waiting.values():
            if task:
                task.result()
        with self.lock:
            keys = dict.fromkeys(map(page_key, urls))
            rows = {page_key(row["url"]): row for row in result.get("results", [])}
            rows.update({key: self.pages[key] for key in keys if key in self.pages})
            ordered = [deepcopy(rows[key]) for key in keys if key in rows]
            ordered.extend(deepcopy(row) for key, row in rows.items() if key not in keys)
        return {**result, **({"status": "ok", "reason": "Tavily results"} if ordered else {}), "results": ordered}

    def reused(self, count):
        if stage := STAGE.get():
            with self.lock:
                self.cache_hits[stage] += count

    def extracted_pages(self):
        with self.lock:
            return deepcopy(self.pages)

    def remember_pages(self, rows):
        with self.lock:
            for row in rows:
                if row.get("text") and row.get("url"):
                    self.pages.setdefault(page_key(row["url"]), row)


def page_key(url):
    parts = urlsplit(url)
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path or "/", parts.query, ""))


def provider_activity(url, *, retry=False):
    if (execution := EXECUTION.get()) and (provider := PROVIDERS.get(urlsplit(url).hostname)):
        execution.activity(provider, retries=int(retry))

@contextmanager
def time_overview_call(url, payload):
    execution, stage = EXECUTION.get(), STAGE.get()
    provider = PROVIDERS.get(urlsplit(url).hostname)
    if not execution or stage not in {"ai_overview", "overview_discovery", "early_ai", "company", "company_news", "contacts", "people_and_job_search"} or not provider:
        yield
        return
    purpose = urlsplit(url).path.rstrip("/").split("/")[-1]
    if isinstance(payload, dict):
        schema = (payload.get("text") or {}).get("format") or {}
        purpose = {"company_ai_overview": "Company AI research",
                   "report_people_and_jobs": "Verify people and jobs"}.get(schema.get("name"), purpose)
    started = monotonic()
    try:
        yield
    finally:
        row = {"provider": provider, "purpose": CALL_PURPOSE.get() or purpose, "start_ms": round((started - execution.started) * 1000),
               "elapsed_ms": execution.elapsed(started)}
        with execution.lock:
            execution.call_timings[stage].append(row)
