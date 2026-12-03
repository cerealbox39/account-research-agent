"""Separate a one-off edit from a standing preference or a research correction."""
from copy import deepcopy

from .prefs import DEFAULT_PREFERENCES, fresh_preferences  # noqa: F401
from .rules_text import enforceable, word_limit


def apply_feedback(preferences, rules, claims, feedback):
    """Return updated preferences, rules, and claims. Does not promote an unverified correction."""
    preferences = deepcopy(preferences)
    rules = deepcopy(rules)
    claims = deepcopy(claims)
    kind = feedback["kind"]
    record = {"id": feedback["id"], "kind": kind, "text": feedback.get("text") or "", "applied": False}
    if kind == "one_off":
        record["applied"] = False
        record["note"] = "One-off edit. Preferences and rules were left unchanged."
        return preferences, rules, claims, record
    if kind == "preference":
        preferences["revision"] = preferences.get("revision", 1) + 1
        for key, value in (feedback.get("set") or {}).items():
            if key in {"revision"}:
                continue
            if isinstance(value, dict) and isinstance(preferences.get(key), dict):
                preferences[key] = {**preferences[key], **value}
            else:
                preferences[key] = value
        new_cap = ((feedback.get("set") or {}).get("lengths") or {}).get("first_email_max_words")
        if new_cap is not None:
            # A new cap from preferences supersedes older word-cap rules, so a raised cap is not blocked by an old rule.
            for row in rules:
                if row.get("enabled", True) and word_limit(row.get("text", "")):
                    row["enabled"] = False
                    row["superseded_by"] = feedback["id"]
        rule_text = (feedback.get("rule") or "").strip()
        cap = word_limit(rule_text) if rule_text else None
        if cap:
            preferences.setdefault("lengths", {})
            preferences["lengths"] = {**preferences["lengths"], "first_email_max_words": cap}
        if rule_text:
            rule = {
                "id": feedback["id"],
                "text": rule_text,
                "kind": "hard" if enforceable(rule_text) else "soft",
                "enabled": True,
                "origin": "rep",
                "source_text": feedback.get("text") or rule_text,
            }
            rules = [row for row in rules if row.get("text", "").casefold() != rule_text.casefold()]
            rules.append(rule)
            record["executable"] = rule["kind"] == "hard"
            if rule["kind"] == "soft":
                record["note"] = "Saved as a soft instruction. There is no executable check for this wording."
        record["applied"] = True
        return preferences, rules, claims, record
    if kind == "research_correction":
        fact_id = feedback.get("fact_id")
        fact = next((row for row in claims if row["id"] == fact_id), None)
        if fact is None:
            record["note"] = "Unknown fact. Nothing was changed."
            return preferences, rules, claims, record
        fact["status"] = "pending_review"
        fact["exclusion"] = "excluded_from_outreach_while_under_review"
        fact["rep_comment"] = feedback.get("text") or ""
        proposed = (feedback.get("proposed_claim") or "").strip()
        if proposed:
            record["proposed_claim"] = proposed
            record["promoted"] = False
            if feedback.get("source_verified") and str(feedback.get("source_url") or "").startswith("https://"):
                fact["status"] = "excluded"
                claims.append({
                    "id": feedback["id"] + "_verified",
                    "claim": proposed,
                    "quote": feedback.get("source_quote") or "",
                    "url": feedback["source_url"],
                    "event_date": feedback.get("event_date"),
                    "status": "eligible",
                    "inference": False,
                    "section": fact.get("section") or "research",
                })
                record["promoted"] = True
                record["note"] = "The old claim stays excluded. The replacement is a separate fact with its own source."
            else:
                record["note"] = "Comment stored. It is not a fact until a public source is verified."
        else:
            fact["status"] = "excluded"
            record["promoted"] = False
            record["note"] = "Claim excluded. No replacement was added."
        record["applied"] = True
        return preferences, rules, claims, record
    raise ValueError("Feedback kind must be one_off, preference, or research_correction.")
