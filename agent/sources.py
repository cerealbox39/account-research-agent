"""Replayable public-source clients."""
import gzip
import hashlib
import http.client
import io
import ipaddress
import json
import math
import os
import re
import socket
import subprocess
import time
import zlib
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlencode, urljoin, urlsplit, urlunsplit
import ssl
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree

from ._keys import _KeyStoreError, _resolve_keys
from .config import ROOT, load_run_config
from .research_execution import EXECUTION, provider_activity, time_overview_call
from .trace import atomic_text

USER_AGENT = "AccountResearchAgent/0.1"
MAX_BYTES = 25_000_000
MAX_SOURCE_PDF_BYTES = 20_000_000
DOMAIN = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]{2,59})", re.I)
EMAIL = re.compile(r"[\w.+%'-]+@[\w.-]+\.[a-z]{2,}", re.I)
PHONE = re.compile(
    r"(?<![\w./-])(?:\+\d{1,3}[ .-]?)?"
    r"(?:\(\d{2,4}\)[ .-]?|\d{2,4}[ .-])\d{3,4}[ .-]\d{3,4}(?![\w./-])"
    r"|(?<![\w./-])\+\d(?:[ .()\d-]*\d){6,14}(?![\w./-])"
    r"|(?<![\w./-])\d{3,4}[ .-]\d{4}(?![\w./-])"
    r"|(?<![\w./-])\d{7,15}(?![\w./-])"
)
DATE_OR_YEARS = re.compile(r"\d{4}-\d{2}-\d{2}|[12]\d{3}[ .-][12]\d{3}")


class ResearchError(RuntimeError):
    pass


class MissingSnapshot(ResearchError):
    pass


class UnsafeDestination(ResearchError):
    pass


def _live_keys(*names):
    try:
        return {name: value for name, (value, _) in _resolve_keys(*names).items()}
    except _KeyStoreError as exc:
        raise ResearchError(str(exc)) from None


def _required_live_keys(*names):
    keys = _live_keys(*names)
    _check_required_live_keys(keys, *names)
    return keys


def _check_required_live_keys(keys, *names):
    missing = [name for name in names if not keys[name]]
    if missing:
        raise ResearchError(
            f"Missing keys for live mode: {', '.join(missing)}. "
            "Set them in config/local-keys.yml or as environment variables."
        )


def redact(value):
    if isinstance(value, str):
        text = unquote(value) if re.search(r"%(?:40|2b|20|28|29)", value, re.I) else value
        clean = EMAIL.sub("[redacted]", text) if "@" in text else text
        clean = re.sub(r"\btel:\+?[\d ().-]+", "[redacted]", clean, flags=re.I)
        clean = PHONE.sub(
            lambda m: m[0] if DATE_OR_YEARS.fullmatch(m[0]) else "[redacted]",
            clean,
        )
        return clean if clean != text else value
    if isinstance(value, dict):
        return {redact(key): redact(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


def stable_key(*parts):
    blob = json.dumps(parts, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


def snapshot_read_path(root, relative):
    """Resolve a saved snapshot reference, preferring the local run's own recording."""
    directory = root / "snapshots"
    path = root / relative
    if not path.resolve().is_relative_to(directory.resolve()):
        raise ResearchError("Source snapshot is outside snapshots/")
    if path.is_file():
        return path
    fixture_dir = root / "tests" / "fixtures" / "offline-replay"
    fixture = fixture_dir / path.resolve().relative_to(directory.resolve())
    if fixture.resolve().is_relative_to(fixture_dir.resolve()) and fixture.is_file():
        return fixture
    return path


class Snapshots:
    def __init__(self, offline, root=ROOT):
        self.offline = offline
        self.root = root

    def call(self, operation, inputs, live, *, reuse=False):
        path = self.root / "snapshots" / operation / f"{stable_key(*inputs)}.json"
        relative = path.relative_to(self.root).as_posix()
        cached = not self.offline and reuse and path.is_file()
        if self.offline:
            path = snapshot_read_path(self.root, relative)
        if self.offline or cached:
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except FileNotFoundError:
                raise MissingSnapshot(f"Missing offline snapshot for {operation}: {relative}") from None
            except ValueError:
                raise ResearchError(f"Invalid offline snapshot: {relative}") from None
        else:
            record = redact(live())
            record["fetched_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            path.parent.mkdir(parents=True, exist_ok=True)
            atomic_text(path, json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        return {**record, "snapshot": relative, "cached": cached}

    def read_source(self, relative):
        path = snapshot_read_path(self.root, relative)
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise MissingSnapshot(f"Missing source snapshot: {relative}") from None
        except ValueError:
            raise ResearchError(f"Invalid source snapshot: {relative}") from None


def ascii_hostname(value):
    try:
        return value.lower().rstrip(".").encode("idna").decode("ascii")
    except UnicodeError:
        return ""


def host(url):
    return ascii_hostname(urlsplit(url).hostname or "")


def linkedin(url):
    name = host(url)
    return name == "linkedin.com" or name.endswith(".linkedin.com") or name == "lnkd.in" or name.endswith(".lnkd.in")


def profile_url(url):
    if not isinstance(url, str) or re.search(r"\s|[\\\[\]]", url):
        return None
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not host(url) or parsed.username or parsed.password:
            return None
        if parsed.port == 0 or redact(url) != url:
            return None
        return urlunsplit(parsed._replace(fragment=""))
    except ValueError:
        return None


def public_url(url):
    url = profile_url(url)
    return url if url and not linkedin(url) else None


def join_public_url(base, href):
    try:
        parts = urlsplit(href)
        if parts.scheme and not parts.netloc:
            return None
        return public_url(urljoin(base, href))
    except ValueError:
        return None


def scope(url, domain):
    name = host(url)
    return name == domain or name.endswith("." + domain)


def source_result(status, reason, **fields):
    return {"status": status, "reason": reason, **fields}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def public_addresses(hostname, port):
    addresses = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    for _, _, _, _, address in addresses:
        ip = ipaddress.ip_address(address[0].split("%", 1)[0])
        if isinstance(ip, ipaddress.IPv6Address):
            ip = ip.ipv4_mapped or ip
        if not ip.is_global or ip.is_multicast or ip.is_reserved or getattr(ip, "is_site_local", False):
            raise UnsafeDestination("Source hostname resolves to a non-public network address")
    if not addresses:
        raise UnsafeDestination("Source hostname has no public network address")
    return addresses


def request_public_page(url, headers):
    parsed = urlsplit(url)
    secure = parsed.scheme == "https"
    port = parsed.port or (443 if secure else 80)
    try:
        addresses = public_addresses(parsed.hostname, port)

        def connect_pinned(_destination, timeout, _source_address):
            for family, kind, protocol, _, address in addresses:
                try:
                    sock = socket.socket(family, kind, protocol)
                    try:
                        sock.settimeout(timeout)
                        sock.connect(address)
                    except BaseException:
                        sock.close()
                        raise
                    return sock
                except OSError:
                    continue
            raise OSError("Could not connect to a validated source address")

        client = http.client.HTTPSConnection if secure else http.client.HTTPConnection
        connection = client(parsed.hostname, port, timeout=15)
        # Use the original hostname for Host/TLS, but never resolve it again at connect time.
        connection._create_connection = connect_pinned
        path = urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
        try:
            connection.request("GET", path, headers=headers)
            response = connection.getresponse()
            return response.status, response.headers, response.read(MAX_BYTES + 1)
        finally:
            connection.close()
    except (http.client.HTTPException, OSError):
        return 0, {}, b""


def request(url, *, headers=None, payload=None, public_only=False):
    if public_only:
        return request_public_page(url, headers or {})
    body = json.dumps(payload).encode() if payload is not None else None
    req = Request(url, data=body, headers=headers or {})
    try:
        context = ssl.create_default_context()
        try:
            import certifi
            context.load_verify_locations(cafile=certifi.where())
        except ImportError:
            pass
        timeout = 60 if payload is not None else 15
        if url == "https://api.openai.com/v1/responses" and (payload or {}).get("text", {}).get("format", {}).get("name") == "company_ai_overview":
            timeout = 30  # Leave time for cited first-party retrieval if the model stalls.
        with build_opener(NoRedirect(), HTTPSHandler(context=context)).open(req, timeout=timeout) as reply:
            return reply.status, reply.headers, reply.read(MAX_BYTES + 1)
    except HTTPError as exc:
        return exc.code, exc.headers, b""
    except (URLError, TimeoutError, OSError):
        return 0, {}, b""


def json_request(url, *, headers=None, payload=None):
    provider_activity(url)
    with time_overview_call(url, payload):
        code, _, body = request(url, headers=headers, payload=payload)
    if not 200 <= code < 300:
        return source_result("blocked", f"HTTP {code}" if code else "Request failed or timed out")
    try:
        data = json.loads(body)
    except (ValueError, UnicodeError):
        return source_result("blocked", "Invalid JSON response")
    return source_result("ok", "JSON response", data=data)


class PageParser(HTMLParser):
    def __init__(self, url):
        super().__init__()
        self.url = url
        self.text = []
        self.links = set()
        self.site_names = set()
        self.hidden = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("script", "style", "noscript") and self.hidden is None:
            self.hidden = tag
        if self.hidden:
            return
        if tag == "p":
            self.text.append("\n\n")
        link = attrs.get("href")
        if tag in ("a", "link") and link:
            url = join_public_url(self.url, link)
            if url:
                self.links.add(url)
        if tag == "time" and attrs.get("datetime"):
            self.text.append(attrs["datetime"])
        if tag == "meta" and attrs.get("property") == "article:published_time" and attrs.get("content"):
            self.text.append(attrs["content"])
        if tag == "meta" and attrs.get("property") == "og:site_name" and attrs.get("content"):
            self.site_names.add(" ".join(attrs["content"].split()))

    def handle_endtag(self, tag):
        if tag == self.hidden:
            self.hidden = None
        elif not self.hidden and tag == "p":
            self.text.append("\n\n")

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.text.append(data.strip())


def robots_path_matches(parts, anchored, target):
    prefix, *rest = parts
    if not target.startswith(prefix):
        return False
    start, end = len(prefix), len(target)
    if not rest:
        return not anchored or start == end
    if anchored:
        suffix = rest.pop()
        end -= len(suffix)
        if end < start or not target.endswith(suffix):
            return False
    for part in rest:
        if part:
            position = target.find(part, start, end)
            if position == -1:
                return False
            start = position + len(part)
    return True


class Robots(RobotFileParser):
    def __init__(self, url=""):
        super().__init__(url)
        self.patterns = {}

    def parse(self, lines):
        normalized = []
        for line in lines:
            directive, _, value = line.partition("#")[0].partition(":")
            value = value.strip()
            if value and directive.strip().lower() in {"allow", "disallow"}:
                key = f"/{len(self.patterns)}"
                parts = [quote(unquote(part)) for part in value.removesuffix("$").split("*")]
                self.patterns[key] = (parts, value.endswith("$"), len(unquote(value)))
                line = f"{directive}:{key}"
            normalized.append(line)
        super().parse(normalized)

    def can_fetch(self, useragent, url):
        if self.allow_all or self.disallow_all:
            return self.allow_all
        entries = [entry for entry in self.entries if entry.applies_to(useragent)]
        if not entries:
            entries = [entry for entry in self.entries if "*" in entry.useragents]
        if not entries and self.default_entry:
            entries = [self.default_entry]
        _, _, path, query, _ = urlsplit(url)
        target = quote(unquote((path or "/") + ("?" + query if query else "")))
        matches = []
        for entry in entries:
            for rule in entry.rulelines:
                if (pattern := self.patterns.get(rule.path)) is not None:
                    parts, anchored, length = pattern
                    if robots_path_matches(parts, anchored, target):
                        matches.append((length, rule.allowance))
        return max(matches, default=(0, True))[1]


def feed_links(body, url):
    try:
        root = ElementTree.fromstring(body)
    except ElementTree.ParseError:
        return []
    links = set()
    for item in root.iter():
        tag = item.tag.rsplit("}", 1)[-1]
        if tag in ("loc", "link"):
            href = (item.get("href") or item.text or "").strip()
            if href and (link := join_public_url(url, href)):
                links.add(link)
    return sorted(links)


def pdf_text(body):
    try:
        proc = subprocess.run(
            ["pdftotext", "-layout", "-", "-"], input=body, capture_output=True, timeout=20, check=True,
        )
    except FileNotFoundError:
        try:
            from pypdf import PdfReader
        except ImportError:
            raise ResearchError("PDF text extraction requires pdftotext (Poppler) or pypdf") from None
        try:
            text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(body)).pages).strip()
        except Exception as exc:
            raise ResearchError("PDF text extraction failed") from exc
        if text:
            return text
        raise ResearchError("PDF text extraction failed")
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise ResearchError("PDF text extraction failed") from None
    return proc.stdout.decode("utf-8", errors="replace").strip()


class CompanySite:
    def __init__(self, snapshots, user_agent=USER_AGENT):
        self.snapshots = snapshots
        self.user_agent = user_agent
        self.robots = {}
        self.next_request = {}

    def _request(self, url, headers):
        return request(url, headers=headers, public_only=True)

    def _get(self, url):
        origin = urlsplit(url).netloc
        time.sleep(max(0, self.next_request.get(origin, 0) - time.monotonic()))
        try:
            code, headers, body = self._request(url, {"User-Agent": self.user_agent, "Accept-Encoding": "identity"})
            if code == 200 and headers.get("Content-Encoding", "").lower() == "gzip" and len(body) <= MAX_BYTES:
                try:
                    with gzip.GzipFile(fileobj=io.BytesIO(body)) as stream:
                        body = stream.read(MAX_BYTES + 1)
                except (OSError, EOFError, zlib.error):
                    return 0, {}, b""
            return code, headers, body
        finally:
            self.next_request[origin] = time.monotonic() + 1

    def _robots(self, url):
        scheme, netloc, *_ = urlsplit(url)
        robots_url = f"{scheme}://{netloc}/robots.txt"
        if robots_url not in self.robots:
            target = robots_url
            for _ in range(6):
                code, headers, body = self._get(target)
                if code not in (301, 302, 303, 307, 308) or not headers.get("Location"):
                    break
                redirect = join_public_url(target, headers["Location"])
                if not redirect or host(redirect).removeprefix("www.") != host(robots_url).removeprefix("www."):
                    break
                target = redirect
            parser = Robots(robots_url)
            if code == 200 and len(body) <= MAX_BYTES:
                parser.parse(body.decode("utf-8", errors="replace").splitlines())
            elif code in (404, 410):
                parser.allow_all = True
            else:
                parser.disallow_all = True
            self.robots[robots_url] = parser
        return self.robots[robots_url]

    def _fetch(self, url, domain, parser_class=PageParser):
        homepage = bool(public_url(url) and host(url).removeprefix("www.") == domain and urlsplit(url).path in {"", "/"})
        for _ in range(6):
            if not public_url(url) or not scope(url, domain):
                return source_result("skipped", "URL or redirect outside the permitted domain")
            try:
                robots = self._robots(url)
                if not robots.can_fetch(self.user_agent, url):
                    return source_result("blocked", "robots.txt disallows this URL or could not be checked", url=url)
                code, headers, body = self._get(url)
            except UnsafeDestination as exc:
                return source_result("blocked", str(exc), url=url)
            if code in (301, 302, 303, 307, 308) and headers.get("Location"):
                url = join_public_url(url, headers["Location"])
                continue
            if code in (404, 410):
                return source_result("empty", f"HTTP {code}", url=url)
            if not 200 <= code < 300:
                return source_result("blocked", f"HTTP {code}" if code else "Request failed or timed out", url=url)
            if len(body) > MAX_BYTES:
                return source_result("skipped", "Response exceeds the source size limit", url=url)
            content_type = headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            links = []
            metadata = {}
            if body.startswith(b"%PDF") or "application/pdf" in content_type:
                try:
                    text = pdf_text(body)
                except ResearchError as exc:
                    return source_result("skipped", str(exc), url=url)
            elif content_type != "application/xhtml+xml" and ("xml" in content_type or urlsplit(url).path.endswith(".xml")):
                links = feed_links(body, url)
                text = ""
            elif "json" in content_type or content_type.startswith("text/plain"):
                text = body.decode("utf-8", errors="replace").strip()
            else:
                parser = parser_class(url)
                parser.feed(body.decode("utf-8", errors="replace"))
                parser.close()
                if parser_class is not PageParser:
                    metadata.update(parser.metadata())
                text = re.sub(r"[ \t]*(?:\n\n[ \t]*)+", "\n\n", " ".join(parser.text)).strip()
                links = sorted(parser.links | {u for u in robots.site_maps() or [] if public_url(u)})
                if homepage and host(url).removeprefix("www.") == domain and len(parser.site_names) == 1:
                    metadata["homepage_site_name"] = next(iter(parser.site_names))
            status, reason = ("ok", "Fetched directly") if text or links else ("empty", "No readable content")
            return source_result(status, reason, url=url, text=text, links=links, **metadata)
        return source_result("blocked", "Redirect limit reached")

    def fetch(self, url, domain, operation="company-http", *, parser_class=PageParser):
        return self.snapshots.call(operation, (url, domain), lambda: self._fetch(url, domain, parser_class))


class Spend:
    def __init__(self, maximum):
        if not math.isfinite(maximum) or maximum < 0:
            raise ResearchError("Provide a finite, non-negative research spend cap")
        self.maximum = maximum
        self.cost = 0.0
        self.tokens_in = self.tokens_out = 0

    def check(self, estimated):
        if self.cost + estimated > self.maximum:
            raise ResearchError("Research spend cap reached; increase --max-spend to continue")

    def add(self, record):
        self.cost += record.get("cost_usd", 0)
        self.tokens_in += record.get("tokens_in", 0)
        self.tokens_out += record.get("tokens_out", 0)


class Exa:
    def __init__(self, snapshots, spend, *, allow_serpapi=True):
        self.snapshots = snapshots
        self.spend = spend
        self.allow_serpapi = allow_serpapi

    def _run(self, endpoint, payload, estimate, *, people=False):
        def live():
            key = _required_live_keys("EXA_API_KEY")["EXA_API_KEY"]
            self.spend.check(estimate)
            try:
                reply = json_request(
                    f"https://api.exa.ai/{endpoint}",
                    headers={"x-api-key": key, "Content-Type": "application/json"}, payload=payload,
                )
            except ValueError:
                raise ResearchError("Unable to send the Exa request; check EXA_API_KEY.") from None
            if "data" not in reply:
                if reply["reason"] in ("HTTP 401", "HTTP 403"):
                    raise ResearchError("Exa rejected EXA_API_KEY")
                return reply
            data = reply["data"]
            if people:
                results = [
                    {"title": row["title"], "url": url} for row in data.get("results", [])
                    if isinstance(row.get("title"), str) and (url := profile_url(row.get("url")))
                ]
            else:
                results = [row for row in data.get("results", []) if public_url(row.get("url"))]
            cost = data.get("costDollars", {}).get("total")
            status, reason = ("ok", "Results returned") if results else ("empty", "No results returned")
            if not results and endpoint == "contents":
                upstream = next(iter(data.get("statuses", [])), {}).get("error") or {}
                code = upstream.get("httpStatusCode")
                if code in (401, 403, 429):
                    status, reason = "blocked", f"Indexed content unavailable (HTTP {code})"
            return source_result(
                status, reason, results=results, cost_usd=float(cost) if isinstance(cost, (int, float)) else estimate,
            )

        record = self.snapshots.call(f"exa-{endpoint}", (payload,), live)
        self.spend.add(record)
        return record

    def search(self, query, *, category=None, count=8, start_published_date=None, text_chars=None,
               include_domains=None, prefer_serpapi=False):
        if (self.allow_serpapi and not self.snapshots.offline and (prefer_serpapi or os.environ.get("ACCOUNT_SEARCH_PROVIDER") == "serpapi")
                and (key := _live_keys("SERPAPI_API_KEY")["SERPAPI_API_KEY"])):
            google = self._google_search(key, query, category, count, start_published_date, text_chars, include_domains)
            if google.get("results"):
                return google
        payload = {"query": query, "type": "auto", "numResults": count, "excludeDomains": ["linkedin.com", "lnkd.in"]}
        if include_domains:
            del payload["excludeDomains"]
            payload["includeDomains"] = list(include_domains)
        if category:
            payload["category"] = category
        if start_published_date:
            payload["startPublishedDate"] = f"{start_published_date}T00:00:00.000Z"
        estimate = 0.007
        if text_chars:
            payload["contents"] = {"text": {"maxCharacters": text_chars}}
            estimate += 0.001 * count
        return self._run("search", payload, estimate)

    def google_people(self, key, query, count=6):
        return self._google_search(key, query, None, count, None, None, ("linkedin.com",), snippets_only=True)

    def _google_search(self, key, query, category, count, start_date, text_chars, domains, *, snippets_only=False):
        if category == "company":
            query += " official company website"
        if domains:
            query += " (" + " OR ".join(f"site:{domain}" for domain in domains) + ")"
        else:
            query += " -site:linkedin.com -site:lnkd.in"
        if start_date:
            query += f" after:{start_date}"
        params = {"engine": "google", "q": query, "num": min(count, 10)}
        if category == "news":
            params["tbm"] = "nws"
        allowance = 0.02

        def live():
            self.spend.check(allowance)
            reply = json_request("https://serpapi.com/search.json?" + urlencode({**params, "api_key": key}))
            data = reply.get("data") or {}
            if not data or data.get("error"):
                return source_result("blocked", "SerpAPI search failed", results=[], provider="serpapi")
            results = []
            for hit in data.get("news_results" if category == "news" else "organic_results", []):
                url = (profile_url if snippets_only else public_url)(hit.get("link"))
                if not url or not isinstance(hit.get("title"), str):
                    continue
                if domains and not any(scope(url, domain) for domain in domains):
                    continue
                if snippets_only and not urlsplit(url).path.startswith("/in/"):
                    continue
                row = {"url": url, "title": hit["title"]}
                if snippets_only:
                    row["snippet"] = hit.get("snippet", "")
                elif text_chars:
                    page = CompanySite(self.snapshots).fetch(url, host(url), operation="serpapi-result-page")
                    if page.get("status") != "ok" or not page.get("text"):
                        continue
                    row["text"] = page["text"][:text_chars]
                if category == "news":
                    date_text = hit.get("date") or ""
                    for fmt in ("%Y-%m-%d", "%b %d, %Y", "%B %d, %Y"):
                        try:
                            row["publishedDate"] = datetime.strptime(date_text, fmt).date().isoformat()
                            break
                        except ValueError:
                            continue
                    if not row.get("publishedDate"):
                        timestamp = re.match(r"^(20\d{2}-\d{2}-\d{2})T\d{2}:\d{2}", row.get("text", ""))
                        if timestamp:
                            try:
                                row["publishedDate"] = datetime.strptime(timestamp[1], "%Y-%m-%d").date().isoformat()
                            except ValueError:
                                pass
                    if not row.get("publishedDate") or (start_date and row["publishedDate"] < start_date):
                        continue
                results.append(row)
                if len(results) == count:
                    break
            return source_result("ok" if results else "empty", "SerpAPI Google search", results=results,
                                 cost_usd=allowance, provider="serpapi")

        operation = "serpapi-people" if snippets_only else "serpapi-search"
        record = self.snapshots.call(operation, (params, text_chars), live)
        self.spend.add(record)
        return record

    def contents(self, url):
        if not public_url(url):
            return source_result("skipped", "URL excluded from automated fetching")
        payload = {"urls": [url], "text": {"maxCharacters": 12000}, "livecrawl": "never"}
        return self._run("contents", payload, 0.001)

    def people(self, query):
        payload = {"query": query, "type": "auto", "category": "people", "numResults": 6}
        return self._run("search", payload, 0.007, people=True)


def research_source(kind, url, result):
    provider = result.get("provider")
    if provider in ("tavily", "serpapi") and url == "https://api.exa.ai/search":
        endpoint = "https://api.tavily.com/search" if provider == "tavily" else "https://serpapi.com/search.json"
        return kind.replace("exa_", f"{provider}_", 1), endpoint
    if provider == "tavily" and kind == "exa_contents":
        return "tavily_contents", url
    return kind, url


class ResearchSearch(Exa):
    """Tavily for live acquisition, with indexed Exa backup and historical offline replay."""

    def __init__(self, snapshots, spend):
        super().__init__(snapshots, spend, allow_serpapi=False)

    def _tavily(self, endpoint, payload, *, people=False, text_chars=None, preserve_markdown=False):
        key = _live_keys("TAVILY_API_KEY")["TAVILY_API_KEY"]
        if not key:
            return source_result("skipped", "Tavily is not configured", results=[], provider="tavily")

        def live():
            reply = json_request(f"https://api.tavily.com/{endpoint}",
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                                 payload=payload)
            if "data" not in reply:
                return source_result("blocked", reply["reason"], results=[], provider="tavily")
            data = reply["data"]
            if not isinstance(data, dict) or not isinstance(data.get("results"), list):
                return source_result("blocked", "Tavily returned an invalid result", results=[], provider="tavily")
            results = []
            for hit in data["results"]:
                if not isinstance(hit, dict):
                    continue
                url = (profile_url if people else public_url)(hit.get("url"))
                if not url or (people and (not linkedin(url) or not re.match(r"^/(?:in|pub)/[^/]+", urlsplit(url).path))):
                    continue
                text = hit.get("raw_content") or (hit.get("content") if endpoint == "search" else None)
                row = {"url": url, "title": hit.get("title") or ""}
                if (not people or text_chars) and isinstance(text, str) and text.strip():
                    if endpoint == "extract" and not preserve_markdown:
                        # Keep the original links for discovery, with readable prose for quote validation.
                        row["links"] = list(dict.fromkeys(link for raw in re.findall(r"\]\(([^\s)]+)\)", text)
                                                         if (link := join_public_url(url, raw))))
                        text = re.sub(r"!?\[([^\]]+)\]\([^\s)]+\)", r"\1", text)
                        text = re.sub(r"^\s{0,3}#{1,6}\s+|\*\*|__", "", text, flags=re.M)
                    row["text"] = text[:text_chars or 12000]
                if (endpoint == "extract" or text_chars) and "text" not in row and not (people and row["title"]):
                    continue
                if isinstance(day := hit.get("published_date"), str):
                    if re.match(r"^\d{4}-\d{2}-\d{2}(?:\b|T)", day):
                        row["publishedDate"] = day
                    else:
                        try:
                            row["publishedDate"] = parsedate_to_datetime(day).date().isoformat()
                        except (ValueError, TypeError):
                            pass
                results.append(row)
            return source_result("ok" if results else "empty", "Tavily results" if results else "No Tavily results",
                                 results=results, provider="tavily")

        return self.snapshots.call(f"tavily-{endpoint}", (payload, text_chars, people, preserve_markdown), live)

    def _backup(self, primary, acquire):
        if primary.get("results") or not _live_keys("EXA_API_KEY")["EXA_API_KEY"]:
            return primary
        try:
            backup = acquire()
        except ResearchError:
            return primary
        return backup if backup.get("results") else primary

    def search(self, query, *, category=None, count=8, start_published_date=None, text_chars=None,
               include_domains=None, prefer_serpapi=False):
        kwargs = {"category": category, "count": count, "start_published_date": start_published_date,
                  "text_chars": text_chars, "include_domains": include_domains}
        if self.snapshots.offline:
            return super().search(query, **kwargs)
        terms = query + (" official company website" if category == "company" else "")
        payload = {"query": terms, "max_results": min(count, 20), "topic": "news" if category == "news" else "general",
                   "include_raw_content": "markdown" if text_chars else False}
        if include_domains:
            payload["include_domains"] = list(include_domains)
        else:
            payload["exclude_domains"] = ["linkedin.com", "lnkd.in"]
        if start_published_date:
            payload["start_date"] = start_published_date
        result = self._tavily("search", payload, text_chars=text_chars)
        if include_domains:
            result["results"] = [row for row in result["results"] if any(scope(row["url"], domain) for domain in include_domains)]
        return self._backup(result, lambda: super(ResearchSearch, self).search(query, **kwargs))

    def backup_company_search(self, query, *, count):
        return self._backup(source_result("empty", "No usable Tavily company matches", results=[]),
                            lambda: super(ResearchSearch, self).search(query, category="company", count=count))

    def indexed_people(self, query):
        return self._tavily("search", {"query": query, "max_results": 3, "include_domains": ["linkedin.com"],
                                       "include_raw_content": False}, people=True, text_chars=1800)

    def people(self, query):
        if self.snapshots.offline:
            return super().people(query)
        result = self._tavily("search", {"query": query, "max_results": 6, "include_domains": ["linkedin.com"]}, people=True)
        return self._backup(result, lambda: super(ResearchSearch, self).people(query))

    def contents(self, url, *, text_chars=24000, preserve_markdown=False):
        if self.snapshots.offline or not public_url(url):
            return super().contents(url)
        result = self.extract_pages([url], text_chars=text_chars, preserve_markdown=preserve_markdown)
        if len(result["results"]) == 1:
            page = result["results"][0]
            result.update({key: page[key] for key in ("snapshot", "fetched_at") if key in page})
        return self._backup(result, lambda: super(ResearchSearch, self).contents(url))

    def extract_pages(self, urls, *, text_chars=24000, preserve_markdown=False):
        def load(targets, limit, markdown):
            result = self._tavily("extract", {"urls": targets, "format": "markdown", "extract_depth": "advanced"},
                                  text_chars=limit, preserve_markdown=markdown)
            provenance = {key: result[key] for key in ("snapshot", "fetched_at") if key in result}
            return {**result, "results": [{**row, **provenance} for row in result.get("results", [])]}

        execution = EXECUTION.get()
        if not execution or self.snapshots.offline:
            return load(urls, text_chars, preserve_markdown)
        result = execution.page_batch(urls, lambda targets: load(targets, 100000, True))
        for row in result["results"]:
            text = row["text"]
            if not preserve_markdown:
                url = row["url"]
                row["links"] = list(dict.fromkeys(link for raw in re.findall(r"\]\(([^\s)]+)\)", text)
                                                 if (link := join_public_url(url, raw))))
                text = re.sub(r"!?\[([^\]]+)\]\([^\s)]+\)", r"\1", text)
                text = re.sub(r"^\s{0,3}#{1,6}\s+|\*\*|__", "", text, flags=re.M)
            row["text"] = text[:text_chars]
        return result


def prefetch_pages(search, urls):
    """Warm the current run's extract cache for a known group of source URLs."""
    if not EXECUTION.get() or not isinstance(search, ResearchSearch) or search.snapshots.offline:
        return
    targets = list(dict.fromkeys(urls))
    for start in range(0, len(targets), 20):
        try:
            search.extract_pages(targets[start:start + 20])
        except (ResearchError, OSError):
            # Individual reads still use the normal per-page backup and validation.
            continue


class ResearchSite(CompanySite):
    def __init__(self, snapshots, spend=None):
        super().__init__(snapshots)
        self.search = ResearchSearch(snapshots, spend if spend is not None else Spend(0))

    def fetch(self, url, domain, operation="company-http", *, parser_class=PageParser):
        if self.snapshots.offline:
            return super().fetch(url, domain, operation, parser_class=parser_class)
        if not public_url(url) or not scope(url, domain):
            return source_result("skipped", "URL outside the permitted domain", url=url)
        result = self.search.contents(url, text_chars=100000 if operation == "imagine-profile" else 24000)
        for row in result.get("results", []):
            target = row["url"]
            if not scope(target, domain) or not (text := row.get("text")):
                continue
            return {**result, **{key: row[key] for key in ("snapshot", "fetched_at") if key in row},
                    "url": target, "text": text, "links": row.get("links", [])}
        return {**result, "url": url, "status": result["status"] if result["status"] != "ok" else "empty"}
