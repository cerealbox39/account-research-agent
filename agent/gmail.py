"""Gmail API delivery: OAuth desktop flow, Keychain token storage, draft creation and sending.

The google libraries are imported lazily so the offline test suite never needs them installed.
"""
import base64
import json
import os
from email.mime.text import MIMEText
from pathlib import Path
from urllib.parse import quote, urlencode

SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]
KEYRING_SERVICE = "account-research-agent"
KEYRING_KEY = "gmail-token"
CONFIG_DIR = Path.home() / ".config" / "account-research-agent"
TOKEN_FALLBACK = CONFIG_DIR / "gmail-token.json"


class GmailSetupError(ValueError):
    pass


def compose_url(to, subject, body):
    query = urlencode({"view": "cm", "fs": "1", "to": to, "su": subject, "body": body}, quote_via=quote)
    return f"https://mail.google.com/mail/?{query}"


def credentials_path():
    """Resolve the OAuth client secrets file, never from inside the repo."""
    env = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
    for candidate in ([Path(env)] if env else []) + [CONFIG_DIR / "credentials.json"]:
        if candidate.is_file():
            return candidate
    raise GmailSetupError(
        "Gmail is not set up. Follow docs/gmail-setup.md and place credentials.json at "
        f"{CONFIG_DIR / 'credentials.json'} (or set GOOGLE_APPLICATION_CREDENTIALS)."
    )


def _read_token():
    try:
        import keyring
        stored = keyring.get_password(KEYRING_SERVICE, KEYRING_KEY)
        if stored:
            return stored
    except Exception:
        pass
    if TOKEN_FALLBACK.is_file():
        return TOKEN_FALLBACK.read_text(encoding="utf-8")
    return None


def _write_token(payload):
    try:
        import keyring
        keyring.set_password(KEYRING_SERVICE, KEYRING_KEY, payload)
        if TOKEN_FALLBACK.is_file():
            TOKEN_FALLBACK.unlink()
        return
    except Exception:
        pass
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    TOKEN_FALLBACK.write_text(payload, encoding="utf-8")
    os.chmod(TOKEN_FALLBACK, 0o600)


def authenticate():
    """Run the loopback browser OAuth flow and store the token in the macOS Keychain."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(str(credentials_path()), SCOPES)
    credentials = flow.run_local_server(port=0)
    _write_token(credentials.to_json())
    return credentials


def _credentials():
    from google.oauth2.credentials import Credentials

    stored = _read_token()
    if not stored:
        return None
    return Credentials.from_authorized_user_info(json.loads(stored), SCOPES)


def build_service():
    """Return an authenticated Gmail service, re-authenticating only when there is no token."""
    from googleapiclient.discovery import build

    credentials = _credentials()
    if credentials is None:
        credentials = authenticate()
    elif not credentials.valid:
        if credentials.expired and credentials.refresh_token:
            from google.auth.transport.requests import Request
            credentials.refresh(Request())
            _write_token(credentials.to_json())
        else:
            credentials = authenticate()
    return build("gmail", "v1", credentials=credentials, cache_discovery=False)


def status():
    """Report whether Gmail delivery is usable, without triggering the browser flow."""
    try:
        path = credentials_path()
    except GmailSetupError:
        return {"configured": False, "authenticated": False, "reason": "credentials.json not found"}
    return {"configured": True, "authenticated": _read_token() is not None,
            "reason": None if _read_token() else "credentials.json found; run agent gmail-auth once"}


def _mime(to, subject, body):
    if not to or "@" not in to:
        raise ValueError("A recipient email address is required for Gmail delivery")
    message = MIMEText(body, "plain", "utf-8")
    message["to"] = to
    message["subject"] = subject or ""
    return {"raw": base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")}


def create_draft(service, to, subject, body):
    """Create a Gmail draft the rep reviews and sends themselves. Returns the draft id."""
    created = service.users().drafts().create(userId="me", body={"message": _mime(to, subject, body)}).execute()
    return created["id"]


def send_message(service, to, subject, body):
    """Send the email immediately. Returns the message id."""
    sent = service.users().messages().send(userId="me", body=_mime(to, subject, body)).execute()
    return sent["id"]
