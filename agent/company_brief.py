"""Parser for historical Gemini-grounded company brief data."""
import re
from datetime import date

from .sources import public_url, redact

FIELDS = ("Founded", "Products", "Employees", "ARR")
PROFILE_FIELDS = {"Industry": "industry", "HQ": "hq_location", "Employees": "employee_count",
                  "Funding": "funding_stage"}
ARR = re.compile(r"\b(?:ARR|annual recurring revenue)\b", re.I)


def grounded_brief(data):
    candidates = data.get("candidates") or []
    if not candidates:
        return None
    candidate = candidates[0]
    prose = "\n".join(part.get("text", "") for part in candidate.get("content", {}).get("parts", [])
                       if not part.get("thought"))
    metadata = candidate.get("groundingMetadata", {})
    chunks = metadata.get("groundingChunks", [])
    supports = metadata.get("groundingSupports", [])
    claims, citations, details = {}, {}, {}
    for line in prose.splitlines():
        label, _, value = line.strip().partition(":")
        value = " ".join(value.split())
        if label not in (*FIELDS, *PROFILE_FIELDS) or label in claims or not 3 <= len(value) <= 280 or redact(value) != value:
            continue
        if label == "ARR" and (not ARR.search(value) or not re.search(r"\d", value)):
            continue
        urls = set()
        for support in supports:
            segment = " ".join(support.get("segment", {}).get("text", "").split())
            if value.rstrip(".") not in segment:
                continue
            for index in support.get("groundingChunkIndices", []):
                if isinstance(index, int) and 0 <= index < len(chunks):
                    if url := public_url(chunks[index].get("web", {}).get("uri")):
                        urls.add(url)
        if urls:
            claims[label] = value.rstrip(".") + "."
            if label in FIELDS:
                for url in sorted(urls):
                    citations.setdefault(url, []).append(label)
            if label in PROFILE_FIELDS:
                detail = value.rstrip(".")
                if label == "Employees":
                    count = re.search(r"(?<![\d.,])((?:(?:over|more than|about|approximately)\s+)?([1-9]\d*(?:,\d{3})*)\+?)\s+(?:employees|team members)\b", value, re.I)
                    detail = (int(count[2].replace(",", "")) if count[1] == count[2] else count[1]) if count else None
                if detail is not None:
                    dates = set(re.findall(r"\b20\d{2}-\d{2}-\d{2}\b", value))
                    event = None
                    if len(dates) == 1 and label in {"Funding", "Employees"}:
                        try:
                            event = date.fromisoformat(next(iter(dates))).isoformat()
                        except ValueError:
                            pass
                    details[PROFILE_FIELDS[label]] = {"value": detail, "claim": claims[label],
                                                       "url": min(urls), "event_date": event}
    if not claims:
        return None
    text = " ".join(claims[label] for label in FIELDS if label in claims)
    if text and "ARR" not in claims:
        text += " No sourced ARR figure was found."
    return {"text": text, "sources": [{"url": url, "label": " · ".join(labels)}
                                     for url, labels in citations.items()],
            **({"details": details} if details else {})}
