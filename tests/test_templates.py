"""The deterministic 12-template picker from outreach-templates.md."""
import pytest

from agent.templates import load_templates, pick_template, pvp_quality, template_word_limits


def test_config_loads_all_12_templates_with_limits():
    data = load_templates()
    ids = [row["id"] for row in data["templates"]]
    assert len(ids) == 12 and len(set(ids)) == 12
    assert data["defaults"]["email_max_words"] == 100
    assert data["defaults"]["sequence_days"] == [0, 3, 7]
    assert data["defaults"]["case_study_label"] == "example — verify before use"
    limits = template_word_limits(data)
    assert limits["T06_last_touch_referral"]["max_words"] == 80
    assert limits["T09_email_give_first"]["max_words"] == 120
    assert limits["T08_linkedin_pvp"]["connect_max_chars"] == 300


def test_pvp_quality_follows_the_swap_the_name_definition():
    assert pvp_quality("named_migration")
    assert pvp_quality("legacy_stack_hiring")
    assert pvp_quality("dependency_maintenance")
    assert pvp_quality("regulator_pressure")
    for signal in ("eng_hiring", "new_tech_eng_leader", "funding", "missing_role", "modernisation_public"):
        assert not pvp_quality(signal)


def test_warm_path_day_zero_is_the_intro_ask():
    for channel in ("email", "linkedin", "whatsapp"):
        assert pick_template(route_class="large_path_found", icp="mid", channel=channel, day=0) == "T10_warm_intro_ask"


def test_champion_path_beats_the_generic_warm_intro():
    assert pick_template(route_class="large_path_found", icp="mid", channel="email", day=0, champion=True) == "T11_champion_moved"
    # The champion template is email-only; other channels stay on the intro ask.
    assert pick_template(route_class="large_path_found", icp="mid", channel="linkedin", day=0, champion=True) == "T10_warm_intro_ask"


def test_pvp_beats_generic_offer_emails_on_direct_day_zero():
    for route in ("large_no_path", "small", "mid"):
        assert pick_template(route_class=route, icp="weak", channel="email", day=0, pvp=True) == "T07_email1_pvp"


def test_day_zero_email_without_pvp_picks_the_icp_specific_template():
    assert pick_template(route_class="small", icp="strong", channel="email", day=0) == "T05_email1_offer_test"
    assert pick_template(route_class="mid", icp="mid", channel="email", day=0) == "T04_email1_poke_the_bear"
    assert pick_template(route_class="large_no_path", icp="weak", channel="email", day=0) == "T04_email1_poke_the_bear"


def test_linkedin_follows_pvp_quality_on_every_day():
    for day in (0, 3, 7):
        assert pick_template(route_class="small", icp="mid", channel="linkedin", day=day, pvp=True) == "T08_linkedin_pvp"
        assert pick_template(route_class="small", icp="mid", channel="linkedin", day=day) == "T12_linkedin_connect_signal"


def test_day_three_prefers_a_new_angle_when_one_exists():
    assert pick_template(route_class="small", icp="mid", channel="email", day=3, second_angle=True) == "T02_email2_new_angle"
    assert pick_template(route_class="small", icp="mid", channel="email", day=3, second_angle=False) == "T09_email_give_first"


def test_day_seven_defaults_to_the_better_offer():
    assert pick_template(route_class="small", icp="strong", channel="email", day=7) == "T03_email3_better_offer"


def test_referral_last_touch_beats_better_offer_when_role_predicted_or_wrong_person():
    assert pick_template(route_class="small", icp="strong", channel="email", day=7, role_predicted=True) == "T06_last_touch_referral"
    assert pick_template(route_class="small", icp="strong", channel="email", day=3, wrong_person=True) == "T06_last_touch_referral"


def test_predicted_role_only_forces_referral_on_the_last_touch():
    assert pick_template(route_class="small", icp="mid", channel="email", day=3, role_predicted=True, second_angle=True) == "T02_email2_new_angle"
    assert pick_template(route_class="small", icp="mid", channel="email", day=7, role_predicted=True) == "T06_last_touch_referral"


def test_invalid_inputs_raise():
    with pytest.raises(ValueError):
        pick_template(route_class="unknown", icp="mid", channel="email", day=0)
    with pytest.raises(ValueError):
        pick_template(route_class="small", icp="unknown", channel="email", day=0)
