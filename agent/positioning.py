"""Propose versioned positioning changes without activating them."""
import difflib
import re
from urllib.parse import urlsplit

import yaml

from .company import evidence_date
from .config import ROOT, VERSION, document_version
from .contact_research import event_date
from .sources import CompanySite, MissingSnapshot, Snapshots, public_url, scope, stable_key

RELEASE_NOTES = ("https://docs.devin.ai/release-notes", "docs.devin.ai")
PUBLIC_PAGES = (
    ("https://cognition.ai/blog", "cognition.ai"),
    ("https://devin.ai/customers", "devin.ai"),
    RELEASE_NOTES,
)


def diff(old, new):
    return "".join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                                         fromfile="before", tofile="after"))


def propose_positioning(offline=False, *, root=ROOT):
    path = root / "knowledge" / "positioning.md"
    active = path.read_text(encoding="utf-8")
    site = CompanySite(Snapshots(offline, root=root))
    entries = []
    for url, domain in PUBLIC_PAGES:
        try:
            source = site.fetch(url, domain)
        except MissingSnapshot:
            if offline and (url, domain) == RELEASE_NOTES:
                continue
            raise
        path_prefix = urlsplit(url).path.rstrip("/") + "/"
        links = sorted({link for value in source.get("links", []) if (link := public_url(value))
                        and scope(link, domain) and urlsplit(link).path.startswith(path_prefix) and link != url})[:3]
        pages = [(url, source), *((link, site.fetch(link, domain)) for link in links)]
        for requested, page in pages:
            if page["status"] != "ok":
                continue
            final = public_url(page.get("url", requested))
            for segment in re.split(r"(?<=[.!?])\s+|\n+", page.get("text", "")):
                line = " ".join(segment.split())
                day = event_date(line)
                if day and evidence_date(day, line) and final and 25 <= len(line) <= 300 and line not in active:
                    entries.append(f"- {day} — {line} ({final})")
                    break
    if not entries:
        return {"id": None, "diff": "", "status": "no_changes"}
    version = document_version(active) + 1
    candidate = VERSION.sub(lambda match: match[0][:match.start(1) - match.start()] + str(version), active, count=1)
    if candidate == active:
        candidate = f"Version: {version}\n\n" + active
    candidate = candidate.rstrip() + "\n\n## Public source updates for review\n\n" + "\n".join(entries) + "\n"
    key = stable_key(active, candidate)[:20]
    proposals = root / "runs" / "positioning-proposals"
    proposals.mkdir(parents=True, exist_ok=True)
    proposal = proposals / f"{key}.yml"
    proposal.write_text(yaml.safe_dump({"base": stable_key(active), "text": candidate, "status": "pending"},
                                      allow_unicode=True), encoding="utf-8")
    return {"id": key, "diff": diff(active, candidate), "status": "pending"}


def apply_positioning(proposal_id, *, root=ROOT):
    if not isinstance(proposal_id, str) or not re.fullmatch(r"[a-f0-9]{20}", proposal_id):
        raise ValueError("Invalid positioning proposal ID")
    proposal = root / "runs" / "positioning-proposals" / f"{proposal_id}.yml"
    data = yaml.safe_load(proposal.read_text(encoding="utf-8"))
    path = root / "knowledge" / "positioning.md"
    active = path.read_text(encoding="utf-8")
    if data["status"] != "pending" or stable_key(active) != data["base"]:
        raise ValueError("Positioning has changed or this proposal is no longer pending")
    path.write_text(data["text"], encoding="utf-8")
    data["status"] = "approved"
    proposal.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return {"version": document_version(data["text"]), "status": "approved"}
