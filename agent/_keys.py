"""Private access to locally stored provider settings."""
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

import yaml

from .config import ROOT

_STORE = Path("config/local-keys.yml")
_NAMES = ("GEMINI_API_KEY", "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "EXA_API_KEY", "SERPAPI_API_KEY",
          "TAVILY_API_KEY", "OPENROUTER_API_KEY")
_Source = Literal["env", "local", "missing"]


class _KeyStoreError(ValueError):
    pass


def _read_local_keys() -> dict[str, str]:
    try:
        keys = yaml.safe_load((ROOT / _STORE).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeError, yaml.YAMLError):
        raise _KeyStoreError(f"Cannot read {_STORE}; check that it is readable YAML.") from None
    if keys is None:
        return {}
    if not isinstance(keys, dict) or any(name not in _NAMES or not isinstance(value, str)
                                         for name, value in keys.items()):
        raise _KeyStoreError(f"Invalid {_STORE}; use only supported key names and string values.")
    return keys


def _write_local_keys(keys: dict[str, str]) -> None:
    if any(name not in _NAMES or not isinstance(value, str) for name, value in keys.items()):
        raise _KeyStoreError("Use only supported local key names and string values.")
    if not keys:
        return
    merged = {**_read_local_keys(), **keys}
    path = ROOT / _STORE
    temp_path = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                prefix=f".{path.name}.", delete=False) as stream:
            temp_path = Path(stream.name)
            yaml.safe_dump(merged, stream, sort_keys=False)
        os.replace(temp_path, path)
    except (OSError, UnicodeError, yaml.YAMLError):
        raise _KeyStoreError(f"Cannot write {_STORE}; check its directory permissions.") from None
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass


def _resolve_keys(*names: str, local: dict[str, str] | None = None) -> dict[str, tuple[str | None, _Source]]:
    env = {name: os.environ.get(name) for name in names}
    if local is None:
        local = _read_local_keys() if any(not value for value in env.values()) else {}
    return {
        name: (value, "env") if value else (local[name], "local") if local.get(name) else (None, "missing")
        for name, value in env.items()
    }


def _resolve_key_group(credential: str, *names: str) -> dict[str, str | None]:
    names = (credential, *names)
    values = {name: os.environ.get(name) for name in names}
    if values[credential]:
        return values
    local = _read_local_keys()
    return {name: local.get(name) if local.get(credential) else None for name in names}
