"""Parse standing rules the same way rules/rep-rules.md is parsed in the app."""
import re

EXPLICIT_LIMIT = re.compile(r"\bmaximum first.email word count:\s*(\d+)\b", re.I)
PLAIN_LIMIT = re.compile(
    r"\b(?:first|initial)[ -]emails?\b.*?\b(under|fewer than|at most|no more than)\s+(\d+)\s+words?\b",
    re.I,
)
BANNED = re.compile(
    r'\bbann?ed phrase|\bban(?:ned)? phrases?|^do not use the phrase\s+["“][^"”]+["”]\.?$',
    re.I,
)
NUMBERS = re.compile(r"\d+(?:[.,]\d+)*%?")


def word_limit(text):
    """Return the first-email cap, or None when the sentence is not a word cap.

    "under" and "fewer than" are exclusive, matching agent/rep_rules.py.
    "Keep my emails under 80 words" is not enforceable until it names the
    first email. Apply Rep Feedback stores that enforceable sentence.
    """
    if not text:
        return None
    if match := EXPLICIT_LIMIT.search(text):
        return int(match[1])
    if match := PLAIN_LIMIT.search(text):
        return int(match[2]) - (match[1].casefold() in {"under", "fewer than"})
    return None


def banned_phrases(text):
    if not text or not BANNED.search(text):
        return []
    quoted = re.findall(r'["“]([^"”]+)["”]', text)
    if quoted:
        return quoted
    return [value.strip(" .") for value in text.partition(":")[2].split(",") if value.strip(" .")]


def enforceable(text):
    return (word_limit(text) or 0) > 0 or bool(banned_phrases(text))


def active_limits(rules, preferences=None):
    """Collapse the preference cap and enabled hard rules into one word cap and a phrase list.

    The starting cap is preferences.lengths.first_email_max_words, not a constant.
    An enabled rep rule with a lower cap still wins.
    """
    from .prefs import lengths

    limit = lengths(preferences)["first_email_max_words"]
    banned = []
    for row in rules:
        if not row.get("enabled", True) or row.get("kind") != "hard":
            continue
        if (cap := word_limit(row.get("text", ""))) is not None and cap > 0:
            limit = min(limit, cap)
        banned.extend(banned_phrases(row.get("text", "")))
    return limit, banned
