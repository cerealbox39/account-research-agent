"""Known account aliases and locally learned, first-party company names."""
import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import json
import re
from hashlib import sha256

from .sources import public_url, scope
from .trace import atomic_text


def _key(value):
    return " ".join(re.findall(r"[^\W_]+", (value or "").casefold()))


# Brand searches put the parent first. Each subsidiary retains its own launch name.
@dataclass(frozen=True)
class Entity:
    name: str
    legal: str
    domain: str
    source: str
    aliases: tuple = ()
    abbreviation: str = ""
    parent: str = ""
    account_key: str = ""

    def candidate(self):
        display = f"{self.legal} ({self.abbreviation})" if self.abbreviation else self.legal
        row = {"name": self.name, "domain": self.domain, "url": f"https://{self.domain}/",
               "legal_name": self.legal, "display_name": display, "legal_name_url": self.source}
        if self.abbreviation:
            row["abbreviation"] = self.abbreviation
        if self.account_key:
            row["account_key"] = self.account_key
        return row


_DBS_REPORT = "https://www.dbs.com/annualreports/2025/index.html"
_ENTITIES = (
    Entity("DBS", "DBS Group Holdings Ltd", "dbs.com", _DBS_REPORT,
           ("DBS Group", "DBS Group Holdings Limited"), abbreviation="DBS"),
    Entity("DBS Bank Ltd", "DBS Bank Ltd", "dbs.com", _DBS_REPORT,
           ("DBS Bank", "DBS Bank Limited"), parent="DBS", account_key="dbs.com/dbs-bank"),
    Entity("UOB", "United Overseas Bank Limited", "uob.com.sg", "https://www.uob.com.sg/",
           ("United Overseas Bank", "UOB Group"), abbreviation="UOB"),
    Entity("UOB Asset Management Ltd", "UOB Asset Management Ltd", "uobam.com.sg",
           "https://www.uobam.com.sg/", ("UOB Asset Management",), parent="UOB"),
)


def known_candidates(query):
    key = _key(query)
    for entity in _ENTITIES:
        row = entity.candidate()
        aliases = (entity.name, entity.legal, row["display_name"], entity.domain, *entity.aliases)
        if key in {_key(alias) for alias in aliases}:
            rows = [row]
            if key == _key(entity.abbreviation):
                rows.extend(child.candidate() for child in _ENTITIES if child.parent == entity.name)
            return rows
    return []


# Common search names whose relationship to the listed entity is unambiguous.
_REGIONAL_ALIASES = {
    "anz.com": ("ANZ",),
    "commbank.com.au": ("Commonwealth Bank", "CommBank", "CBA"),
    "nab.com.au": ("NAB",),
    "westpac.com.au": ("Westpac",),
    "fphcare.com": ("Fisher & Paykel Healthcare",),
    "tsmc.com": ("TSMC",),
    "singtel.com": ("Singtel",),
    "global.toyota": ("Toyota",),
    "alibabagroup.com": ("Alibaba",),
    "tencent.com": ("Tencent",),
}


@lru_cache(maxsize=1)
def _regional_index():
    index = {}
    with Path(__file__).with_name("apac_companies.csv").open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            name, domain = row["name"], row["domain"]
            # Drop trailing legal suffixes for brand searches, keeping group and division names.
            short = re.sub(r"(?: (?:limited|ltd|inc|co|corp|company|corporation|berhad|tbk))+$", "", _key(name))
            for key in {_key(alias) for alias in (name, short, domain, *_REGIONAL_ALIASES.get(domain, ()))}:
                if key:
                    index.setdefault(key, []).append((name, domain))
    return index


def regional_candidates(query):
    return [{"name": name, "display_name": name, "domain": domain, "url": f"https://{domain}/"}
            for name, domain in _regional_index().get(_key(query), ())]


def dbs_demo_candidate(name, domain=None):
    rows = known_candidates(name)
    if rows and rows[0]["name"] == "DBS" and (not domain or _key(domain.removeprefix("www.")) == _key(rows[0]["domain"])):
        return rows[0]


def rerun_target(account):
    name, domain = account.get("name"), account.get("domain")
    # Resolve the selected name again against the directory. A saved brand run
    # can carry an affiliate domain from an older search ranking.
    rows = known_candidates(name)
    if rows:
        return {"name": rows[0]["name"], "domain": rows[0]["domain"]}
    return {"name": name, "domain": domain}


def selected_identity(name, domain):
    rows = known_candidates(name)
    if rows and rows[0]["domain"] == domain:
        return {k: v for k, v in rows[0].items() if k not in {"name", "domain", "url"}}
    return {}


def _directory(root, alias):
    return root / "runs" / ".company-names" / sha256(_key(alias).encode()).hexdigest()


def remember_identity(root, name, domain, identity):
    source = public_url(identity.get("legal_name_url"))
    if not domain or not identity.get("legal_name") or not source or not scope(source, domain):
        return
    row = {"name": name, "domain": domain, "url": f"https://{domain}/", **identity}
    for alias in {name, domain, identity.get("legal_name"), identity.get("display_name"), identity.get("abbreviation")} - {None, ""}:
        directory = _directory(root, alias)
        directory.mkdir(parents=True, exist_ok=True)
        filename = sha256((domain + "|" + identity["legal_name"]).encode()).hexdigest()
        atomic_text(directory / (filename + ".json"), json.dumps(row))


def learned_candidates(root, alias):
    rows = []
    for file in sorted(_directory(root, alias).glob("*.json")):
        try:
            row = json.loads(file.read_text(encoding="utf-8"))
            if isinstance(row, dict) and all(row.get(k) for k in ("name", "domain", "display_name", "legal_name_url")):
                rows.append(row)
        except (ValueError, OSError):
            continue
    return rows
