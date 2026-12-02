"""Match Forbes company profiles by the organization website and read labeled stats."""
import json
import re
from urllib.parse import urlsplit

from .sources import CompanySite, PageParser, host, public_url


FIELDS = {
    "Industry": "industry",
    "Founded": "founded",
    "Headquarters": "hq_location",
    "Country/Territory": "country_territory",
    "Chief Executive Officer": "ceo",
    "Employees": "employee_count",
}
PROFILE_PATH = re.compile(r"/companies/[a-z0-9-]+/?\Z")


class ForbesParser(PageParser):
    def __init__(self, url):
        super().__init__(url)
        self.stats = {}
        self.domains = set()
        self.capture = None
        self.parts = []
        self.label = None

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        attrs = dict(attrs)
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self.capture = "script"
        elif not self.hidden and tag in {"dt", "dd"} and any(
            name.startswith("profile-stats__") for name in attrs.get("class", "").split()
        ):
            self.capture = tag
        else:
            return
        self.parts = []

    def handle_data(self, data):
        super().handle_data(data)
        if self.capture:
            self.parts.append(data)

    def handle_endtag(self, tag):
        super().handle_endtag(tag)
        if tag != self.capture:
            return
        self.capture = None
        if tag == "script":
            self._organization_website("".join(self.parts))
        else:
            value = " ".join("".join(self.parts).split())
            if tag == "dt":
                self.label = value
            elif self.label in FIELDS and value:
                self.stats[self.label] = value
                self.label = None
        self.parts = []

    def _organization_website(self, raw):
        try:
            data = json.loads(raw)
        except ValueError:
            return
        for item in data if isinstance(data, list) else [data]:
            if not isinstance(item, dict) or item.get("@type") not in ("Organization", "Corporation"):
                continue
            url = item.get("url")
            if isinstance(url, dict):
                url = url.get("link")
            if url := public_url(url):
                self.domains.add(host(url).removeprefix("www."))

    def metadata(self):
        return {"stats": self.stats, "organization_domains": sorted(self.domains)}


def collect_profile(account_name, domain, snapshots):
    rows = {}
    if snapshots.offline:
        return [], {}
    site = CompanySite(snapshots)
    name_slug = re.sub(r"[^a-z0-9]+", "-", account_name.casefold()).strip("-")
    domain_slug = domain.split(".")[0]
    for slug in dict.fromkeys((domain_slug, name_slug)):
        path = f"/companies/{slug}/"
        if not PROFILE_PATH.fullmatch(path):
            continue
        requested = f"https://www.forbes.com{path}"
        result = site.fetch(requested, "forbes.com", operation="forbes-profile", parser_class=ForbesParser)
        url = result.get("url", requested)
        if not public_url(url) or host(url) not in {"forbes.com", "www.forbes.com"} or not PROFILE_PATH.fullmatch(urlsplit(url).path):
            url = requested
            result = {**result, "status": "skipped", "reason": "Redirected away from a Forbes company profile"}
        if result["status"] == "ok" and domain not in result.get("organization_domains", ()):
            result = {**result, "status": "skipped", "reason": "Forbes profile website did not match the account domain"}
        details = {}
        if result["status"] == "ok":
            for label, raw in result.get("stats", {}).items():
                if label not in FIELDS or not raw or len(raw) > 240 or raw.casefold() in {"n/a", "unknown", "-", "—"}:
                    continue
                value = raw
                if label == "Employees":
                    count = raw.replace(",", "")
                    if not re.fullmatch(r"[0-9]+", count):
                        continue
                    value = int(count)
                elif label == "Founded" and not re.fullmatch(r"[0-9]{4}", raw):
                    continue
                details[FIELDS[label]] = {"value": value, "claim": f"{label}: {raw}", "url": url, "event_date": None}
            if not details:
                result = {**result, "status": "empty", "reason": "No labeled company stats found"}
        rows[url] = result
        if details or result["status"] == "blocked":
            return list(rows.items()), details
    return list(rows.items()), {}
