"""Checks that sit on the shared account record, outside any one draft."""
from .people import lint_people


def lint_claims(claims):
    errors = []
    for row in claims:
        if row.get("status") == "gap":
            if not (row.get("gap") or "").strip():
                errors.append(f"{row['id']} is a gap with no description.")
            continue
        if row.get("inference"):
            if not str(row.get("claim") or "").startswith("Inferred:"):
                errors.append(f"{row['id']} is an inference and must start with 'Inferred:'.")
            continue
        if not str(row.get("url") or "").startswith("https://"):
            errors.append(f"{row['id']} needs a public https URL.")
        if not row.get("event_date") and not row.get("date_unknown"):
            errors.append(f"{row['id']} needs an event date or an explicit date_unknown flag.")
    return errors


def lint_hypotheses(hypotheses, signals):
    errors = []
    accepted = {row["id"] for row in signals if row.get("status") == "accepted"}
    if not hypotheses:
        return ["Add a hypothesis, or record that there is not enough evidence to form one."]
    for row in hypotheses:
        if row.get("ownership") == "confirmed" and not row.get("remit_fact_id"):
            errors.append(f"{row['id']} says the remit is confirmed but names no fact.")
        if row.get("ownership") == "inferred" and not row.get("inference_reason"):
            errors.append(f"{row['id']} inferred ownership needs a reason.")
        team = row.get("team_evidence_ids") or []
        if not team and not (row.get("verify_next") or "").strip():
            errors.append(f"{row['id']} has no evidence from the team doing the work and no verify-next step.")
        for item in team:
            if item not in accepted:
                errors.append(f"{row['id']} cites {item}, which is not an accepted signal.")
    return errors


def warm_recommendation(account):
    """Cold outreach waits until a warm path has been checked. Fiction is not a path."""
    warm = account.get("warm_path") or {}
    status = warm.get("status") or "not_checked"
    if status == "approved" and warm.get("path_id"):
        return {"next": "warm", "detail": "An approved warm path is on the record. Use it before cold outreach."}
    if status in {"none_found", "public_only"}:
        return {"next": "cold", "detail": "No approved warm path. A cold draft is the next move. The rep sends it."}
    return {"next": "hold", "detail": "The warm path has not been checked. Do not recommend cold outreach yet."}


def lint_record(record, signals):
    errors = []
    errors.extend(lint_claims(record.get("claims") or []))
    errors.extend(lint_people(record.get("people") or [], record.get("claims") or []))
    errors.extend(lint_hypotheses(record.get("hypotheses") or [], signals))
    fictional = record.get("fictional_crm") or {}
    if fictional and fictional.get("label") != "Mock fixture":
        errors.append("Fictional CRM must be labelled 'Mock fixture'.")
    if fictional and (record.get("warm_path") or {}).get("status") == "approved" and fictional.get("used_as_warm_path"):
        errors.append("Fictional CRM cannot approve a warm path.")
    return errors
