"""Read-only public sources for dated evidence."""
import base64
import json
import re
from calendar import monthrange
from datetime import date
from urllib.parse import parse_qs, quote, urlsplit
from xml.etree import ElementTree

from .contact_research import add_source
from .sources import MissingSnapshot, host, json_request, public_url, scope, source_result

ATS = {
    "boards.greenhouse.io": ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true"),
    "job-boards.greenhouse.io": ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true"),
    "jobs.lever.co": ("lever", "https://api.lever.co/v0/postings/{}?mode=json"),
    "jobs.eu.lever.co": ("lever", "https://api.eu.lever.co/v0/postings/{}?mode=json"),
    "jobs.ashbyhq.com": ("ashby", "https://api.ashbyhq.com/posting-api/job-board/{}"),
}
MANIFESTS = ("package.json", "requirements.txt", "pom.xml")
CAREERS_PATHS = {"careers", "jobs", "job", "vacancies", "job-details", "job-detail", "openings", "careers-list"}


def company_careers_url(value, domain):
    """Accept account careers pages and account-specific listings on known job boards."""
    url = public_url(value)
    if not url or not domain:
        return None
    parsed = urlsplit(url)
    hostname = host(url)
    labels = parsed.path.lower().strip("/").split("/")
    if scope(url, domain) and (hostname.startswith(("careers.", "jobs."))
                               or set(labels) & CAREERS_PATHS):
        return url
    stem = re.sub(r"[^a-z0-9]", "", domain.partition(".")[0].lower())
    first_path = re.sub(r"[^a-z0-9]", "", labels[0])
    if hostname in ATS and first_path == stem:
        return url
    if hostname.endswith(".myworkdayjobs.com") and hostname.split(".")[0] == stem:
        return url


def job_listing_url(value, domain):
    url = company_careers_url(value, domain)
    if not url:
        return None
    parsed = urlsplit(url)
    parts = parsed.path.lower().strip("/").split("/")
    if set(parse_qs(parsed.query)) & {"gh_jid", "jobid", "job_id", "jobId", "postingId"}:
        return url
    hostname = host(url)
    if hostname in ATS and len(parts) >= 2 and parts[-1] not in {"jobs", "apply", "embed"}:
        return url
    if set(parts[:-1]) & CAREERS_PATHS and parts[-1] not in CAREERS_PATHS | {"", "search", "apply", "all"}:
        return url


def report_job_links(rows, domain):
    jobs = {}
    for row in rows:
        url = job_listing_url(row.get("url"), domain)
        if not url or url in jobs:
            continue
        text = str(row.get("title") or row.get("claim") or "").split(" - Company:", 1)[0].strip().rstrip(".")
        role = (8 <= len(text) <= 110 and not re.search(r"https?://|[!\[\]<>]|\?\s|\.\s", text)
                and re.search(r"\b(?:engineer\w*|developer|architect|analyst|manager|lead|director|specialist)\b", text, re.I)
                and not re.search(r"\b(?:find out|verify|explore|applicants|recruiter|how to)\b", text, re.I))
        if role:
            jobs[url] = {"url": url, "event_date": row.get("event_date"), "title": text}
            if row.get("use_case"):
                jobs[url]["use_case"] = row["use_case"]
    return list(jobs.values())


def iso_day(value):
    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2})(?:T.*)?", str(value))
    if match:
        try:
            return date.fromisoformat(match[1])
        except ValueError:
            pass


def recorded_research_date(trace):
    return iso_day(trace.get("research_date")) or next(
        (day for row in trace["sources"] if row.get("type") == "evidence_clock"
         and (day := iso_day(row.get("fetched_at")))), None,
    )


def recency_cutoff(reference):
    year = reference.year - 1
    return date(year, reference.month, min(reference.day, monthrange(year, reference.month)[1]))


def signal_recency(day, reference):
    if day is None:
        return "undated"
    if reference is None:
        return "unknown"
    if day > reference:
        return "future"
    return "stale" if day < recency_cutoff(reference) else "current"


def read_api(trace, snapshots, kind, url):
    manifest = kind == "github" and "/contents/" in urlsplit(url).path

    def live():
        response = json_request(url, headers={"User-Agent": "account-research-agent"})
        if not manifest or response["status"] != "ok":
            return response
        data = response.get("data")
        try:
            if not isinstance(data, dict) or data.get("encoding") != "base64" or data.get("type", "file") != "file":
                raise ValueError
            decoded = base64.b64decode("".join(data["content"].split()), validate=True).decode("utf-8")
        except (KeyError, AttributeError, TypeError, ValueError):
            return source_result("empty", "No readable public manifest")
        return source_result("ok", "Decoded public manifest", data={"sha": data.get("sha"), "text": decoded})

    result = snapshots.call(kind, (url,), live)
    data = result.get("data")
    if manifest and isinstance(data, dict) and "content" in data:
        raise MissingSnapshot(f"Missing redacted manifest snapshot for GitHub: {result['snapshot']}")
    rows = data.get("jobs") if isinstance(data, dict) and "jobs" in data else data
    if result["status"] == "ok" and not rows:
        result.update(status="empty", reason="No public records returned")
    add_source(trace, kind, url, result)
    return data


def ats_jobs(trace, snapshots, links):
    boards = set()
    for url in links:
        segments = urlsplit(url).path.strip("/").split("/")
        if host(url) in ATS and re.fullmatch(r"[\w-]+", segments[0], re.ASCII):
            kind, endpoint = ATS[host(url)]
            boards.add((kind, endpoint.format(segments[0]), host(url)))
    seen = set()
    for kind, endpoint, board_host in sorted(boards):
        if endpoint in seen:
            continue
        seen.add(endpoint)
        data = read_api(trace, snapshots, kind, endpoint)
        rows = data.get("jobs") if isinstance(data, dict) else data
        for job in rows if isinstance(rows, list) else []:
            if not isinstance(job, dict):
                continue
            if kind == "greenhouse":
                url, day, content = job.get("absolute_url"), job.get("first_published") or job.get("updated_at"), job.get("content")
            elif kind == "lever":
                url, day, content = job.get("hostedUrl"), job.get("publishedAt") or job.get("createdAt"), job.get("descriptionPlain")
            else:
                url, day, content = job.get("jobUrl"), job.get("publishedAt"), job.get("descriptionPlain")
            url, day = public_url(url), iso_day(day)
            if url and day and (host(url) in ATS or host(url) == board_host) and isinstance(content, str):
                yield url, day, job.get("title") or job.get("text") or "", content


def pinned_versions(name, text):
    try:
        if name == "package.json":
            data = json.loads(text)
            for group in ("dependencies", "devDependencies"):
                for package, version in data.get(group, {}).items():
                    yield "npm", package, version
        elif name == "requirements.txt":
            for dep in text.splitlines():
                if match := re.fullmatch(r"([\w.-]+)\s*==\s*([\w.+-]+)", dep.strip()):
                    yield "pypi", *match.groups()
        else:
            root = ElementTree.fromstring(text)
            for dep in root.findall("./{*}dependencies/{*}dependency"):
                group, artifact, version = (dep.findtext("{*}" + key) for key in ("groupId", "artifactId", "version"))
                if group and artifact:
                    yield "maven", f"{group}:{artifact}", version
    except (ValueError, AttributeError, TypeError, ElementTree.ParseError):
        return


def github_versions(trace, snapshots, links):
    domain = trace["input"]["domain"]
    repos = set()
    for url in links:
        path = urlsplit(url).path.strip("/")
        if host(url) == "github.com" and re.fullmatch(r"[\w.-]+/[\w.-]+", path, re.ASCII):
            repos.add(path.casefold())
    organizations = {}
    for repo in sorted(repos)[:3]:
        organization = repo.split("/", 1)[0]
        if organization not in organizations:
            data = read_api(trace, snapshots, "github", f"https://api.github.com/orgs/{organization}")
            website = data.get("blog") if isinstance(data, dict) else None
            if isinstance(website, str) and "://" not in website:
                website = "https://" + website
            organizations[organization] = bool(public_url(website) and scope(website, domain) and
                                                str(data.get("login", "")).casefold() == organization)
        if not organizations[organization]:
            continue
        api = f"https://api.github.com/repos/{repo}"
        data = read_api(trace, snapshots, "github", api)
        owner = data.get("owner", {}) if isinstance(data, dict) else {}
        branch = data.get("default_branch") if (isinstance(data, dict) and data.get("private") is False
                                                and isinstance(owner, dict) and owner.get("type") == "Organization"
                                                and str(owner.get("login", "")).casefold() == organization) else None
        if not isinstance(branch, str) or not branch:
            continue
        for filename in MANIFESTS:
            manifest = read_api(trace, snapshots, "github", f"{api}/contents/{filename}?ref={quote(branch, safe='')}")
            if not isinstance(manifest, dict) or not isinstance(manifest.get("text"), str):
                continue
            text = manifest["text"]
            versions = sorted({(system, package, version) for system, package, version in pinned_versions(filename, text)
                               if isinstance(version, str) and re.fullmatch(r"v?\d[\w.+-]*", version)})[:10]
            if not versions:
                continue
            commits = read_api(trace, snapshots, "github", f"{api}/commits?path={filename}&sha={quote(branch, safe='')}&per_page=1")
            if not commits or not isinstance(commits, list):
                continue
            commit = commits[0]
            day = iso_day(commit.get("commit", {}).get("committer", {}).get("date"))
            sha = commit.get("sha", "")
            if not day or not re.fullmatch(r"[a-f0-9]{40}", sha):
                continue
            link = f"https://github.com/{repo}/blob/{sha}/{filename}"
            # Use the immutable manifest actually cited, not the moving branch version.
            pinned = read_api(trace, snapshots, "github", f"{api}/contents/{filename}?ref={sha}")
            if not isinstance(pinned, dict) or pinned.get("sha") != manifest.get("sha"):
                continue
            for system, package, version in versions:
                endpoint = f"https://api.deps.dev/v3/systems/{system}/packages/{quote(package, safe='')}/versions/{quote(version, safe='')}"
                dependency = read_api(trace, snapshots, "deps_dev", endpoint)
                yield link, day, system, package, version, dependency


def lifecycle(trace, snapshots, product, version):
    url = f"https://endoflife.date/{product}"
    data = read_api(trace, snapshots, "endoflife", f"https://endoflife.date/api/v1/products/{product}/releases/{version}")
    cycle = data.get("result") if isinstance(data, dict) else None
    return url, cycle if isinstance(cycle, dict) else {}


def linked_boards_and_repos(trace, snapshots):
    domain = trace["input"]["domain"]
    for record in trace["sources"]:
        url = record.get("url")
        if record["status"] == "ok" and record.get("snapshot") and url and scope(url, domain):
            for link in snapshots.read_source(record["snapshot"]).get("links", []):
                if public_url(link):
                    yield link
