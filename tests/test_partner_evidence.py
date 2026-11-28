from datetime import date

import pytest

from agent import sources
from agent.config import load_yaml
from agent.contact_research import digest_pages
from agent.core import contact_summary
from agent.partner_evidence import detect_partner_evidence


ACCOUNT = {"name": "Example Bank", "domain": "example-bank.example"}
SOURCE = {"url": "https://publisher.example/case-study", "status": "ok"}
EVENT = date(2026, 5, 12)


def evidence(pages, facts=(), *, account=ACCOUNT):
    return {row["id"]: row for row in detect_partner_evidence(account, pages, facts, load_yaml("config/partners.yml"))}


@pytest.mark.parametrize(("day", "statement"), [
    (EVENT, "Infosys provided technology services to Example Bank."),
    (None, "2026-05-12 — Infosys deployed a payments platform for Example Bank."),
    (None, "Example Bank was served by Infosys on 12 May 2026."),
    (None, "Infosys deployed no-code software for Example Bank on 2026-05-12."),
])
def test_partner_evidence_confirms_only_an_explicit_dated_relationship(day, statement):
    facts = [(SOURCE, day, statement)] if day else []
    assert evidence([(SOURCE, statement)], facts)["infosys"] == {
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
    assert evidence([(SOURCE, statement)])["infosys"] == {
        "id": "infosys", "partner": "Infosys", "status": "possible-unconfirmed",
        "source_url": None, "event_date": None, "summary": None,
    }


@pytest.mark.parametrize("statement", [
    "Infosys did not serve Example Bank.",
    "Infosys built no payments platform for Example Bank.",
    "Infosys built nothing--not a single payments platform for Example Bank.",
    "Infosys built nothing—not a single payments platform for Example Bank.",
    "Infosys didn’t deploy a platform for Example Bank.",
    "Infosys terminated its work for Example Bank.",
])
def test_negated_partner_work_is_only_possible_even_with_a_dated_fact(statement):
    row = evidence([(SOURCE, statement)], [(SOURCE, EVENT, statement)])["infosys"]
    assert row["status"] == "possible-unconfirmed"
    assert (row["source_url"], row["event_date"], row["summary"]) == (None, None, None)


@pytest.mark.parametrize("statement", [
    "Infosys provided technology services to Other Bank.",
    "Infosys and Cognition are partnering in financial services without naming clients.",
    "Infosys and Cognition announced a global partnership at Example Bank's summit.",
    "Infosys is deploying Devin for its clients in banking. Example Bank publishes its earnings.",
    "Infosys is deploying Devin at undisclosed clients, while Example Bank publishes its earnings.",
    "LTM is deploying Devin across its clients including the top 5 global banks. Example Bank publishes its earnings.",
    "LTM is deploying Devin at unnamed banks, while Example Bank publishes its earnings.",
    "LTIMindtree is deploying Devin at unnamed banks, while Example Bank publishes its earnings.",
    "Example Bank looks ahead to the next quarter.",
    "example bank hired ahead to deploy software.",
    "Example Bank reported higher LTM revenue.",
    "Example Bank delivered strong LTM revenue.",
    "Example Bank reported its LTM partnership earnings.",
])
def test_partner_evidence_ignores_unrelated_or_unnamed_client_announcements(statement):
    rows = evidence([(SOURCE, statement)], [(SOURCE, EVENT, statement)])
    assert list(rows) == sorted(row["id"] for row in load_yaml("config/partners.yml")["partners"])
    assert {row["status"] for row in rows.values()} == {"none"}


def test_partner_evidence_requires_a_public_source():
    source = {**SOURCE, "url": "https://www.linkedin.com/company/infosys/"}
    rows = evidence([(source, "Infosys served Example Bank.")], [(source, EVENT, "Infosys served Example Bank.")])
    assert rows["infosys"]["status"] == "none"


@pytest.mark.parametrize(("partner_id", "statement", "status"), [
    ("ahead", "AHEAD delivered consulting services to Example Bank on 2026-05-12.", "confirmed-with-source"),
    ("ltm", "LTM served Example Bank on 2026-05-12.", "confirmed-with-source"),
    ("ltm", "Example Bank partnered with LTM to explore new systems.", "possible-unconfirmed"),
    ("ltm", "LTM is a delivery partner for Example Bank.", "possible-unconfirmed"),
    ("ltm", "LTM did not serve Example Bank.", "possible-unconfirmed"),
    ("ltm", "ltm served Example Bank on 2026-05-12.", "none"),
])
def test_short_partner_names_are_case_sensitive_and_ltm_needs_relationship_context(partner_id, statement, status):
    assert evidence([(SOURCE, statement)])[partner_id]["status"] == status


@pytest.mark.parametrize(("statement", "status"), [
    ("LTIMindtree served Example Bank on 2026-05-12.", "confirmed-with-source"),
    ("LTM Limited deployed software for Example Bank on 2026-05-12.", "confirmed-with-source"),
    ("Example Bank invited LTIMindtree Limited to bid.", "possible-unconfirmed"),
])
def test_ltm_full_aliases_map_to_the_canonical_partner(statement, status):
    row = evidence([(SOURCE, statement)])["ltm"]
    assert (row["partner"], row["status"]) == ("LTM", status)


def test_extracted_clause_cannot_confirm_when_full_source_sentence_denies_it():
    clause = "Infosys served Example Bank."
    statement = "2026-05-12 — It is not true that " + clause
    rows = evidence([(SOURCE, statement)], [(SOURCE, EVENT, clause)])
    assert rows["infosys"]["status"] == "possible-unconfirmed"
    assert evidence([], [(SOURCE, EVENT, clause)])["infosys"]["status"] == "none"


@pytest.mark.parametrize("redirect", [False, True])
def test_domain_only_case_study_uses_name_from_official_homepage(tmp_path, monkeypatch, redirect):
    account = {**ACCOUNT, "name": ACCOUNT["domain"]}
    case = (SOURCE, "Infosys served Example Bank on 2026-05-12.")
    assert evidence([case], account=account)["infosys"]["status"] == "none"
    unrelated = {**SOURCE, "url": "https://other.example/", "homepage_site_name": "Example Bank"}
    assert evidence([(unrelated, "An unrelated home page."), case], account=account)["infosys"]["status"] == "none"

    homepage = "https://" + account["domain"] + "/"
    snapshots = sources.Snapshots(False, tmp_path)
    site = sources.CompanySite(snapshots)

    def get(url):
        if url.endswith("/robots.txt"):
            return 200, {}, b"User-agent: *"
        if redirect and url == homepage:
            return 301, {"Location": "/index.html"}, b""
        if url.endswith("/newsroom"):
            return 200, {"Content-Type": "text/html"}, b'<meta property="og:site_name" content="Other Bank"><p>News.</p>'
        return 200, {"Content-Type": "text/html"}, b'<meta property="og:site_name" content="Example Bank"><p>Welcome.</p>'

    monkeypatch.setattr(site, "_get", get)
    source = site.fetch(homepage, account["domain"])
    source["type"] = "company_site"
    final_url = homepage + "index.html" if redirect else homepage
    assert source["url"] == final_url
    cached = digest_pages([source], sources.Snapshots(True, tmp_path), include_site_name=True)
    assert evidence([cached[final_url], case], account=account)["infosys"]["status"] == "confirmed-with-source"
    newsroom = homepage + "newsroom"
    subpage = {**site.fetch(newsroom, account["domain"]), "type": "newsroom"}
    pages = digest_pages([subpage], sources.Snapshots(True, tmp_path), include_site_name=True)
    other_case = (SOURCE, "Infosys served Other Bank on 2026-05-12.")
    domain_case = (SOURCE, f"Infosys served {account['domain']} on 2026-05-12.")
    assert evidence([pages[newsroom], other_case], account=account)["infosys"]["status"] == "none"
    assert evidence([pages[newsroom], domain_case], account=account)["infosys"]["status"] == "confirmed-with-source"


def test_older_traces_have_no_partner_evidence():
    assert contact_summary({"contacts": []})["partner_evidence"] == []


@pytest.mark.parametrize("fact_date", [None, date(2026, 7, 1)])
def test_partner_evidence_prefers_explicit_service_date_to_publication_date(fact_date):
    sentence = "2026-07-01 — Infosys served Example Bank on May 12, 2026."
    facts = [(SOURCE, fact_date, sentence)] if fact_date else []
    row = evidence([(SOURCE, sentence)], facts)["infosys"]
    assert (row["status"], row["event_date"]) == ("confirmed-with-source", "2026-05-12")
