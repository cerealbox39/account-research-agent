"""Mock CRM fixture: validation, account matching, and lookalike heuristics."""
import pytest

from agent.crm import account_row, crm_context, crm_lookalikes, load_crm


def test_fixture_loads_and_is_shape_valid():
    rows = load_crm()
    assert len(rows) >= 6
    customers = [row for row in rows if row["relationship"] == "customer"]
    names = {row["name"] for row in customers}
    assert {"Nubank", "Itaú Unibanco", "Citi", "OCBC", "Santander"} <= names
    for row in customers:
        assert row["verified"]["url"].startswith("https://")
        assert row["verified"]["checked"]
        assert row["work_type"] in ("bounded_migration", "tech_debt")


def test_prospect_rows_carry_no_verification():
    for row in load_crm():
        if row["relationship"] == "prospect":
            assert "verified" not in row or not row["verified"]


def test_invalid_customer_row_is_rejected(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "crm-accounts.yml").write_text(
        "accounts:\n  - name: FakeCo\n    relationship: customer\n    notes: ['x']\n", encoding="utf-8")
    with pytest.raises(ValueError, match="verified"):
        load_crm(root=tmp_path)


def test_verified_prospect_is_rejected(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "crm-accounts.yml").write_text(
        "accounts:\n  - name: ProspectCo\n    relationship: prospect\n    notes: ['x']\n"
        "    verified: {url: 'https://example.com', checked: 2026-11-29}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="must not carry"):
        load_crm(root=tmp_path)


def trace_for(domain, name, signals):
    return {
        "input": {"domain": domain, "name": name},
        "evidence": [{"id": f"e_{signal}", "signal": signal, "facts": [], "score": 5, "tier": "mid"}
                     for signal in signals],
    }


def test_account_match_by_domain_then_name():
    rows = load_crm()
    assert account_row(trace_for("uob.com.sg", "Whatever", []), rows)["name"] == "UOB"
    assert account_row(trace_for(None, "UOB", []), rows)["name"] == "UOB"
    assert account_row(trace_for("unknown.example", "Unknown Co", []), rows) is None


def test_lookalikes_rank_same_industry_first():
    rows = load_crm()
    uob = account_row(trace_for("uob.com.sg", "UOB", []), rows)
    cards = [{"signal": "named_migration", "facts": [], "score": 5, "tier": "mid"}]
    matches = crm_lookalikes(cards, uob, rows)
    assert matches
    assert all(row["work_type"] == "bounded_migration" for row in matches)
    # UOB is apac banking: every match is banking, so ordering falls to name; all rows are banking-industry.
    assert all(row["same_industry"] for row in matches)
    assert matches[0]["label"] == "example — verify before use"
    assert all(row["url"].startswith("https://") for row in matches)


def test_no_cards_means_no_lookalikes():
    assert crm_lookalikes([], None, load_crm()) == []


def test_prospects_never_appear_as_lookalikes():
    rows = load_crm()
    cards = [{"signal": "named_migration", "facts": [], "score": 5, "tier": "mid"}]
    for row in crm_lookalikes(cards, None, rows):
        matched = next(account for account in rows if account["name"] == row["name"])
        assert matched["relationship"] == "customer"


def test_crm_context_shape_for_known_and_unknown_accounts():
    context = crm_context(trace_for("uob.com.sg", "UOB", ["legacy_stack_hiring"]))
    assert context["mock"] is True
    assert context["matched"] is True
    assert context["account"]["relationship"] == "prospect"
    assert context["account"]["industry"] == "banking"
    assert context["account"]["notes"]
    assert all("invent" not in note.casefold() or "do not" in note.casefold() for note in context["account"]["notes"])

    unknown = crm_context(trace_for("nowhere.example", "Nowhere", []))
    assert unknown["matched"] is False
    assert unknown["account"] is None
    assert unknown["lookalikes"] == []
