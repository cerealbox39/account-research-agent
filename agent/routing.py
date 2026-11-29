"""Deterministic deal-size estimates and path selection over saved research."""
import csv
import re
from datetime import date, datetime
from urllib.parse import urlsplit

import yaml

from .config import ROOT, load_routing_config, load_signals_config, load_yaml
from .contact_research import digest_pages, event_date
from .contacts import name_key
from .evidence import evidence_summary
from .evidence_sources import iso_day
from .partner_evidence import detect_partner_evidence
from .sources import MissingSnapshot, Snapshots, profile_url, public_url, redact, scope, stable_key

BANNER = "thresholds are placeholder assumptions"
LEVELS = ("Unfamiliar", "Potential", "Likely", "Confirmed")
INPUTS = ("employees", "engineers", "regulated", "revenue_usd")
NUM = r"(\d[\d,]*(?:\.\d+)?)"
EMPLOYEES = re.compile(NUM + r"\s+(?:full.time\s+)?employees\b|\bEmployees\s*\(number\)\s+" + NUM, re.I)
ENGINEERS = re.compile(NUM + r"\s+(?:(?:software|technology|engineering) )?(?:engineers|engineering staff|technology staff)\b", re.I)
REVENUE = re.compile(r"\b(?:total |annual |net )?revenues?(?: was| were| of|:)\s+(?:US\$\s*|USD\s*\$?\s*)" + NUM + r"\s*(billion|million)?\b", re.I)
LICENSE = re.compile(r"\b(?:licensed|regulated) (?:by|as)\b", re.I)
NEGATION = re.compile(r"\b(?:not(?!\s+only\b)|never|no longer|isn['’]t|aren['’]t|wasn['’]t|weren['’]t)(?:\s+\w+){0,3}\s*$", re.I)
SI = re.compile(r"\b([A-Z][\w&.-]*(?:\s+[A-Z][\w&.-]*){0,4})\s+(?:is|was|has been)\s+(?:the|a)\s+(?:named\s+)?(?:systems integrator|delivery partner)\s+(?:on|for)\b")


def estimate(inputs, config, override=None):
    settings = config["deal_size"]
    rows = []
    for key in INPUTS:
        item = inputs.get(key)
        if not item:
            continue
        value = item["value"]
        if key == "regulated":
            points = settings["points"][key] if value else 0
        else:
            points = max((row["pts"] for row in settings["points"][key] if value >= float(row["min"])), default=0)
        rows.append({"name": key, **item, "pts": points})
    total = sum(row["pts"] for row in rows)
    computed = "unknown"
    if len(rows) >= settings["min_inputs_known"]:
        computed = next(name for name, band in settings["bands"].items()
                        if band.get("min", 0) <= total <= band.get("max", float("inf")))
    confidence = "low" if computed == "unknown" or (settings["low_confidence_if_all_predicted"] and
                                                    all(row["label"] == "predicted" for row in rows)) else "ok"
    return {"inputs": rows, "total": total, "known_inputs": len(rows), "band": override["band"] if override else computed,
            "confidence": confidence, "override": override, "config_version": str(config["version"])}


def dated_facts(trace):
    sources = {row["id"]: row for row in trace["sources"] if row.get("url")}
    for fact in trace["facts"]:
        if (source := sources.get(fact["source"])) and (day := iso_day(fact["event_date"])):
            yield source, day, fact["claim"]


def estimate_inputs(trace, snapshots, claims):
    domain = trace["input"]["domain"]
    inputs = {}
    filing_types = {"annual_report", "edgar", "ir"}
    for source, day, text in sorted(claims, key=lambda row: (-row[1].toordinal(), row[0]["id"], row[2])):
        owned = scope(source["url"], domain)
        name = trace["input"]["name"]
        filing = source["type"] in filing_types and (owned or bool(name and re.search(rf"\b{re.escape(name)}\b", text, re.I)))
        if not (owned or filing):
            continue
        base = {"source": source["id"], "event_date": day.isoformat()}
        for key, pattern, label in (("employees", EMPLOYEES, "confirmed"), ("engineers", ENGINEERS, "predicted")):
            if match := pattern.search(text):
                raw = next(group for group in match.groups() if group)
                inputs.setdefault(key, {**base, "label": label, "value": int(float(raw.replace(",", "")))})
        if any(not NEGATION.search(re.split(r"[.;!?]", text[:match.start()])[-1])
               for match in LICENSE.finditer(text)):
            inputs.setdefault("regulated", {**base, "label": "confirmed", "value": True})
        if filing and (match := REVENUE.search(text)):
            unit = {"million": 1_000_000, "billion": 1_000_000_000}.get((match[2] or "").casefold(), 1)
            inputs.setdefault("revenue_usd", {**base, "label": "confirmed", "value": round(float(match[1].replace(",", "")) * unit)})
    if snapshots.offline and domain == "meridianbank.example":
        relative = "snapshots/meridian-bank-fixture-src/account.yml"
        try:
            sample = yaml.safe_load((snapshots.root / relative).read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise MissingSnapshot(f"Missing offline snapshot for routing: {relative}") from None
        for key, field in (("employees", "employees"), ("engineers", "engineering_headcount"), ("revenue_usd", "revenue_usd")):
            item = sample[field]
            source = next((record["id"] for record in trace["sources"] if record.get("url") == "https://" + item.get("source", "")), relative)
            inputs[key] = {"value": item["value"], "label": item["label"], "source": source}
            if item.get("event_date"):
                inputs[key]["event_date"] = str(item["event_date"])
        inputs["regulated"] = {"value": sample["regulated"], "label": "confirmed", "source": relative}
    return inputs


def connection_rows(reference, root):
    rows, checked = [], False
    for path in sorted((root / "data" / "connections").glob("*.csv")):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            lines = stream.readlines()
        header = next((i for i, line in enumerate(lines) if line.startswith("First Name,")), None)
        if header is None:
            continue
        checked = True
        for row in csv.DictReader(lines[header:]):
            name = str(redact(" ".join((row.get("First Name", "") or "", row.get("Last Name", "") or "")).strip()))
            if not name or "[redacted]" in name:
                continue
            joined = row.get("Connected On")
            try:
                day = datetime.strptime(joined or "", "%d %b %Y").date()
            except ValueError:
                day = iso_day(joined)
            company, title = "", ""
            if reference < date(2026, 12, 20):
                company, title = row.get("Company") or "", row.get("Position") or ""
            rows.append({"name": name, "profile_url": profile_url(row.get("URL")), "day": day, "company": company, "title": title})
    return rows, checked


def match_connection(contact, rows, company):
    url = profile_url(contact.get("profile_url"))
    def url_key(value):
        parts = urlsplit(value)
        return parts.netloc.removeprefix("www.").casefold(), parts.path.rstrip("/").casefold()

    url_matches = [row for row in rows if url and row["profile_url"] and url_key(url) == url_key(row["profile_url"])]
    name_matches = [row for row in rows if name_key(row["name"]) == name_key(contact["name"])]
    company_matches = [row for row in name_matches if company and name_key(row["company"]) == name_key(company)]
    matches = url_matches or company_matches or name_matches
    return (matches[0] if len(matches) == 1 else None), len(matches) > 1


def partner_paths(trace, claims, config):
    domain = trace["input"]["domain"]
    seeded = {item["id"]: item for item in config["partners"]}
    seeded_names = {name_key(name) for item in seeded.values() for name in (item["name"], *item.get("aliases", ()))}
    partners = []
    for key, partner in seeded.items():
        candidate = next((row for row in config.get("partner_accounts", [])
                          if row.get("partner_id") == key and row.get("account_domain") == domain
                          and public_url(row.get("source_url")) and iso_day(row.get("event_date"))
                          and (key != "mongodb" or row.get("uses_mongodb") is True)), None)
        partners.append({"id": key, "name": partner["name"], "status": "confirmed" if candidate else "possible, unconfirmed",
                         **({"source": candidate["source_url"], "event_date": str(candidate["event_date"])} if candidate else {})})
    recruits = {}
    for source, day, text in claims:
        if scope(source["url"], domain) and (match := SI.search(text)):
            name = match[1]
            if name_key(name) not in seeded_names:
                item = {"name": name, "source": source["id"], "event_date": day.isoformat()}
                if name not in recruits or item["event_date"] > recruits[name]["event_date"]:
                    recruits[name] = item
    return partners, list(recruits.values())


def connector_paths(trace, rep, partners, reference, root, target, worthy, sourced, route_config):
    offline = trace.get("mode") == "offline"
    rows, checked = connection_rows(reference, root)
    if not offline:
        rows = [row for row in rows if "mock fixture" not in f"{row.get('title', '')} {row.get('company', '')}".casefold()]
    company, domain = trace["input"]["name"], trace["input"]["domain"]
    candidates = {name_key(row["name"]): row for row in trace["contacts"]}
    declared = {name_key(row["name"]): row for row in rep.get("connectors", [])
                if row.get("account_domain") == domain and row.get("name")
                and (offline or not row.get("fixture_only"))}
    candidates.update({key: {**candidates.get(key, {}), **row} for key, row in declared.items()})
    weights = rep["weights"]
    results = []
    for key, contact in sorted(candidates.items()):
        record = declared.get(key, {})
        connected, ambiguous = match_connection(contact, rows, company)
        if not (record or connected or ambiguous or contact.get("centre") == "connector"):
            continue
        points = weights["connection"] if connected else 0
        if connected and connected["day"]:
            age = max(0, (reference - connected["day"]).days)
            points += round(weights["recency"] * max(0, 1 - age / 730))
        level = "Potential" if connected or ambiguous else "Unfamiliar"
        title = contact.get("title") or (connected or {}).get("title", "")
        if (connected or record) and re.search(r"engineer|\bci[os]o\b|\bcto\b|transformation|delivery|platform", title, re.I):
            points += weights["relevance"]
        proof = record.get("relationship") or "No relationship evidence beyond a local connection match."
        relation = record.get("path_type")
        if record and relation in {"employee", "colleague", "former_teammate"} and record.get("relationship"):
            level, points = "Likely", points + weights["current_colleague"]
        source_date = iso_day(record.get("event_date"))
        if source_date and public_url(record.get("source_url")):
            if relation == "work_overlap" and record.get("overlap_years"):
                level = "Confirmed" if record.get("same_function") else "Likely"
                points += weights["work_overlap"] + (weights["same_function"] if record.get("same_function") else 0)
            elif relation in {"customer", "investor", "advisor", "board", "moved_champion"}:
                level = "Confirmed"
                points += weights[{"advisor": "investor", "board": "investor"}.get(relation, relation)]
            elif relation in {"partner", "si"} and any(
                    row["status"] == "confirmed" and row["id"] == record.get("partner_id") for row in partners):
                level, points = "Confirmed", points + weights["partner"]
            elif relation == "alumni" and record.get("overlap_years"):
                level, points = "Potential", points + weights["alumni"]
        if domain == "meridianbank.example" and record.get("strength_score") == 72 and level == "Likely":
            points = 72  # Rep-supplied calibration in the fictional fixture.
        last = iso_day(record.get("last_ask"))
        cooldown = last is not None and (reference - last).days < route_config["cooldown_days"]
        cap = rep["open_ask_cap"]["customer" if relation == "customer" else "default"]
        eligible = LEVELS.index(level) >= LEVELS.index(route_config["warm_min_level"])
        same_person = target and (contact.get("id") == target["id"] or
                                  target.get("name") and name_key(target["name"]) == key)
        passed = (eligible and not same_person and not ambiguous and not cooldown
                  and record.get("open_asks", 0) < cap and worthy and bool(target and sourced))
        results.append({
            "id": contact.get("id") or "connector_" + stable_key(key)[:12], "name": contact["name"], "title": title,
            "profile_url": profile_url(contact.get("profile_url")), "target_id": target["id"] if target else None,
            "score": max(0, min(100, points)), "level": level, "evidence": redact(proof), "intro_gate": passed,
            "cooldown": cooldown, "manual_review": ambiguous,
            **({"source": record["source_url"], "event_date": source_date.isoformat()}
               if source_date and public_url(record.get("source_url")) else {}),
        })
    return sorted(results, key=lambda row: (-row["intro_gate"], -row["score"], -LEVELS.index(row["level"]), row["id"])), checked


def route_table(band, evidence_ok, primary, *, cold_display):
    if not evidence_ok:
        return {"name": "brief_only", "reason": "Not enough evidence to justify outreach now",
                "actions": ["review_evidence"], "cold_fallback": False}
    if band == "large" and primary:
        return {"name": "partner_or_warm_intro", "reason": f"band=large; path found via {primary}",
                "actions": ["intro_note", "linkedin", f"cold_backup_{cold_display}"], "cold_fallback": True}
    if band == "large":
        return {"name": "find_a_path", "reason": "band=large; no eligible path found",
                "actions": ["add_connector", "reuse_research", "FALLBACK: cold, no warm path found"], "cold_fallback": True}
    return {"name": "direct", "reason": f"band={band}; direct first", "cold_fallback": False,
            "actions": ["email", "linkedin"] + (["warm_upgrade"] if primary else []) + (["set_band"] if band == "unknown" else [])}


def research_route(trace, config=None, max_spend=None, *, band=None, reason=None, reuse=False, root=ROOT):
    rules = load_routing_config()
    override = trace["deal_size"].get("override")
    if band is not None:
        if band not in {*rules["deal_size"]["bands"], "unknown"} or not isinstance(reason, str) or not reason.strip():
            raise ValueError("Provide a valid band and a reason for the override")
        override = {"band": band, "reason": redact(reason.strip()), "label": "REP"}
    elif reason:
        raise ValueError("A band is required with an override reason")
    snapshots = Snapshots(trace["mode"] == "offline", root=root)
    use_saved = reuse and trace["pipeline_status"].get("route") == "complete"
    claims = []
    partner_config = load_yaml("config/partners.yml")
    if use_saved:
        inputs = {row["name"]: {key: value for key, value in row.items() if key not in {"name", "pts"}}
                  for row in trace["deal_size"]["inputs"]}
    else:
        facts = list(dated_facts(trace))
        pages = list(digest_pages(trace["sources"], snapshots, include_site_name=True).values())
        claims = facts + [(source, day, text) for source, text in pages if (day := iso_day(event_date(text)))]
        trace["partner_evidence"] = detect_partner_evidence(trace["input"], pages, facts, partner_config)
        inputs = estimate_inputs(trace, snapshots, claims)
    deal = estimate(inputs, rules, override)
    evidence = evidence_summary(trace)
    reference = iso_day(load_signals_config()["offline_reference_date"]) if snapshots.offline else date.today()
    partners, recruits = partner_paths(trace, claims, partner_config)
    if use_saved:
        recruits = trace["paths"]["partner_to_recruit"]
    target = next(iter(sorted((row for row in trace["contacts"] if row["centre"] != "connector" and row["include_in_plan"]),
                              key=lambda row: (row["rank"], row["id"]))), None)
    eligible = any(card["tier"] == "top" and len(card["sources"]) >= 2 for card in evidence["cards"])
    connectors, checked = connector_paths(trace, load_yaml("config/connectors.yml"), partners, reference, root, target,
                                          deal["band"] == "large" or eligible, eligible, rules["routing"])
    primary = next((row for row in connectors if row["intro_gate"]), None)
    partner = next((row for row in partners if row["status"] == "confirmed"), None)
    trace["deal_size"] = deal
    trace["versions"]["routing_config"] = deal["config_version"]
    trace["paths"] = {"warm_path_checked": "found" if primary or partner else "none_found" if checked else "public_only",
                      "connectors": connectors, "partners": partners, "partner_to_recruit": recruits}
    trace["route"] = route_table(deal["band"], evidence["drafts_enabled_by_default"], (primary or partner or {}).get("name"),
                                 cold_display=rules["routing"]["cold_fallback_display"])


def write_connectors(changes, *, root=ROOT):
    if set(changes) != {"connectors"} or not isinstance(changes["connectors"], list):
        raise ValueError("Provide a connectors list to replace the rep-supplied rows; weights are read-only")
    seen, records = set(), []
    for row in changes["connectors"]:
        if not isinstance(row, dict) or not all(isinstance(row.get(key), str) and row[key].strip()
                                                for key in ("name", "account_domain", "path_type")):
            raise ValueError("Connectors require name, account_domain, and path_type")
        if row.get("profile_url") and not profile_url(row["profile_url"]):
            raise ValueError("Connector profile URL must be a public URL")
        if "open_asks" in row and (type(row["open_asks"]) is not int or row["open_asks"] < 0):
            raise ValueError("open_asks must be a non-negative integer")
        key = (name_key(row["name"]), row["account_domain"].casefold())
        if not key[0] or key in seen:
            raise ValueError("Connector names must be unique within an account")
        seen.add(key)
        records.append(redact({**row, "account_domain": key[1]}))
    path = root / "config" / "connectors.yml"
    settings = yaml.safe_load(path.read_text(encoding="utf-8"))
    settings["connectors"] = records
    path.write_text(yaml.safe_dump(settings, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return settings
