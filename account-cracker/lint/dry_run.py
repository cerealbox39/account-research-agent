"""Labelled DBS dry run. Nothing is sent, and nothing is installed in Grok Bot."""
from datetime import date
from pathlib import Path

import yaml

from .cases import match_case
from .drafting import lint_draft, lint_followups, lint_swap
from .feedback import apply_feedback, fresh_preferences
from .packet import lint_record, warm_recommendation
from .qualify import qualify_all, select_lead
from .tracking import mark_delivered, scan_media

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = date(2026, 12, 3)
ACCOUNT = {
    "name": "DBS",
    "domain": "dbs.com",
    "legal_name": "DBS Group Holdings Ltd",
    "industry": "finance",
    "subsector": "banking",
    "research_date": "2026-12-03",
    "fit": "strong",
    "fit_reason": "Regulated bank with published payment-integration work (Stripe MOU). EBANX matches on industry and use case (payment provider integration).",
    "warm_path": {
        "status": "none_found",
        "note": "The saved DBS demo recorded warm_path_checked: none_found. The fictional CRM notes are not a path.",
    },
}

CLAIMS = [
    {
        "id": "c_stripe",
        "section": "signals",
        "claim": "DBS and Stripe signed an MOU to explore jointly developing agentic AI capabilities for DBS customers.",
        "quote": "Aug 27, 2026 DBS and Stripe signed a memorandum of understanding on cross-border payments and agentic commerce, under which they will explore jointly developing agentic AI capabilities for DBS customers.",
        "url": "https://www.dbs.com/newsroom/DBS_and_Stripe_partner_to_accelerate_the_digital_and_AI_powered_economy_in_Asia",
        "event_date": "2026-08-27",
        "date_checked": "2026-12-02",
        "source_label": "snippet",
        "status": "eligible",
        "inference": False,
    },
    {
        "id": "c_memo",
        "section": "signals",
        "claim": "DBS rolled out an agentic credit memo tool to about 1,500 employees, targeting at least a 30% reduction in time spent.",
        "quote": "Aug 19, 2026 DBS rolled out an agentic AI tool that handles more than 70 tasks to draft corporate credit memos to about 1,500 employees, aiming to cut the time spent on them by at least 30%.",
        "url": "https://www.dbs.com/newsroom/DBS_scales_agentic_AI_to_transform_way_of_working_for_corporate_bankers_freeing_up_time_for_more_strategic_client_engagements",
        "event_date": "2026-08-19",
        "date_checked": "2026-12-02",
        "source_label": "snippet",
        "status": "eligible",
        "inference": False,
    },
    {
        "id": "c_derrick",
        "section": "org",
        "claim": "Group COO Derrick Goh oversees Operations and Transformation & Data, where Nimish Panchmatia is Chief Data and Transformation Officer; DBS has not published Panchmatia's reporting line.",
        "quote": "Group COO Derrick Goh, a role created in Apr 2025, oversees Operations, Transformation & Data, and Marketing & Communications, and Nimish Panchmatia holds the title Chief Data and Transformation Officer.",
        "url": "https://imagine.ai/research/dbs",
        "event_date": None,
        "date_unknown": True,
        "date_checked": "2026-12-02",
        "status": "eligible",
        "inference": False,
        "source_label": "snippet",
        "source_note": "Recorded in the saved DBS demo profile. This dry run did not re-fetch the page, so it is a snippet, not fetched.",
    },
    {
        "id": "c_eugene",
        "section": "org",
        "claim": "DBS's CIO Eugene Huang runs central technology and data platforms and reports to the CEO.",
        "quote": "CEO Tan Su Shan sets the AI strategy, CIO Eugene Huang runs the technology and data platforms.",
        "url": "https://imagine.ai/research/dbs",
        "event_date": None,
        "date_unknown": True,
        "date_checked": "2026-12-02",
        "status": "eligible",
        "inference": False,
        "source_label": "snippet",
        "source_note": "Recorded in the saved DBS demo profile. This dry run did not re-fetch the page, so it is a snippet, not fetched.",
    },
    {
        "id": "c_eugene_start",
        "section": "org",
        "claim": "DBS appointed Eugene Huang CIO in May 2024 and said the CIO reports to the CEO.",
        "quote": "DBS appointed Eugene Huang CIO in May 2024 and said the CIO reports to the CEO.",
        "url": "https://imagine.ai/research/dbs",
        "event_date": "2024-05-01",
        "date_precision": "month",
        "date_checked": "2026-12-02",
        "status": "eligible",
        "inference": False,
        "source_label": "snippet",
        "source_note": "The demo also recorded https://www.dbs.com/newsroom/DBS_appoints_veteran_technologist_Eugene_Huang_as_Chief_Information_Officer. This dry run did not re-read that page, so the sentence stays on the profile quote.",
    },
    {
        "id": "c_ebanx",
        "section": "customer_proof",
        "claim": "Time to complete a key engineering workstream that was estimated at six weeks: 12 hours",
        "quote": "12 hours Time to complete a key engineering workstream that was estimated at six weeks. The project, scoped for six weeks, was delivered by Devin in about twelve hours.",
        "result": "Time to complete a key engineering workstream that was estimated at six weeks: 12 hours",
        "prose": "EBANX had Devin deliver a payment provider integration scoped at six weeks in about 12 hours.",
        "scope": "One payment provider integration at EBANX. Not typical, and not a DBS result.",
        "url": "https://devin.ai/customers/ebanx",
        "event_date": None,
        "date_unknown": True,
        "date_checked": "2026-12-03",
        "source_label": "fetched",
        "status": "eligible",
        "inference": False,
    },
    {
        "id": "c_ebanx_prs",
        "section": "customer_proof",
        "claim": "92% Share of merged PRs authored by Devin",
        "quote": "In the core payments platform, where most of EBANX's engineering work lands, 92% of merged PRs are created with Devin.",
        "result": "92% Share of merged PRs authored by Devin",
        "prose": "EBANX reports that 92% of merged PRs in its core payments platform are created with Devin.",
        "scope": "Core payments platform PRs at EBANX only.",
        "url": "https://devin.ai/customers/ebanx",
        "event_date": None,
        "date_unknown": True,
        "date_checked": "2026-12-03",
        "source_label": "fetched",
        "status": "eligible",
        "inference": False,
    },
    {
        "id": "c_itau",
        "section": "customer_proof",
        "claim": "6x faster .NET -> Java migration of 59 services",
        "quote": "6x faster .NET -> Java migration of 59 services",
        "result": "6x faster .NET -> Java migration of 59 services",
        "url": "https://devin.ai/customers/itau",
        "event_date": None,
        "date_unknown": True,
        "date_checked": "2026-12-03",
        "source_label": "fetched",
        "status": "eligible",
        "inference": False,
    },
    {
        "id": "c_segment",
        "section": "financial",
        "claim": "Singapore and Hong Kong delivered total income of SGD 14.7 billion in the DBS Annual Report 2025 geographic segment.",
        "quote": "Singapore and Hong Kong, our two largest markets, delivered total income growth of 1% to SGD 14.7 billion and 4% to SGD 3.52 billion respectively despite significant rate headwinds.",
        "url": "https://www.dbs.com/iwov-resources/images/investors/annual-report/dbs-annual-report-2025.pdf",
        "event_date": None,
        "date_unknown": True,
        "date_checked": "2026-12-02",
        "source_label": "snippet",
        "status": "eligible",
        "inference": False,
        "source_note": "This sentence is a geographic segment. It is not DBS group revenue. The rep flags it in the dry run.",
    },
]

PEOPLE = [
    {
        "id": "p_derrick",
        "name": "Derrick Goh",
        "given_name": "Derrick",
        "title": "Group Chief Operating Officer",
        "centre": "problem_owner",
        "bucket": "other",
        "role_status": "confirmed",
        "remit_fact_id": "c_derrick",
        "budget": "not_verified",
        "why": "Published remit covers Operations and Transformation & Data. Budget is not stated.",
    },
    {
        "id": "p_eugene",
        "name": "Eugene Huang",
        "given_name": "Eugene",
        "title": "Chief Information Officer",
        "centre": "technical_evaluator",
        "bucket": "budget_owner",
        "role_status": "confirmed",
        "remit_fact_id": "c_eugene",
        "budget": "not_verified",
        "why": "Budget owner by title (CIO). Published remit is the technology and data platforms, reporting to the CEO. Budget itself is not verified. The May 2024 start is past the 180-day decay, so it is not a timing trigger.",
    },
    {
        "id": "p_nimish",
        "name": "Nimish Panchmatia",
        "given_name": "Nimish",
        "title": "Chief Data and Transformation Officer",
        "centre": "transformation",
        "bucket": "champion",
        "direct_reports_gap": "DBS has not published who reports to him. Verify next: a DBS page or job post that says 'reports to the Chief Data and Transformation Officer'.",
        "role_status": "inferred",
        "inference_reason": "DBS has not published the reporting line. The title sits under the COO's published Transformation & Data remit.",
        "reports_to": "p_derrick",
        "budget": "not_verified",
        "why": "Relevant title. Reporting line is inferred, so he is not the first outreach recipient.",
    },
    {
        "id": "p_kian",
        "name": "Soh Kian Tiong",
        "given_name": "Kian Tiong",
        "title": "Chief Risk Officer",
        "centre": "risk_evaluator",
        "bucket": "other",
        "role_status": "inferred",
        "inference_reason": "The saved profile card names him as CRO and marks the card inferred false, but the card has no source URL.",
        "budget": "not_verified",
        "why": "Possible risk reviewer. Do not state the remit as fact, and do not draft from this card, until a DBS page is opened.",
    },
    {
        "id": "p_eugene_dr_platform",
        "name": None,
        "name_status": "not_found",
        "title": "Head of Platform Engineering (predicted role)",
        "bucket": "direct_report",
        "reports_to": "p_eugene",
        "report_status": "predicted",
        "report_reason": "A CIO who runs central technology and data platforms usually has a platform engineering head reporting in. DBS has not published the name or the line.",
    },
    {
        "id": "p_eugene_dr_appdev",
        "name": None,
        "name_status": "not_found",
        "title": "Head of Application Development (predicted role)",
        "bucket": "direct_report",
        "reports_to": "p_eugene",
        "report_status": "predicted",
        "report_reason": "Typical CIO direct report in a bank. Not published by DBS. Confirm from a DBS job post or talk that names the reporting line.",
    },
]

CANDIDATES = [
    {
        "id": "sig_memo",
        "kind": "initiative",
        "company_name": "DBS",
        "claim": CLAIMS[1]["claim"],
        "quote": CLAIMS[1]["quote"],
        "url": CLAIMS[1]["url"],
        "event_date": "2026-08-19",
        "date_checked": "2026-12-02",
        "workflow": "drafting corporate credit memos",
        "likely_owner_id": "p_derrick",
        "fact_id": "c_memo",
    },
    {
        "id": "sig_stripe",
        "kind": "initiative",
        "company_name": "DBS",
        "claim": CLAIMS[0]["claim"],
        "quote": CLAIMS[0]["quote"],
        "url": CLAIMS[0]["url"],
        "event_date": "2026-08-27",
        "date_checked": "2026-12-02",
        "workflow": "agentic payment capabilities",
        "likely_owner_id": "p_eugene",
        "fact_id": "c_stripe",
    },
    {
        "id": "sig_careers",
        "kind": "job_posting",
        "company_name": "DBS",
        "claim": "Gain exposure to modern engineering practices that enhance delivery quality, speed, resiliency, and developer productivity.",
        "quote": "Gain exposure to modern engineering practices that enhance delivery quality, speed, resiliency, and developer productivity.",
        "url": "https://www.dbs.com/iwov-resources/images/careers/2027-map-list-technology.xlsx",
        "event_date": "2026-11-19",
        "date_checked": "2026-12-02",
        "role_title": "",
    },
    {
        "id": "sig_index",
        "kind": "initiative",
        "company_name": "DBS",
        "claim": "DBS and Kinexys by J.P. Morgan launch industry-first 24/7 interoperability solution for cross border tokenised deposit transfers",
        "quote": "DBS and Kinexys by J.P. Morgan launch industry-first 24/7 interoperability solution for cross border tokenised deposit transfers",
        "url": "https://dbs.com/newsroom",
        "event_date": "2026-11-16",
        "date_checked": "2026-12-02",
        "workflow": "tokenised deposit transfers",
    },
    {
        "id": "sig_eugene_start",
        "kind": "timing_trigger",
        "company_name": "DBS",
        "person_name": "Eugene Huang",
        "title": "Chief Information Officer",
        "claim": CLAIMS[4]["claim"],
        "quote": CLAIMS[4]["quote"],
        "url": CLAIMS[4]["url"],
        "event_date": "2024-05-01",
        "effective_start": "2024-05-01",
        "date_checked": "2026-12-02",
        "likely_owner_id": "p_eugene",
    },
]

HYPOTHESES = [
    {
        "id": "h_derrick",
        "executive_id": "p_derrick",
        "ownership": "confirmed",
        "remit_fact_id": "c_derrick",
        "priority": "Operations and Transformation & Data, including published agentic work for corporate bankers.",
        "team_evidence_ids": [],
        "verify_next": "Open a Group Technology job posting, engineering talk, or technical post that names who builds the credit memo tool or the Stripe agentic work. The banker rollout is not that engineering layer.",
        "statement": "Derrick Goh's remit is confirmed. DBS has published the credit memo rollout and the Stripe MOU. No job posting, engineering talk, or technical blog in this packet shows the team doing the build.",
    }
]

FICTIONAL_CRM = {
    "label": "Mock fixture",
    "note": "Fictional CRM from the DBS demo. Not a verified warm path and not an inbox export.",
    "account_ae": "Crystal Lim (demo)",
    "relationships": [
        {"name": "Jamie Lin (demo)", "role": "Platform engineering lead", "status": "replied"},
        {"name": "Morgan Teo (demo)", "role": "Payments test lead", "status": "replied"},
    ],
    "used_as_warm_path": False,
}

STARTER_RULES = [
    {"id": "r_sourced", "text": "Every claim in a draft must map to a sourced fact id.", "kind": "hard", "enabled": True, "origin": "starter"},
    {"id": "r_numbers", "text": "Do not include unverified numbers.", "kind": "hard", "enabled": True, "origin": "starter"},
    {"id": "r_security", "text": "Do not lead with security or regulation.", "kind": "soft", "enabled": True, "origin": "starter"},
    {"id": "r_workflow", "text": "For engineering owners and transformation champions, propose a concrete workflow or pilot when appropriate for the touch.", "kind": "soft", "enabled": True, "origin": "starter"},
    {"id": "r_sponsor", "text": "For executive sponsors at every fit level, follow the event starter with a business outcome and ask about priorities.", "kind": "soft", "enabled": True, "origin": "starter"},
]

CASE_LINE = "EBANX had Devin deliver a payment provider integration scoped at six weeks in about 12 hours."
SCOPE_LINE = "That was one EBANX project, and it is not a result for DBS."
LONG_QUESTION = "Which operational changes would you prioritise first if your engineers had more capacity across operations and transformation this year?"
SHORT_QUESTION = "Where would extra engineering capacity help operations and transformation most?"
DERRICK_MIDDLE = "If that work is taking time from roadmap work, Devin could help free up engineering capacity."
EUGENE_MIDDLE = "If the platform teams you run take that work, Devin could take one ticket for review."


def catalog():
    data = yaml.safe_load((ROOT / "knowledge" / "devin-examples.yml").read_text(encoding="utf-8"))
    return data["examples"]


def _email(given, lead, middle, question):
    proof = f"{CASE_LINE} {SCOPE_LINE}"
    return "\n".join((f"Hi {given},", "", f"I see that {lead}", "", middle, "", proof, "", question, "", "Best,"))


def _linkedin(given, lead, question):
    return f"Hi {given}, I see that {lead} {CASE_LINE} {question}"


def _draft(draft_id, *, recipient, channel, kind, subject, text, fact_ids, signal_id, line, step=None, use_cases=None, context=None, include_case=True):
    row = {
        "id": draft_id,
        "recipient_id": recipient,
        "channel": channel,
        "kind": kind,
        "subject": subject,
        "text": text,
        "fact_ids": fact_ids,
        "signal_id": signal_id,
        "personalised_line": line,
        "include_case_study": include_case,
    }
    if step:
        row["step"] = step
    if use_cases:
        row["use_cases"] = use_cases
    if context:
        row["context"] = context
    return row


def _check_drafts(drafts, claims, signals, rules, preferences=None):
    issues = []
    examples = catalog()
    for draft in drafts:
        issues.extend(
            f"{draft['id']}: {item}"
            for item in lint_draft(
                draft,
                facts=claims,
                signals=signals,
                people=PEOPLE,
                rules=rules,
                catalog=examples,
                account=ACCOUNT,
                use_cases=["integration", "software delivery"],
                context="payment agentic",
                preferences=preferences,
            )
        )
    issues.extend(lint_swap(drafts))
    issues.extend(lint_followups(drafts, examples))
    return issues


def leader_fixture():
    """Not DBS. Shows the leader decay (full 60 days, half every 30, zero after 180) using the effective start."""
    account = {"name": "Northwind Fixture Bank", "domain": "northwind.example", "legal_name": "Northwind Fixture Bank"}
    reference = "2026-12-02"
    initiative = {
        "id": "fix_init",
        "kind": "initiative",
        "company_name": "Northwind Fixture Bank",
        "claim": "Northwind Fixture Bank said its platform team is migrating legacy services.",
        "quote": "Northwind Fixture Bank said its platform team is migrating legacy services.",
        "url": "https://example.com/northwind-fixture-migration",
        "event_date": "2026-11-12",
        "date_checked": reference,
        "workflow": "legacy service migration",
        "likely_owner_id": "p_fixture_cio",
    }
    announcement_only = {
        "id": "fix_announce",
        "kind": "timing_trigger",
        "company_name": "Northwind Fixture Bank",
        "person_name": "A. Fixture",
        "title": "Chief Information Officer",
        "claim": "Northwind Fixture Bank named A. Fixture chief information officer, effective 1 September 2026. The announcement was 20 November 2026.",
        "quote": "Northwind Fixture Bank named A. Fixture chief information officer, effective 1 September 2026.",
        "url": "https://example.com/northwind-fixture-cio",
        "event_date": "2026-11-20",
        "effective_start": "2026-09-01",
        "date_checked": reference,
        "likely_owner_id": "p_fixture_cio",
    }
    fresh = {
        **announcement_only,
        "id": "fix_fresh",
        "event_date": "2026-11-01",
        "effective_start": "2026-11-10",
        "claim": "Northwind Fixture Bank's chief information officer started on 10 November 2026.",
        "quote": "Northwind Fixture Bank's chief information officer started on 10 November 2026.",
        "url": "https://example.com/northwind-fixture-cio-start",
    }
    unconnected = {**fresh, "id": "fix_unconnected", "likely_owner_id": "p_other", "url": "https://example.com/northwind-fixture-cio-unconnected"}
    ciso = {
        **fresh,
        "id": "fix_ciso",
        "title": "Chief Information Security Officer",
        "person_name": "B. Fixture",
        "likely_owner_id": "p_fixture_cio",
        "url": "https://example.com/northwind-fixture-ciso",
        "claim": "Northwind Fixture Bank's chief information security officer started on 10 November 2026.",
        "quote": "Northwind Fixture Bank's chief information security officer started on 10 November 2026.",
    }
    signals = qualify_all([initiative, announcement_only, fresh, unconnected, ciso], account, reference=reference)
    by_id = {row["id"]: row for row in signals}
    return {
        "label": "FIXTURE — not DBS. Invented so the leader decay can be tested. DBS has no CTO, CIO, or CISO start inside 180 days.",
        "announcement_loses_to_effective_start": by_id["fix_announce"],
        "connected_trigger": by_id["fix_fresh"],
        "unconnected_trigger": by_id["fix_unconnected"],
        "ciso_trigger": by_id["fix_ciso"],
    }


def media_items():
    quote = "Singapore, 27 Jul 2026 - DBS today announced the next evolution of its AI-enabled virtual assistants, DBS Joy for corporate customers and DBS digibot for individual customers."
    return [
        {
            "id": "media_joy",
            "kind": "company_announcement",
            "source_checked": True,
            "transcript_access": "none",
            "show_notes": quote,
            "takeaways": [
                "DBS announced the next evolution of DBS Joy and DBS digibot on 27 Jul 2026.",
                "Joy is described for corporate customers and digibot for individual customers.",
                "The accessible text is the company announcement, not a recording.",
            ],
            "quotes": [],
            "limitation": "No transcript, captions, or audio was accessible. Takeaways use the announcement text only. No timestamps.",
            "candidate": {
                "id": "media_joy",
                "kind": "initiative",
                "company_name": "DBS",
                "claim": "DBS announced the next evolution of its AI-enabled virtual assistants, DBS Joy and DBS digibot.",
                "quote": quote,
                "url": "https://www.dbs.com/newsroom/DBS_Gen_AI_enabled_virtual_assistants_reach_10_million_customers_and_go_agentic",
                "event_date": "2026-07-27",
                "date_checked": "2026-12-02",
                "workflow": "customer virtual assistants",
            },
        },
        {
            "id": "media_x",
            "kind": "x_post",
            "source_checked": False,
            "gap": "X posts by or about DBS were not checked. No X access was available in this dry run.",
        },
    ]


def _record(claims):
    return {
        "schema_version": 1,
        "account": ACCOUNT,
        "claims": claims,
        "people": PEOPLE,
        "hypotheses": HYPOTHESES,
        "fictional_crm": FICTIONAL_CRM,
    }


def run_dry_run():
    """Execute the labelled dry run and return the report. Does not write files."""
    preferences = fresh_preferences()
    rules = [dict(row) for row in STARTER_RULES]
    claims = [dict(row) for row in CLAIMS]
    preferences, rules, claims, depth_feedback = apply_feedback(
        preferences, rules, claims,
        {"id": "fb_depth", "kind": "preference", "text": "Give me the short version.", "set": {"depth": "tldr"}},
    )
    memo_only = qualify_all([row for row in CANDIDATES if row["id"] != "sig_stripe"], ACCOUNT, reference=REFERENCE)
    stripe_set = qualify_all(CANDIDATES, ACCOUNT, reference=REFERENCE)
    by_id = {row["id"]: row for row in stripe_set}
    lead_before = select_lead(memo_only)
    lead_after = select_lead(stripe_set)
    memo_lead = "DBS rolled out an agentic credit memo tool to about 1,500 employees."
    stripe_lead = "DBS and Stripe are exploring agentic AI capabilities for customers."
    line_memo = f"I see that {memo_lead}"
    line_stripe = f"I see that {stripe_lead}"
    draft_v1 = _draft(
        "d_v1", recipient="p_derrick", channel="email", kind="first_email",
        subject="Credit memos at DBS",
        text=_email("Derrick", memo_lead, DERRICK_MIDDLE, LONG_QUESTION),
        fact_ids=["c_memo", "c_derrick", "c_ebanx"], signal_id="sig_memo", line=line_memo,
    )
    draft_v2 = _draft(
        "d_v2", recipient="p_derrick", channel="email", kind="first_email",
        subject="Engineering capacity at DBS",
        text=_email("Derrick", stripe_lead, DERRICK_MIDDLE, LONG_QUESTION),
        fact_ids=["c_stripe", "c_derrick", "c_ebanx"], signal_id="sig_stripe", line=line_stripe,
    )
    issues_v1 = _check_drafts([draft_v1], claims, memo_only, rules, preferences)
    issues_v2 = _check_drafts([draft_v2], claims, stripe_set, rules, preferences)
    preferences, rules, claims, one_off = apply_feedback(
        preferences, rules, claims,
        {"id": "fb_once", "kind": "one_off", "text": "Shorter question in this one copy only."},
    )
    revision_before_rule = preferences["revision"]
    preferences, rules, claims, pref = apply_feedback(
        preferences, rules, claims,
        {
            "id": "fb_words",
            "kind": "preference",
            "text": "Keep my emails under 80 words.",
            "rule": "first emails under 80 words",
        },
    )
    draft_v3 = _draft(
        "d_v3", recipient="p_derrick", channel="email", kind="first_email",
        subject="Engineering capacity at DBS",
        text=_email("Derrick", stripe_lead, DERRICK_MIDDLE, SHORT_QUESTION),
        fact_ids=["c_stripe", "c_derrick", "c_ebanx"], signal_id="sig_stripe", line=line_stripe,
    )
    linkedin = _draft(
        "d_li", recipient="p_derrick", channel="linkedin", kind="linkedin_note",
        subject="", text=_linkedin("Derrick", stripe_lead, "Where would extra capacity help most?"),
        fact_ids=["c_stripe", "c_ebanx"], signal_id="sig_stripe", line=line_stripe,
    )
    eugene = _draft(
        "d_eugene", recipient="p_eugene", channel="email", kind="first_email",
        subject="Platform review at DBS",
        text=_email("Eugene", stripe_lead, EUGENE_MIDDLE, "Which platform change would you want reviewed first?"),
        fact_ids=["c_stripe", "c_eugene", "c_ebanx"], signal_id="sig_stripe", line=line_stripe,
    )
    eugene_li = _draft(
        "d_eugene_li", recipient="p_eugene", channel="linkedin", kind="linkedin_note",
        subject="", text=_linkedin("Eugene", stripe_lead, "Which platform change would you want reviewed first?"),
        fact_ids=["c_stripe", "c_ebanx"], signal_id="sig_stripe", line=line_stripe,
    )
    day3 = _draft(
        "d_day3", recipient="p_derrick", channel="email", kind="follow_up", step="day3",
        subject="Engineering capacity at DBS",
        text="\n".join((
            "Hi Derrick,", "",
            "Itaú (https://devin.ai/customers/itau) reports a 6x faster .NET to Java migration of 59 services with Devin.",
            "",
            "If payment integration work is competing with roadmap work, Devin could help free up engineering time.",
            "",
            "Would you be free for 15 minutes this week to compare approaches?",
            "", "Best,",
        )),
        fact_ids=["c_itau", "c_stripe"], signal_id="sig_stripe", line="",
        use_cases=["migration"], context=".NET Java legacy migration",
    )
    day7 = _draft(
        "d_day7", recipient="p_derrick", channel="email", kind="follow_up", step="day7",
        subject="Engineering capacity at DBS",
        text="Hi Derrick,\n\nIs the agentic work with Stripe a priority this year, or should I leave it here?\n\nBest,",
        fact_ids=["c_stripe"], signal_id="sig_stripe", line="", include_case=False,
    )
    final_drafts = [draft_v3, linkedin, eugene, eugene_li, day3, day7]
    issues_final = _check_drafts(final_drafts, claims, stripe_set, rules, preferences)
    bad = _draft(
        "d_bad", recipient="p_derrick", channel="email", kind="first_email",
        subject="Segment income at DBS",
        text=_email("Derrick", "Singapore and Hong Kong delivered total income of SGD 14.7 billion.", DERRICK_MIDDLE, SHORT_QUESTION),
        fact_ids=["c_segment", "c_ebanx"], signal_id="sig_stripe", line="I see that Singapore and Hong Kong delivered total income of SGD 14.7 billion.",
    )
    preferences, rules, claims, correction = apply_feedback(
        preferences, rules, claims,
        {
            "id": "fb_segment",
            "kind": "research_correction",
            "fact_id": "c_segment",
            "text": "Stop using that figure. It is a Singapore and Hong Kong segment, not group revenue.",
            "proposed_claim": "DBS group revenue is a different figure from the Singapore and Hong Kong segment.",
            "source_verified": False,
        },
    )
    issues_bad = _check_drafts([bad], claims, stripe_set, rules, preferences)
    promoted = [row for row in claims if row["id"].startswith("fb_segment")]
    record_issues = lint_record(_record(claims), stripe_set)
    items = media_items()
    first_scan = scan_media(items, ACCOUNT, reference=REFERENCE, delivered_ids=[])
    delivered = mark_delivered([], first_scan)
    second_scan = scan_media(items, ACCOUNT, reference=REFERENCE, delivered_ids=delivered)
    track_settings = {
        "asked": True,
        "industry": "financial services",
        "product_category": "AI software engineering",
        "signal_definition": "A public, dated engineering workflow Devin could take: migration, test, review, or integration work. A job change alone is not buying intent.",
        "roles": ["CIO", "COO", "transformation", "platform engineering"],
        "competitors": ["OCBC", "UOB"],
        "list_source": "sample",
        "list_gap": "No live connection to the app's tracked-account file. The scan uses the labelled sample list.",
    }
    chosen = match_case(
        catalog(), industry="finance", subsector="banking",
        use_cases=["integration", "software delivery"], context="payment agentic",
        account_names=["DBS", "dbs.com"], include=preferences["include_case_studies"],
    )
    return {
        "label": "DRY RUN. Not installed in Grok Bot. No message was sent.",
        "reference_date": REFERENCE.isoformat(),
        "preferences": preferences,
        "rules": rules,
        "claims": claims,
        "signals": stripe_set,
        "accepted": [row for row in stripe_set if row["status"] == "accepted"],
        "rejected": [row for row in stripe_set if row["status"] == "rejected"],
        "lead_before": None if lead_before is None else lead_before["id"],
        "lead_after": None if lead_after is None else lead_after["id"],
        "draft_v1": draft_v1,
        "draft_v2": draft_v2,
        "draft_v3": draft_v3,
        "linkedin": linkedin,
        "eugene": eugene,
        "final_drafts": final_drafts,
        "issues_v1": issues_v1,
        "issues_v2": issues_v2,
        "issues_final": issues_final,
        "issues_bad": issues_bad,
        "one_off": one_off,
        "revision_before_rule": revision_before_rule,
        "preference_feedback": pref,
        "depth_feedback": depth_feedback,
        "correction": correction,
        "promoted_claims": promoted,
        "record_issues": record_issues,
        "warm": warm_recommendation(ACCOUNT),
        "case": None if chosen is None else {"name": chosen["name"], "url": chosen["url"], "result": chosen["result"]},
        "words": {"v1": len(draft_v1["text"].split()), "v2": len(draft_v2["text"].split()), "v3": len(draft_v3["text"].split())},
        "leader_fixture": leader_fixture(),
        "media_first": first_scan,
        "media_second": second_scan,
        "delivered_after_first": delivered,
        "track_settings": track_settings,
        "signal_lookup": by_id,
    }


def _yaml(path, payload):
    path.write_text(yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8")


def write_examples(report, destination=None):
    destination = Path(destination or ROOT / "examples" / "dry-run")
    workspace = destination / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    _yaml(workspace / "preferences.yml", report["preferences"])
    _yaml(workspace / "rules.yml", {"rules": report["rules"]})
    _yaml(workspace / "dbs-account.yml", _record(report["claims"]))
    _yaml(workspace / "signals.yml", {"signals": report["signals"]})
    _yaml(workspace / "track-settings.yml", report["track_settings"])
    _yaml(workspace / "track-state.yml", {"delivered_ids": report["delivered_after_first"], "note": "Marked after the first roundup included the item. The second scan reads this file."})
    (destination / "01-signals.md").write_text(_signals_md(report), encoding="utf-8")
    (destination / "02-drafts.md").write_text(_drafts_md(report), encoding="utf-8")
    (destination / "03-preference-and-correction.md").write_text(_prefs_md(report), encoding="utf-8")
    (destination / "04-media-scans.md").write_text(_media_md(report), encoding="utf-8")
    (destination / "05-new-leader-fixture.md").write_text(_leader_md(report), encoding="utf-8")
    (destination / "06-crack-account.md").write_text(_crack_md(report), encoding="utf-8")
    (destination / "README.md").write_text(_readme(report), encoding="utf-8")
    return destination


def _signals_md(report):
    lines = [
        "# DRY RUN — signals",
        "",
        "This file is a saved dry-run output. It is not a live Grok Bot run.",
        "",
        f"Research date: {report['reference_date']}.",
        "",
        "## Accepted",
        "",
    ]
    for row in report["accepted"]:
        lines += [
            f"### {row['id']}",
            "",
            f"- Status: accepted. Type: {row.get('signal_type')}. Can lead: {row.get('can_lead')}.",
            f"- Claim: {row.get('claim')}",
            f"- Source: {row.get('url')}",
            f"- Event date: {row.get('event_date')}. Checked: {row.get('date_checked')}. Expires: {row.get('expires_on')}. Recheck: {row.get('recheck_date')}.",
            f"- Workflow: {row.get('workflow') or 'n/a'}.",
            "",
        ]
    lines.append("## Rejected")
    lines.append("")
    for row in report["rejected"]:
        lines += [
            f"### {row['id']}",
            "",
            f"- Reason: {row.get('reject_reason')}",
            f"- Source: {row.get('url')}",
            f"- Event date: {row.get('event_date')}. Age basis: {row.get('age_basis') or 'event date'}. Age: {row.get('age_days')}.",
            "",
        ]
    lines += [
        "## What changed the outreach",
        "",
        f"With the credit memo only, the lead was `{report['lead_before']}`.",
        f"After the Stripe MOU was added, the lead was `{report['lead_after']}` because 2026-08-27 is newer than 2026-08-19.",
        "The opener's first sentence changes in `02-drafts.md`.",
        "",
    ]
    return "\n".join(lines)


def _drafts_md(report):
    v1, v2, v3 = report["draft_v1"], report["draft_v2"], report["draft_v3"]
    linkedin = report["linkedin"]
    lines = [
        "# DRY RUN — drafts",
        "",
        "Dry run. Nothing was sent. DBS citations are the saved DBS demo (snippet). Customer proof was fetched live from devin.ai/customers on 2026-12-03.",
        "",
        f"Case match for the payment / integration workflow: {report['case']['name']} — {report['case']['url']}. Figure used (matches the contact's integration work, from the live page): {CASE_LINE}",
        "",
        f"## Before the newer signal ({report['words']['v1']} words, 60 to 90)",
        "",
        "Lead fact `c_memo`.",
        "",
        "```",
        v1["text"],
        "```",
        "",
        f"## After the Stripe signal ({report['words']['v2']} words, 60 to 90)",
        "",
        "Lead fact `c_stripe`. The first sentence now follows the newer source.",
        "",
        "```",
        v2["text"],
        "```",
        "",
        f"## Fresh run after the saved word cap ({report['words']['v3']} words)",
        "",
        "The preference file was reloaded. Tone, case studies, and TL;DR depth were still set. The cap is 79 because the rep said under 80.",
        "",
        "```",
        v3["text"],
        "```",
        "",
        "## LinkedIn note for Derrick Goh",
        "",
        "```",
        linkedin["text"],
        "```",
        "",
        f"Characters: {len(linkedin['text'])}.",
        "",
        "## Sources behind the final email and LinkedIn note",
        "",
        "| Claim in the copy | Fact | Source | Date |",
        "| --- | --- | --- | --- |",
        "| DBS and Stripe are exploring agentic AI capabilities for customers | c_stripe | https://www.dbs.com/newsroom/DBS_and_Stripe_partner_to_accelerate_the_digital_and_AI_powered_economy_in_Asia | 2026-08-27 |",
        "| Derrick oversees operations and transformation (the capacity question, not a new fact) | c_derrick | https://imagine.ai/research/dbs | date not on the profile excerpt |",
        "| EBANX had Devin deliver a payment provider integration scoped at six weeks in about 12 hours | c_ebanx (fetched) | https://devin.ai/customers/ebanx | live fetch 2026-12-03; picked over the 92% PR figure because Derrick's signal is payment integration work |",
        "",
        "The exact calendar date stays in the table. It is not in the email or the note.",
        "",
        "Eugene Huang's note asks about a platform change. It is not Derrick's email with the name swapped.",
        "",
        "Lint on the credit-memo draft: " + ("pass" if not report["issues_v1"] else "; ".join(report["issues_v1"])),
        "Lint on the Stripe draft before the new cap: " + ("pass" if not report["issues_v2"] else "; ".join(report["issues_v2"])),
        "Lint on the final set: " + ("pass" if not report["issues_final"] else "; ".join(report["issues_final"])),
        "",
    ]
    return "\n".join(lines)


def _prefs_md(report):
    prefs = report["preferences"]
    return "\n".join([
        "# DRY RUN — preference and correction",
        "",
        "A fresh run reads the saved preference file. It does not remember the chat.",
        "",
        f"- Depth saved from the upfront question: `{prefs['depth']}`.",
        f"- Tone still `{prefs['tone']}`. Case studies still `{prefs['include_case_studies']}`.",
        f"- Revision before the word rule: {report['revision_before_rule']}. Revision after it: {prefs['revision']}.",
        f"- One-off edit applied: {report['one_off']['applied']}. {report['one_off']['note']}",
        f"- Word rule executable: {report['preference_feedback'].get('executable')}. Stored rule: `first emails under 80 words` (cap 79).",
        f"- Final email words: {report['words']['v3']}. Previous email words: {report['words']['v2']}.",
        "",
        "## Outdated segment figure",
        "",
        report["correction"]["note"],
        f"Promoted claims from that comment: {len(report['promoted_claims'])}.",
        "A draft that still uses the 14.7 billion sentence fails: " + "; ".join(report["issues_bad"]),
        "",
        "The comment is stored on the claim. It is not a new fact.",
        "",
    ])


def _media_md(report):
    first, second = report["media_first"], report["media_second"]
    joy = first["fresh"][0]
    lines = [
        "# DRY RUN — two media scans",
        "",
        "Same inputs both times. Sample tracked list, not the app's live list.",
        "",
        f"List gap: {report['track_settings']['list_gap']}",
        "",
        "## Scan 1",
        "",
        f"Delivered `{joy['id']}`." if not joy.get("rejected") else f"Rejected `{joy['id']}`: {joy.get('rejected')}",
        "",
        "Takeaways, from the announcement text only:",
        "",
    ]
    for item in joy["takeaways"]:
        lines.append(f"- {item}")
    lines += [
        "",
        f"Limitation: {joy['limitation']}",
        "",
        "Quotes with timestamps: none.",
        "",
        "Gaps:",
        "",
    ]
    for gap in first["gaps"]:
        lines.append(f"- {gap['id']}: {gap['gap']}")
    lines += [
        "",
        "## Scan 2",
        "",
        f"Duplicates skipped: {', '.join(second['duplicates']) or 'none'}.",
        f"New delivered items: {sum(1 for row in second['fresh'] if not row.get('rejected'))}.",
        "",
        "Gaps still open:",
        "",
    ]
    for gap in second["gaps"]:
        lines.append(f"- {gap['id']}: {gap['gap']}")
    lines += [
        "",
        "This scan does not say there was no news. X was not checked.",
        "",
    ]
    return "\n".join(lines)


def _leader_md(report):
    fix = report["leader_fixture"]
    announce = fix["announcement_loses_to_effective_start"]
    connected = fix["connected_trigger"]
    loose = fix["unconnected_trigger"]
    ciso = fix["ciso_trigger"]
    return "\n".join([
        "# DRY RUN — new leader rule, fixture only",
        "",
        fix["label"],
        "",
        "DBS: Eugene Huang's CIO start is May 2024. On 2026-12-03 that is past the 180-day decay, so `sig_eugene_start` is rejected. It is not a timing trigger and it is not buying intent.",
        "",
        "Decay: full weight for 60 days from the effective start, then half weight every 30 days (0.5, 0.25, 0.125, 0.0625), zero after 180.",
        "",
        "## Announcement date is newer than the start",
        "",
        f"- Status: {announce['status']}. Weight: {announce.get('weight')}.",
        f"- Note: {announce.get('note') or announce.get('reject_reason')}",
        f"- Age basis: {announce.get('age_basis')}. Age: {announce.get('age_days')} days.",
        "",
        "The announcement was 2026-11-20. The effective start was 2026-09-01. The start date is the one that counts, so the weight is 0.25, not 1.",
        "",
        "## Start inside 60 days, with an engineering initiative",
        "",
        f"- Status: {connected['status']}. Can lead: {connected['can_lead']}. Rank boost: {connected['rank_boost']}.",
        f"- Buying intent: {connected['buying_intent']}. Budget: {connected.get('budget')}.",
        f"- {connected.get('connection')}",
        "",
        "## Start inside 60 days, no engineering initiative",
        "",
        f"- Status: {loose['status']}. Can lead: {loose['can_lead']}. Rank boost: {loose['rank_boost']}.",
        f"- Buying intent: {loose['buying_intent']}.",
        "- The trigger is recorded. It does not outrank a real initiative, and it does not imply a budget.",
        "",
        "## CISO inside the window",
        "",
        f"- Status: {ciso['status']}. Weight: {ciso.get('weight')}. Can lead: {ciso['can_lead']}.",
        "- A new CISO is a timing trigger like a new CTO or CIO (Brie, 3 Dec). Security itself still never opens a draft, and budget is never inferred.",
        "",
    ])


def _crack_md(report):
    warm = report["warm"]
    return "\n".join([
        "# DRY RUN — crack account",
        "",
        "One pass over the same record. Views below use that record. Nothing was sent.",
        "",
        "## TL;DR",
        "",
        "DBS builds and runs its own data and AI platforms, including ADA and DBS-GPT, and has published two current engineering-relevant initiatives: an agentic credit memo tool (2026-08-19) and a Stripe MOU on agentic AI for customers (2026-08-27). Both URLs are in `01-signals.md`.",
        "",
        "What we don't know: who on the engineering team builds that work, weekly AI usage, the model providers behind DBS-GPT, and whether the credit memo tool has hit its time-saving goal. The SGD 14.7 billion sentence is a geographic segment and is excluded.",
        "",
        "## Hypothesis",
        "",
        HYPOTHESES[0]["statement"],
        "",
        f"Verify next: {HYPOTHESES[0]['verify_next']}",
        "",
        "## Contact list (Brie picks who to email)",
        "",
        "Budget owners first, then champions, then each one's likely direct reports. Nothing is auto-picked.",
        "",
        "- Budget owner: Eugene Huang, CIO. Confirmed platform remit. Budget not verified. May 2024 start is not a timing trigger.",
        "- Champion: Nimish Panchmatia, Chief Data and Transformation Officer. Reporting line inferred. Direct reports not published (verify next step recorded).",
        "- Direct report of Eugene Huang (predicted): Head of Platform Engineering, name not found.",
        "- Direct report of Eugene Huang (predicted): Head of Application Development, name not found.",
        "- Other: Derrick Goh, Group COO. Confirmed remit over Operations and Transformation & Data. Not a budget owner by Brie's definition.",
        "- Other: Soh Kian Tiong, CRO. Card has no source URL, so the remit stays inferred.",
        "",
        "In this dry run Brie picked Derrick Goh and Eugene Huang (labelled fixture choice).",
        "",
        "## Next move",
        "",
        f"{warm['next']}: {warm['detail']}",
        "",
        "Fictional CRM (Mock fixture): Jamie Lin (demo) and Morgan Teo (demo) are demo notes. They are not an approved introduction.",
        "",
        "Best next move: review the full sequence for the contacts you picked. On the first account, choose: approve each email before it sends, or send automatically. LinkedIn stays copy-and-paste. Tell me what to change.",
        "",
        "## Views of the same research",
        "",
        "- AE: Eugene is the budget owner by title; Derrick owns the operations outcome. The ask is where engineering capacity should go. No warm path.",
        "- SDR: the packet is the Stripe source, the COO remit, and the EBANX proof with its scope. Do not add the segment figure or the careers boilerplate.",
        "- ABM: the account story is agentic work in the corporate bank plus a payments MOU. The missing layer is the engineering team.",
        "",
        f"Record lint: {'pass' if not report['record_issues'] else '; '.join(report['record_issues'])}",
        "",
    ])


def _readme(report):
    return "\n".join([
        "# DBS dry run",
        "",
        report["label"],
        "",
        "Produced by `python -m lint` from `grok-bot/`. The inputs are the sanitised DBS record and the fixture leader. The checks are the lint tests.",
        "",
        "- `01-signals.md` — one accepted initiative and the rejected items, including the stale CIO start.",
        "- `02-drafts.md` — the Stripe source changing the opener, then the sources under the final email and LinkedIn note.",
        "- `03-preference-and-correction.md` — the under-80 rule on a fresh run, and the segment figure kept out.",
        "- `04-media-scans.md` — the same items twice, no duplicate delivery, X left as a gap.",
        "- `05-new-leader-fixture.md` — the leader decay (60 full, half every 30, zero after 180), because DBS has no qualifying start.",
        "- `06-crack-account.md` — the one-pass recommendation. Cold only because the warm path was checked and none was found.",
        "- `07-sequence-send-gate.md` — send mode not chosen, lint fail blocks a send, manual approval, LinkedIn copy-only, Tracked Account, due steps, wrong-person reply (fixture ids, nothing sent).",
        "- `08-run-log-sample.md` — a rendered run log with the replay snapshot (fixture).",
        "- `workspace/` — the preference, rule, account, signal, and dedupe files a later run would read.",
        "",
        "Verified live on 2026-12-03: the EBANX and Itaú customer pages. Not verified here: the DBS pages (snippets from the saved demo), a transcript, or an X search.",
        "",
    ])


def main():
    report = run_dry_run()
    if report["issues_v1"] or report["issues_v2"] or report["issues_final"] or report["record_issues"]:
        raise SystemExit(
            "Dry run failed lint:\n"
            + "\n".join(report["issues_v1"] + report["issues_v2"] + report["issues_final"] + report["record_issues"])
        )
    path = write_examples(report)
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
