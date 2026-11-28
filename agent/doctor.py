"""Local setup diagnosis. `agent doctor` checks the install before a demo.

Each check returns (status, label, detail) with status pass/warn/fail. Missing
API keys or web extras are warnings because offline replay works without them;
a broken config or missing snapshot fixture is a failure. Key values are never
printed.
"""
import sys

import yaml

from ._keys import _NAMES, _read_local_keys
from .config import ROOT, load_run_config, load_yaml

PASS, WARN, FAIL = "pass", "warn", "fail"

CONFIG_FILES = (
    "config/run.yml", "config/routing.yml", "config/signals.yml", "config/partners.yml",
    "config/connectors.yml", "config/rep_prefs.yml", "config/drafts.yml",
)
KNOWLEDGE_FILES = ("knowledge/positioning.md", "knowledge/customers.yml", "knowledge/regulation.yml")


def check_python():
    if sys.version_info >= (3, 10):
        return PASS, "Python", f"{sys.version_info.major}.{sys.version_info.minor} (3.10+ required)"
    return FAIL, "Python", f"{sys.version_info.major}.{sys.version_info.minor} is below the required 3.10"


def check_configs():
    problems = []
    for relpath in CONFIG_FILES:
        path = ROOT / relpath
        if not path.is_file():
            problems.append(f"{relpath} missing")
            continue
        try:
            if not isinstance(yaml.safe_load(path.read_text(encoding="utf-8")), dict):
                problems.append(f"{relpath} is not a YAML mapping")
        except (OSError, UnicodeError, yaml.YAMLError):
            problems.append(f"{relpath} is not readable YAML")
    if problems:
        return FAIL, "Config files", "; ".join(problems)
    try:
        load_run_config()
    except (ValueError, KeyError) as exc:
        return FAIL, "Config files", f"config/run.yml invalid: {exc}"
    try:
        from .drafts import settings_for
        settings_for()
    except (ValueError, KeyError, TypeError) as exc:
        return FAIL, "Config files", f"config/drafts.yml invalid: {exc}"
    return PASS, "Config files", f"all {len(CONFIG_FILES)} config files parse"


def check_knowledge():
    missing = [relpath for relpath in (*KNOWLEDGE_FILES, "rules/rep-rules.md") if not (ROOT / relpath).is_file()]
    if missing:
        return FAIL, "Knowledge and rules", "missing: " + ", ".join(missing)
    return PASS, "Knowledge and rules", "positioning, customers, regulation and rep rules present"


def check_snapshots():
    missing = []
    for folder in ("company-http", "model"):
        path = ROOT / "snapshots" / folder
        if not path.is_dir() or not any(path.glob("*.json")):
            missing.append(folder)
    if missing:
        return FAIL, "Offline snapshots", "missing or empty: " + ", ".join(missing) + " — offline replay cannot run"
    return PASS, "Offline snapshots", "company-http and model fixtures present for offline replay"


def check_keys():
    try:
        local = _read_local_keys()
    except ValueError as exc:
        return FAIL, "Provider keys", str(exc)
    import os
    notes = []
    warning = False
    for name in _NAMES:
        if os.environ.get(name):
            source = "env"
        elif local.get(name):
            source = "local"
        else:
            source = "missing"
        if name in ("OPENAI_API_KEY", "EXA_API_KEY") and source == "missing":
            warning = True
        notes.append(f"{name}: {source}")
    detail = "; ".join(notes)
    if warning:
        return WARN, "Provider keys", detail + " — live research needs both API keys; offline replay is unaffected"
    return PASS, "Provider keys", detail


def check_web_extras():
    missing = []
    for package in ("fastapi", "uvicorn"):
        try:
            __import__(package)
        except ImportError:
            missing.append(package)
    if missing:
        return WARN, "Web extras", "missing: " + ", ".join(missing) + " — install with pip install '.[serve]' to use agent serve"
    return PASS, "Web extras", "fastapi and uvicorn installed"


def check_connections():
    path = ROOT / "data" / "connections" / "Connections.csv"
    if path.is_file():
        return PASS, "Connections file", "data/connections/Connections.csv present"
    return WARN, "Connections file", "data/connections/Connections.csv missing — warm-path checks have no network to use"


CHECKS = (check_python, check_configs, check_knowledge, check_snapshots, check_keys, check_web_extras, check_connections)


def diagnose():
    return [check() for check in CHECKS]


def main():
    rows = diagnose()
    for status, label, detail in rows:
        print(f"{status.upper()} {label}: {detail}")
    return 1 if any(status == FAIL for status, _, _ in rows) else 0
