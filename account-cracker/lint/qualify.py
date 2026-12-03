"""Detect and qualify signals. Writing is a separate step."""
import re
from datetime import date, timedelta
from urllib.parse import urlparse

# Windows copied from config/signals.yml. The 30-day hiring-clause blank is the
# Job Posting Language Signal pattern, cited in knowledge/design-references.md.
# It only blanks the copy line. Evidence expiry stays on the repo window.
NEW_LEADER_FULL_DAYS = 60
NEW_LEADER_ZERO_DAYS = 180
NEW_LEADER_HALF_EVERY_DAYS = 30
JOB_CLAUSE_FRESH_DAYS = 30
ENG_HIRING_DECAY_DAYS = 90
CURRENT_DAYS = 365
RECHECK_DAYS = 30

LEADER_TITLE = re.compile(
    r"\b(?:chief information security officer|chief information officer|chief technology officer|CISO|CIO|CTO)\b",
    re.I,
)
JOB_LANGUAGE = (
    (re.compile(r"\bcode migrations?\b", re.I), "code migration"),
    (re.compile(r"\bmigrat(?:e|ing|ion|ions)\b", re.I), "migration"),
    (re.compile(r"\b(?:technical|tech) debt\b", re.I), "technical debt"),
    (re.compile(r"\bregression tests?\b", re.I), "regression test"),
    (re.compile(r"\bregression testing\b", re.I), "regression testing"),
    (re.compile(r"\bpull requests?\b", re.I), "pull request"),
    (re.compile(r"\bcode reviews?\b", re.I), "code review"),
    (re.compile(r"\bmainframes?\b", re.I), "mainframe"),
    (re.compile(r"\blegacy (?:code|systems?|applications?|services?)\b", re.I), "legacy"),
    (re.compile(r"\bmoderni[sz](?:e|ing|ation)\b", re.I), "modernisation"),
    (re.compile(r"\bdeveloper (?:productivity|experience)\b", re.I), "developer productivity"),
    (re.compile(r"\b(?:unit tests?|test coverage)\b", re.I), "test coverage"),
)
INDEX_PATHS = {"", "/", "/newsroom", "/news", "/blog"}


def parse_day(value):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _names(account):
    domain = (account.get("domain") or "").split(".")[0]
    return [account.get("name") or "", account.get("legal_name") or "", domain]


def company_named(text, account):
    blob = text or ""
    for name in _names(account):
        if len(name) >= 2 and re.search(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])", blob, re.I):
            return True
    return False


def same_company(candidate, account):
    stated = (candidate.get("company_name") or "").strip()
    blob = " ".join(filter(None, (candidate.get("claim"), candidate.get("quote"), candidate.get("title"), candidate.get("role_title"))))
    if stated and not company_named(stated, account):
        return False
    return company_named(blob, account) or bool(stated and company_named(stated, account))


def public_https(url):
    if not isinstance(url, str) or not url.startswith("https://"):
        return False
    parsed = urlparse(url)
    return bool(parsed.netloc) and parsed.netloc.lower() not in {"localhost", "127.0.0.1"}


def section_index(url):
    path = urlparse(url).path.rstrip("/").lower()
    return path in {item.rstrip("/") for item in INDEX_PATHS}


def job_hits(text):
    return [label for pattern, label in JOB_LANGUAGE if pattern.search(text or "")]


def _reject(candidate, reason, **extra):
    return {
        **_base(candidate),
        "status": "rejected",
        "reject_reason": reason,
        "can_lead": False,
        "rank_boost": False,
        "copy_clause": None,
        "buying_intent": None,
        **extra,
    }


def _base(candidate):
    return {
        "id": candidate["id"],
        "claim": candidate.get("claim") or "",
        "quote": candidate.get("quote") or "",
        "url": candidate.get("url"),
        "event_date": candidate.get("event_date"),
        "effective_start": candidate.get("effective_start"),
        "date_checked": candidate.get("date_checked"),
        "kind": candidate.get("kind"),
        "title": candidate.get("title"),
        "person_name": candidate.get("person_name"),
        "likely_owner_id": candidate.get("likely_owner_id"),
        "workflow": candidate.get("workflow"),
        "independent_urls": list(candidate.get("independent_urls") or []),
    }


def _dates(candidate, reference, expiry_days, basis_day):
    checked = parse_day(candidate.get("date_checked")) or reference
    expires = basis_day + timedelta(days=expiry_days) if basis_day else None
    recheck = checked + timedelta(days=RECHECK_DAYS)
    if expires and recheck > expires:
        recheck = expires
    return {
        "age_days": (reference - basis_day).days if basis_day else None,
        "expires_on": expires.isoformat() if expires else None,
        "recheck_date": recheck.isoformat() if recheck else None,
    }


def qualify_candidate(candidate, account, *, reference, accepted_initiatives=()):
    """Return one accepted or rejected signal. Never infer budget or buying intent."""
    if candidate.get("buying_intent") or candidate.get("budget_from_job_change"):
        return _reject(candidate, "Buying intent and budget cannot be inferred from a job change or a title.")
    if not public_https(candidate.get("url") or ""):
        return _reject(candidate, "No public https source URL.")
    if section_index(candidate["url"]):
        return _reject(candidate, "Source URL is a section index, not the document that states the claim.")
    if not same_company(candidate, account):
        return _reject(candidate, "Company name does not match this account. The clause is blank.")
    if not (candidate.get("quote") or "").strip():
        return _reject(candidate, "No source quote. Unsupported claims are rejected.")

    kind = candidate.get("kind")
    if kind == "timing_trigger" or (kind != "job_posting" and LEADER_TITLE.search(candidate.get("title") or "")):
        return _qualify_leader(candidate, account, reference, accepted_initiatives)
    if kind == "job_posting":
        return _qualify_job(candidate, reference)
    return _qualify_initiative(candidate, reference)


def leader_weight(age_days):
    """Spec decay: full weight for 60 days, then half weight every 30 days, zero after 180.

    0-60: 1.0, 61-90: 0.5, 91-120: 0.25, 121-150: 0.125, 151-180: 0.0625, over 180: 0.
    """
    if age_days is None or age_days < 0 or age_days > NEW_LEADER_ZERO_DAYS:
        return 0.0
    if age_days <= NEW_LEADER_FULL_DAYS:
        return 1.0
    steps = -(-(age_days - NEW_LEADER_FULL_DAYS) // NEW_LEADER_HALF_EVERY_DAYS)
    return 0.5 ** steps


def _qualify_leader(candidate, account, reference, initiatives):
    title = candidate.get("title") or ""
    if not LEADER_TITLE.search(title):
        return _reject(candidate, "A timing trigger of this type must be a verified CTO, CIO, or CISO.")
    start = parse_day(candidate.get("effective_start")) or parse_day(candidate.get("event_date"))
    if start is None:
        return _reject(candidate, "No effective start or announcement date.")
    basis = "effective_start" if candidate.get("effective_start") else "event_date"
    age = (reference - start).days
    if age < 0:
        return _reject(candidate, "The start date is after the research date.")
    weight = leader_weight(age)
    if weight == 0:
        return _reject(
            candidate,
            f"Stale timing trigger. {age} days from the {basis.replace('_', ' ')}, past the {NEW_LEADER_ZERO_DAYS}-day window. Do not infer budget or buying intent.",
            age_days=age,
            age_basis=basis,
            signal_type="timing_trigger",
            weight=0.0,
        )
    dates = _dates(candidate, reference, NEW_LEADER_ZERO_DAYS, start)
    dates["age_basis"] = basis
    connected = _connected(candidate, initiatives)
    note = None
    if weight < 1:
        note = (f"Decayed timing trigger: {age} days from the {basis.replace('_', ' ')}. "
                f"Weight {weight:g} (full for {NEW_LEADER_FULL_DAYS} days, half every {NEW_LEADER_HALF_EVERY_DAYS} days, zero after {NEW_LEADER_ZERO_DAYS}).")
    return {
        **_base(candidate),
        **dates,
        "status": "accepted",
        "reject_reason": None,
        "note": note,
        "signal_type": "timing_trigger",
        "weight": weight,
        "can_lead": bool(connected),
        "rank_boost": bool(connected),
        "copy_clause": None,
        "buying_intent": None,
        "budget": "not_verified",
        "connection": "remit linked to an accepted engineering initiative" if connected else "no engineering initiative linked to this remit",
    }


def _connected(candidate, initiatives):
    owner = candidate.get("likely_owner_id")
    if not owner:
        return False
    return any(
        row.get("status") == "accepted"
        and row.get("signal_type") == "initiative"
        and row.get("likely_owner_id") == owner
        and row.get("workflow")
        for row in initiatives
    )


def _qualify_job(candidate, reference):
    posted = parse_day(candidate.get("event_date"))
    if posted is None:
        return _reject(candidate, "Job posting has no posted date.")
    age = (reference - posted).days
    if age < 0:
        return _reject(candidate, "Posted date is in the future.")
    text = f"{candidate.get('title') or ''} {candidate.get('quote') or ''}"
    hits = job_hits(text)
    role = (candidate.get("role_title") or "").strip()
    if not role or not hits:
        return _reject(
            candidate,
            "Job posting has no named role, or the description has none of the Devin-relevant phrases. The hiring clause is blank.",
            age_days=age,
        )
    if age > ENG_HIRING_DECAY_DAYS:
        return _reject(
            candidate,
            f"Stale job posting. {age} days old, past the {ENG_HIRING_DECAY_DAYS}-day engineering-hiring window. The hiring clause is blank.",
            age_days=age,
        )
    dates = _dates(candidate, reference, ENG_HIRING_DECAY_DAYS, posted)
    fresh = age <= JOB_CLAUSE_FRESH_DAYS
    spoken = role[0].lower() + role[1:] if role[:1].isupper() else role
    clause = f"you're hiring a {spoken}" if fresh else None
    note = None if fresh else (
        f"Hiring clause blanked. The posting is {age} days old, past the {JOB_CLAUSE_FRESH_DAYS}-day copy gate. "
        f"Evidence can stay until day {ENG_HIRING_DECAY_DAYS}."
    )
    return {
        **_base(candidate),
        **dates,
        "status": "accepted",
        "reject_reason": None,
        "note": note,
        "signal_type": "initiative",
        "can_lead": clause is not None,
        "rank_boost": False,
        "copy_clause": clause,
        "buying_intent": None,
        "job_language": hits,
        "workflow": candidate.get("workflow") or hits[0],
    }


def _qualify_initiative(candidate, reference):
    event = parse_day(candidate.get("event_date"))
    if event is None:
        return _reject(candidate, "Initiative has no event date.")
    age = (reference - event).days
    if age < 0:
        return _reject(candidate, "Event date is in the future.")
    if age > CURRENT_DAYS:
        return _reject(candidate, f"Stale initiative. {age} days old, past the {CURRENT_DAYS}-day window.", age_days=age)
    if not candidate.get("workflow"):
        return _reject(candidate, "No engineering workflow. A headline without a workflow Devin could help with is not a signal.")
    dates = _dates(candidate, reference, CURRENT_DAYS, event)
    urls = {candidate["url"], *(candidate.get("independent_urls") or [])}
    security = bool(re.search(r"\b(?:security|regulat|compliance)\b", candidate.get("claim") or "", re.I)) and not candidate.get("workflow")
    return {
        **_base(candidate),
        **dates,
        "status": "accepted",
        "reject_reason": None,
        "signal_type": "supporting" if security else "initiative",
        "can_lead": not security,
        "rank_boost": False,
        "copy_clause": None,
        "buying_intent": None,
        "tier": "top" if len(urls) >= 2 else "mid",
        "independent_sources": len(urls),
    }


def select_lead(signals):
    """Newest eligible event leads. A timing trigger leads only when it can_lead.

    can_lead is true for a new CTO, CIO, or CISO (all three are timing triggers) only when an accepted
    initiative ties their remit to an engineering workflow. A newer Why Now
    initiative still outranks an older role change, matching the outreach guide.
    """
    eligible = [row for row in signals if row.get("status") == "accepted" and row.get("can_lead")]
    if not eligible:
        return None
    return max(eligible, key=lambda row: (row.get("event_date") or "", bool(row.get("rank_boost")), row.get("weight", 1.0), row["id"]))


def qualify_all(candidates, account, *, reference):
    reference = parse_day(reference) if not isinstance(reference, date) else reference
    initiatives = []
    ordered = sorted(candidates, key=lambda row: (row.get("kind") == "timing_trigger", row.get("id") or ""))
    # Qualify initiatives and job postings first so a leader can see them.
    signals = []
    leaders = []
    for candidate in ordered:
        if candidate.get("kind") == "timing_trigger":
            leaders.append(candidate)
            continue
        signal = qualify_candidate(candidate, account, reference=reference, accepted_initiatives=initiatives)
        signals.append(signal)
        if signal["status"] == "accepted" and signal.get("signal_type") == "initiative":
            initiatives.append(signal)
    for candidate in leaders:
        signals.append(qualify_candidate(candidate, account, reference=reference, accepted_initiatives=initiatives))
    return signals
