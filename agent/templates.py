"""Deterministic outreach-template picker from config/outreach-templates.yml.

Sourced from outreach-templates.md (28 Nov 2026 SGT). The picker is RULES:
route class, ICP strength, channel, step day, and evidence quality decide the
template; no model judgement is involved. When two templates could apply the
more specific one wins: champion over generic warm intro, PVP over generic
offer, referral last-touch over a better-offer email.
"""
from .config import ROOT, load_yaml

PVP_SIGNALS = {"named_migration", "legacy_stack_hiring", "dependency_maintenance", "regulator_pressure"}


def load_templates(*, root=ROOT):
    data = load_yaml("config/outreach-templates.yml") if root is ROOT else None
    if data is None:
        import yaml
        data = yaml.safe_load((root / "config" / "outreach-templates.yml").read_text(encoding="utf-8"))
    if not isinstance(data, dict) or len(data.get("templates") or []) != 12:
        raise ValueError("config/outreach-templates.yml must define the 12 templates")
    return data


def template_word_limits(data=None):
    """Per-template word limits keyed by id; LinkedIn notes also have a character cap."""
    data = data or load_templates()
    limits = {}
    for row in data["templates"]:
        entry = {}
        if row.get("max_words"):
            entry["max_words"] = row["max_words"]
        if row.get("connect_max_chars"):
            entry["connect_max_chars"] = row["connect_max_chars"]
        if row.get("connector_note_max_words"):
            entry["connector_note_max_words"] = row["connector_note_max_words"]
        limits[row["id"]] = entry
    return limits


def pvp_quality(signal):
    """The swap-the-name test, per Jordan Crawford: evidence about THIS company only.

    A named migration, a filing or regulator line, or a specific legacy stack in a
    job post counts; 'they are hiring engineers' does not.
    """
    return signal in PVP_SIGNALS


def pick_template(
    *, route_class, icp, channel, day, pvp=False, role_predicted=False,
    wrong_person=False, champion=False, second_angle=False,
):
    """One template id for a touch.

    route_class: large_path_found | large_no_path | small | mid. icp: strong | mid | weak.
    channel: email | linkedin | whatsapp. day: 0, 3 or 7 (the configured sequence days).
    """
    if route_class not in ("large_path_found", "large_no_path", "small", "mid"):
        raise ValueError("Unknown route class for template picking")
    if icp not in ("strong", "mid", "weak"):
        raise ValueError("Unknown ICP strength for template picking")
    if wrong_person or (day == 7 and role_predicted and channel == "email"):
        return "T06_last_touch_referral"
    if day == 0:
        if route_class == "large_path_found":
            if champion and channel == "email":
                return "T11_champion_moved"
            return "T10_warm_intro_ask"
        if channel == "linkedin":
            return "T08_linkedin_pvp" if pvp else "T12_linkedin_connect_signal"
        if channel == "email":
            if pvp:
                return "T07_email1_pvp"
            if icp == "strong":
                return "T05_email1_offer_test"
            return "T04_email1_poke_the_bear"
        return "T12_linkedin_connect_signal" if channel == "whatsapp" else "T01_email1_offer_signal"
    if channel == "linkedin":
        return "T08_linkedin_pvp" if pvp else "T12_linkedin_connect_signal"
    if day == 3:
        return "T02_email2_new_angle" if second_angle else "T09_email_give_first"
    return "T03_email3_better_offer"
