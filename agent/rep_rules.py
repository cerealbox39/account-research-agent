"""Parse the active Markdown rulebook and save explicitly approved revisions."""
import re
import subprocess

from .config import ROOT, VERSION, document_version
from .sources import ResearchError, redact, stable_key

RULES_PATH = "rules/rep-rules.md"
METADATA = re.compile(r" \<!-- (r_[a-f0-9]+) (typed|edit|tag|starter) (on|off) -->$")
EXPLICIT_LIMIT = re.compile(r"\bmaximum first.email word count:\s*(\d+)\b", re.I)
PLAIN_LIMIT = re.compile(r"\b(?:first|initial)[ -]emails?\b.*?\b(under|fewer than|at most|no more than)\s+(\d+)\s+words?\b", re.I)
BANNED = re.compile(r'\bbann?ed phrase|\bban(?:ned)? phrases?|^do not use the phrase\s+["“][^"”]+["”]\.?$', re.I)


def parse_rules(text):
    rows, kind = [], None
    for index, line in enumerate(text.splitlines()):
        if line.startswith("## "):
            kind = line[3:].strip().casefold()
        elif kind in {"hard", "soft"} and line.startswith("- "):
            meta = METADATA.search(line)
            body = (line[2:meta.start()] if meta else line[2:]).strip()
            rule_id, origin, flag = meta.groups() if meta else ("r_" + stable_key(kind, body)[:16], "starter", "on")
            rows.append({"id": rule_id, "text": body, "origin": origin, "kind": kind, "enabled": flag == "on", "line": index})
    return rows


def word_limit(text):
    if match := EXPLICIT_LIMIT.search(text):
        return int(match[1])
    if match := PLAIN_LIMIT.search(text):
        return int(match[2]) - (match[1].casefold() in {"under", "fewer than"})


def banned_phrases(text):
    if not BANNED.search(text):
        return []
    return re.findall(r'["“]([^"”]+)["”]', text) or [
        value.strip(" .") for value in text.partition(":")[2].split(",") if value.strip(" .")
    ]


def enforceable(text):
    return (word_limit(text) or 0) > 0 or bool(banned_phrases(text))


def clean_rule_text(text):
    if not isinstance(text, str) or "\n" in text or "\r" in text or "<!--" in text or not 1 <= len(text.strip()) <= 500:
        raise ValueError("Supply one plain-language rule of up to 500 characters")
    return redact(text.strip())


def read_rulebook(root=ROOT):
    text = (root / RULES_PATH).read_text(encoding="utf-8")
    return text, document_version(text), parse_rules(text)


def render_rule(row):
    flag = "on" if row["enabled"] else "off"
    return f"- {row['text']} <!-- {row['id']} {row['origin']} {flag} -->"


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)


def save_rulebook(root, before, lines, version, action):
    path = root / RULES_PATH
    text = "\n".join(lines) + "\n"
    text = VERSION.sub(lambda m: m[0][:m.start(1) - m.start()] + str(version), text, count=1)
    if document_version(text) != version:
        raise ValueError("Rulebook requires a versioned header")
    probe = git(root, "rev-parse", "--show-toplevel")
    is_repo = probe.returncode == 0
    if is_repo:
        status = git(root, "status", "--porcelain", "--", RULES_PATH)
        if status.returncode or status.stdout:
            raise ValueError("Save or commit existing edits to the rulebook before changing approved rules")
    if path.read_text(encoding="utf-8") != before:
        raise ValueError("The rulebook changed; reload it and retry")
    path.write_text(text, encoding="utf-8")
    if is_repo:
        commit = git(root, "commit", "--only", "-m", f"{action} rep rule (v{version})", "--", RULES_PATH)
        if commit.returncode:
            path.write_text(before, encoding="utf-8")
            raise ResearchError("Could not commit the rulebook; check local git identity and hooks")


def apply_candidate(candidate, *, root=ROOT):
    if candidate["kind"] == "hard" and not enforceable(candidate["text"]):
        raise ValueError("This rule has no code-enforced hard-rule implementation")
    text, version, rows = read_rulebook(root)
    if any(row["text"].casefold() == candidate["text"].casefold() and row["kind"] == candidate["kind"] for row in rows):
        raise ValueError("That rule is already in the rulebook")
    lines = text.splitlines()
    row = {key: candidate[key] for key in ("text", "origin", "kind")}
    row.update(id="r_" + stable_key(candidate["id"])[:16], enabled=True)
    heading = lines.index(f"## {row['kind'].title()}")
    end = next((index for index in range(heading + 1, len(lines)) if lines[index].startswith("## ")), len(lines))
    while end > heading and not lines[end - 1].strip():
        end -= 1
    lines.insert(end, render_rule(row))
    save_rulebook(root, text, lines, version + 1, "Approve")
    return {**row, "status": "approved", "version": version + 1}


def update_rule(rule_id, *, text=None, enabled=None, delete=False, root=ROOT):
    previous, version, rows = read_rulebook(root)
    source = next((row for row in rows if row["id"] == rule_id), None)
    if source is None:
        raise ValueError("Unknown approved rule")
    if delete and (text is not None or enabled is not None) or enabled is not None and type(enabled) is not bool:
        raise ValueError("Choose rule deletion or an edit/toggle")
    row = {key: value for key, value in source.items() if key != "line"}
    if text is not None:
        row["text"] = clean_rule_text(text)
        if row["text"] != source["text"] and row["kind"] == "hard" and not enforceable(row["text"]):
            raise ValueError("This rule has no code-enforced hard-rule implementation")
    if enabled is not None:
        row["enabled"] = enabled
    status = "deleted" if delete else "approved"
    if not delete and all(source[key] == value for key, value in row.items()):
        return {**row, "status": status, "version": version}
    lines = previous.splitlines()
    if delete:
        del lines[source["line"]]
    else:
        lines[source["line"]] = render_rule(row)
    save_rulebook(root, previous, lines, version + 1, "Delete" if delete else "Edit")
    return {**row, "status": status, "version": version + 1}


def replace_active_rules(text, version, *, root=ROOT):
    before, current, rows = read_rulebook(root)
    if version != current:
        raise ValueError("The rules changed. Reload Feedback before saving.")
    if not isinstance(text, str):
        raise ValueError("Enter one rule per line.")
    wanted = list(dict.fromkeys(clean_rule_text(line) for line in text.splitlines() if line.strip()))
    if wanted == [row["text"] for row in rows if row["enabled"]]:
        return {"version": current}
    existing = {row["text"]: row for row in rows}
    updated = []
    for body in wanted:
        if body in existing:
            updated.append({**existing[body], "enabled": True})
        else:
            kind = "hard" if enforceable(body) else "soft"
            updated.append({"text": body, "kind": kind, "enabled": True, "origin": "typed",
                            "id": "r_" + stable_key(kind, body)[:16]})
    updated.extend({**row, "enabled": False} for row in rows if row["text"] not in wanted)
    rule_lines = {row["line"] for row in rows}
    lines = []
    for index, line in enumerate(before.splitlines()):
        if index in rule_lines:
            continue
        lines.append(line)
        for kind in ("hard", "soft"):
            if line.strip().lower() == f"## {kind}":
                lines.extend(render_rule(row) for row in updated if row["kind"] == kind)
    save_rulebook(root, before, lines, current + 1, "Update active")
    return {"version": current + 1}
