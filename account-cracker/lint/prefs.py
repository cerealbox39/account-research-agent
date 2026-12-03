"""Preference defaults and the caps the lint reads from them.

Caps live in preferences, not in constants elsewhere in the lint. The rep can
change any of them during setup or later through Apply Rep Feedback.
"""
from copy import deepcopy
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent

DEFAULT_LENGTHS = {
    "first_email_min_words": 60,
    "first_email_max_words": 90,
    "day3_max_words": 70,
    "day7_max_words": 60,
    "linkedin_message_max_words": 70,
    "connection_note_max_chars": 300,
}

# Suggested default sequence. Matches days [0, 0, 3, 7] from config/drafts.yml.
DEFAULT_SEQUENCE = [
    {"step": "day0_email", "day": 0, "channel": "email", "kind": "first_email",
     "covers": "The sourced trigger tied to this role, one recurring piece of work, matched proof (strong fit only) or a pilot task, one question."},
    {"step": "day0_linkedin", "day": 0, "channel": "linkedin", "kind": "linkedin_note",
     "covers": "Connection note: one account fact and one verified customer result when both fit. Copy-only."},
    {"step": "day3", "day": 3, "channel": "email", "kind": "follow_up",
     "covers": "Same thread. A different problem or customer from Day 0. Close by asking for 15 minutes this week."},
    {"step": "day7", "day": 7, "channel": "email", "kind": "follow_up",
     "covers": "Same thread. One short priority or referral question. No proof and no meeting ask."},
]

DEFAULT_SEND = {
    # null until the rep answers on the first researched-and-drafted account.
    "mode": None,              # manual | auto
    "mode_asked_on": None,     # ISO date the rep answered
    "channel": "gmail",        # Brie's connected Gmail (user-Gmail MCP)
    "linkedin": "copy_only",   # never sent by the bot
}

DEFAULT_PREFERENCES = {
    "revision": 1,
    "tone": "conversational",
    "length": "short",
    "language": "en",
    "subject_mode": "ai",
    "days": [0, 0, 3, 7],
    "instructions": {},
    "email_signals": 1,
    "include_case_studies": True,
    "depth": None,
    "lead_signal": "newest_eligible",
    "lengths": DEFAULT_LENGTHS,
    "lengths_confirmed": False,
    "sequence": DEFAULT_SEQUENCE,
    "sequence_confirmed": False,
    "send": DEFAULT_SEND,
    "banned_extra": [],
    "track": {},
}


def fresh_preferences():
    return deepcopy(DEFAULT_PREFERENCES)


def merged(preferences):
    """Fill any missing key from the defaults without dropping the rep's values."""
    out = fresh_preferences()
    for key, value in (preferences or {}).items():
        if key in {"lengths", "send"} and isinstance(value, dict):
            out[key] = {**out[key], **value}
        else:
            out[key] = value
    return out


def lengths(preferences):
    return merged(preferences)["lengths"]


def banned_words(preferences=None):
    data = yaml.safe_load((ROOT / "knowledge" / "banned-words.yml").read_text(encoding="utf-8")) or {}
    words = list(data.get("words") or [])
    words.extend((preferences or {}).get("banned_extra") or [])
    return words
