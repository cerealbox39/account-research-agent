"""Local tracking preferences shared by all runs for an account."""
import json

from . import run
from .approval import canonical_domain
from .trace import atomic_text


def account_key(company, domain):
    return canonical_domain(domain or "") or " ".join((company or "").casefold().split())


def _path():
    return run.ROOT / "runs" / ".tracked-accounts.json"


def tracked_accounts():
    try:
        return json.loads(_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def set_tracked(run_id, tracked):
    trace = run.load_trace(run_id)
    info = trace["input"]
    key = (trace.get("company_identity") or {}).get("account_key") or account_key(info.get("name"), info.get("domain"))
    if not key:
        raise ValueError("This run has no account to track.")
    accounts = tracked_accounts()
    if tracked:
        accounts[key] = {"name": (trace.get("company_identity") or {}).get("display_name") or info.get("name"),
                         "domain": info.get("domain"), "run_id": run_id}
    else:
        accounts.pop(key, None)
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_text(path, json.dumps(accounts, ensure_ascii=False, indent=2) + "\n")
    return accounts
