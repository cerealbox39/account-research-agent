"""Gmail API delivery: OAuth desktop flow, Keychain token storage, draft creation and sending.

The google libraries are imported lazily so the offline test suite never needs them installed.
"""
import base64
import json
import os
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from urllib.parse import quote, urlencode

READ_SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
REPLY_TOKEN_KEY = "gmail-replies-token"
CONNECT_LOCK = Lock()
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
        "In Connections, choose your Google Desktop OAuth JSON file, or place credentials.json at "
        f"{CONFIG_DIR / 'credentials.json'} (or set GOOGLE_APPLICATION_CREDENTIALS)."
    )


def install_desktop_client(document):
    client = document.get("installed") if isinstance(document, dict) else None
    if not isinstance(client, dict):
        raise GmailSetupError("Choose the JSON downloaded for a Google Desktop app OAuth client.")
    client_id, secret = client.get("client_id"), client.get("client_secret")
    if (not isinstance(client_id, str) or not client_id.endswith(".apps.googleusercontent.com")
            or not isinstance(secret, str) or not secret.strip()):
        raise GmailSetupError("The Desktop OAuth file is missing a valid client ID or client secret.")
    # Only use Google's authorization and token endpoints, irrespective of uploaded fields.
    installed = {"client_id": client_id, "client_secret": secret,
                 "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                 "token_uri": "https://oauth2.googleapis.com/token", "redirect_uris": ["http://localhost"]}
    CONFIG_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = CONFIG_DIR / "credentials.json"
    with NamedTemporaryFile(mode="w", dir=CONFIG_DIR, encoding="utf-8") as tmp:
        json.dump({"installed": installed}, tmp)
        tmp.flush()
        try:
            os.link(tmp.name, path)
        except FileExistsError:
            raise GmailSetupError("A Desktop OAuth client is already installed. Click Connect Gmail.") from None
    return reply_status()


def _read_token(key=KEYRING_KEY, path=TOKEN_FALLBACK):
    try:
        import keyring
        stored = keyring.get_password(KEYRING_SERVICE, key)
        if stored:
            return stored
    except Exception:
        pass
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return None


def _write_token(payload, key=KEYRING_KEY, path=TOKEN_FALLBACK):
    try:
        import keyring
        keyring.set_password(KEYRING_SERVICE, key, payload)
        path.unlink(missing_ok=True)
        return
    except Exception:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as file:
        try:
            file.write(payload)
            file.close()
            Path(file.name).replace(path)
        finally:
            Path(file.name).unlink(missing_ok=True)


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


def _mime(to, subject, body, html=None):
    if not to or "@" not in to:
        raise ValueError("A recipient email address is required for Gmail delivery")
    message = MIMEText(body, "plain", "utf-8")
    if html is not None:
        alternative = MIMEMultipart("alternative")
        alternative.attach(message)
        alternative.attach(MIMEText(html, "html", "utf-8"))
        message = alternative
    message["to"] = to
    message["subject"] = subject or ""
    return {"raw": base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")}


def create_draft(service, to, subject, body, *, html=None):
    """Create a Gmail draft the rep reviews and sends themselves. Returns the draft id."""
    created = service.users().drafts().create(userId="me", body={"message": _mime(to, subject, body, html)}).execute()
    return created["id"]


def send_message(service, to, subject, body, *, html=None):
    """Send the email immediately. Returns the message id."""
    sent = service.users().messages().send(userId="me", body=_mime(to, subject, body, html)).execute()
    return sent["id"]



def _reply_token_path():
    return CONFIG_DIR / "gmail-replies-token.json"


def reply_status():
    connected = bool(_read_token(REPLY_TOKEN_KEY, _reply_token_path()))
    try:
        credentials_path()
    except GmailSetupError:
        return {"connected": connected, "configured": False}
    return {"connected": connected, "configured": True}


def connect_replies():
    """Ask Google for explicit read-only consent in the local desktop browser."""
    if not CONNECT_LOCK.acquire(blocking=False):
        raise GmailSetupError("Gmail sign-in is already in progress.")
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow

        config = credentials_path()
        flow = InstalledAppFlow.from_client_secrets_file(str(config), READ_SCOPES, autogenerate_code_verifier=True)
        credentials = flow.run_local_server(host="127.0.0.1", port=0, timeout_seconds=120, prompt="consent")
        _write_token(credentials.to_json(), REPLY_TOKEN_KEY, _reply_token_path())
    except ImportError:
        raise GmailSetupError("Install Gmail support with pip install -e '.[gmail]' and try again.") from None
    except GmailSetupError:
        raise
    except Exception:
        raise GmailSetupError("Gmail sign-in did not finish. Check the OAuth client setup and try again.") from None
    finally:
        CONNECT_LOCK.release()
    return reply_status()


def disconnect_replies():
    with CONNECT_LOCK:
        try:
            import keyring

            if keyring.get_password(KEYRING_SERVICE, REPLY_TOKEN_KEY):
                keyring.delete_password(KEYRING_SERVICE, REPLY_TOKEN_KEY)
        except ImportError:
            pass
        except Exception as error:
            # A file-based connection has no token in the system keyring.
            if not _reply_token_path().is_file() and _read_token(REPLY_TOKEN_KEY, _reply_token_path()):
                raise GmailSetupError("Could not remove the Gmail connection from the system keyring.") from error
        _reply_token_path().unlink(missing_ok=True)
    return reply_status()


def reply_service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    stored = _read_token(REPLY_TOKEN_KEY, _reply_token_path())
    if not stored:
        raise GmailSetupError("Connect Gmail before refreshing replies.")
    try:
        info = json.loads(stored)
        if not set(READ_SCOPES) <= set(info.get("scopes") or []):
            raise ValueError("Read-only scope missing")
        credentials = Credentials.from_authorized_user_info(info, READ_SCOPES)
        if not credentials.valid:
            credentials.refresh(Request())
            _write_token(credentials.to_json(), REPLY_TOKEN_KEY, _reply_token_path())
    except Exception:
        raise GmailSetupError("Gmail access expired or was revoked. Reconnect Gmail to continue.") from None
    return build("gmail", "v1", credentials=credentials, cache_discovery=False)
