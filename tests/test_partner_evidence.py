from datetime import date

import pytest

from agent.config import load_yaml
from agent.core import contact_summary
from agent.partner_evidence import detect_partner_evidence


ACCOUNT = {"name": "Example Bank", "domain": "example-bank.example"}
SOURCE = {"url": "https://publisher.example/case-study", "status": "ok"}
EVENT = date(2026, 5, 12)


def evidence(claims):
    return {row["id"]: row for row in detect_partner_evidence(ACCOUNT, claims, load_yaml("config/partners.yml"))}


@pytest.mark.parametrize(("day", "statement"), [
    (EVENT, "Infosys provided technology services to Example Bank."),
    (None, "2026-05-12 — Infosys deployed a payments platform for Example Bank."),
    (None, "Example Bank was served by Infosys on 12 May 2026."),
])
def test_partner_evidence_confirms_only_an_explicit_dated_relationship(day, statement):
    assert evidence([(SOURCE, day, statement)])["infosys"] == {
        "id": "infosys", "partner": "Infosys", "status": "confirmed-with-source",
        "source_url": SOURCE["url"], "event_date": EVENT.isoformat(), "summary": statement,
    }


@pytest.mark.parametrize("statement", [
    "Example Bank invited Infosys to submit a bid.",
    "Infosys served Example Bank. Copyright 2026-05-12.",
    "Infosys might serve Example Bank.",
    "Infosys served Other Bank and met with Example Bank.",
])
def test_partner_evidence_keeps_account_specific_leads_unconfirmed(statement):
    assert evidence([(SOURCE, None, statement)])["infosys"] == {
        "id": "infosys", "partner": "Infosys", "status": "possible-unconfirmed",
        "source_url": None, "event_date": None, "summary": None,
    }


@pytest.mark.parametrize("statement", [
    "Infosys provided technology services to Other Bank.",
    "Infosys did not serve Example Bank.",
    "Infosys and Cognition are partnering in financial services without naming clients.",
    "Infosys and Cognition announced a global partnership at Example Bank's summit.",
    "Infosys is deploying Devin for its clients in banking. Example Bank publishes its earnings.",
    "Infosys is deploying Devin at undisclosed clients, while Example Bank publishes its earnings.",
])
def test_partner_evidence_ignores_unrelated_or_unnamed_client_announcements(statement):
    rows = evidence([(SOURCE, EVENT, statement)])
    assert list(rows) == sorted(row["id"] for row in load_yaml("config/partners.yml")["partners"])
    assert {row["status"] for row in rows.values()} == {"none"}


def test_partner_evidence_requires_a_public_source():
    source = {**SOURCE, "url": "https://www.linkedin.com/company/infosys/"}
    rows = evidence([(source, EVENT, "Infosys served Example Bank.")])
    assert rows["infosys"]["status"] == "none"


def test_older_traces_have_no_partner_evidence():
    assert contact_summary({"contacts": []})["partner_evidence"] == []
