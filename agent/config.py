"""Config loading. All config is YAML/Markdown under config/, knowledge/, rules/."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_yaml(relpath):
    path = ROOT / relpath
    with open(path) as f:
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
    return cfg


def load_routing_config():
    return load_yaml("config/routing.yml")


def load_signals_config():
    return load_yaml("config/signals.yml")


def rules_version():
    """Version of rules/rep-rules.md: count of approved rules; bump on each approval."""
    text = (ROOT / "rules/rep-rules.md").read_text()
    for line in text.splitlines():
        if line.lower().startswith("version:"):
            try:
                return int(line.split(":", 1)[1].strip())
            except ValueError:
                pass
    return 0


def positioning_version():
    text = (ROOT / "knowledge/positioning.md").read_text()
    for line in text.splitlines():
        if line.lower().startswith("version:"):
            try:
                return int(line.split(":", 1)[1].strip())
            except ValueError:
                pass
    return 0
