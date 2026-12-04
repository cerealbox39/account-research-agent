"""Config loading. All config is YAML/Markdown under config/, knowledge/, rules/."""
import math
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
VERSION = re.compile(r"(?im)^(?:# .*?\bversion\s+|version:\s*)(\d+)\b")


def document_version(text):
    match = VERSION.search(text)
    return int(match[1]) if match else 0


def load_yaml(relpath):
    path = ROOT / relpath
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_run_config():
    cfg = load_yaml("config/run.yml") or {}
    cfg.setdefault("mode", "live")
    cfg.setdefault("send_mode", "dry_run")
    cfg.setdefault("max_spend", 5.00)
    if cfg["send_mode"] not in ("dry_run", "live"):
        raise ValueError(f"send_mode must be dry_run|live, got {cfg['send_mode']!r}")
    if cfg["mode"] not in ("live", "offline"):
        raise ValueError(f"mode must be live|offline, got {cfg['mode']!r}")
    cap = cfg["max_spend"]
    if isinstance(cap, bool) or not isinstance(cap, (int, float)) or not math.isfinite(cap) or cap < 0:
        raise ValueError(f"max_spend must be a finite, non-negative number, got {cap!r}")
    return cfg


def load_routing_config():
    return load_yaml("config/routing.yml")


def load_signals_config():
    return load_yaml("config/signals.yml")


def rules_version():
    """Version of rules/rep-rules.md: count of approved rules; bump on each approval."""
    return document_version((ROOT / "rules/rep-rules.md").read_text(encoding="utf-8"))


def positioning_version():
    return document_version((ROOT / "knowledge/positioning.md").read_text(encoding="utf-8"))
