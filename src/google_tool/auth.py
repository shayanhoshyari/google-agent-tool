"""Google installed-app OAuth with PKCE: profiles, the shared OAuth client, sign-ins and their stored tokens."""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import os
import re
import secrets
import shutil
import time
import urllib.parse
import webbrowser
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Self, override

import requests

SCOPES = (
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/drive.file",
)
DEFAULT_AUTH_URI = "https://accounts.google.com/o/oauth2/v2/auth"
DEFAULT_TOKEN_URI = "https://oauth2.googleapis.com/token"
GMAIL_PROFILE_URI = "https://gmail.googleapis.com/gmail/v1/users/me/profile"
REQUEST_TIMEOUT = 30
DEFAULT_PROFILE = "default"
PROFILE_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")


class AuthError(RuntimeError):
    """Authentication is missing, expired, or invalid."""


def config_dir() -> Path:
    """$GOOGLE_TOOL_STATE_DIR, else $XDG_STATE_HOME/google-tool (default ~/.local/state/google-tool)."""
    override = os.environ.get("GOOGLE_TOOL_STATE_DIR")
    if override:
        return Path(override).expanduser()
    state_home = os.environ.get("XDG_STATE_HOME")
    return (Path(state_home) if state_home else Path.home() / ".local" / "state") / "google-tool"


def client_secrets_path() -> Path:
    return config_dir() / "client_secrets.json"


def profile_dir(name: str) -> Path:
    if not PROFILE_NAME.fullmatch(name):
        raise ValueError(f"Invalid profile name {name!r}: use lowercase letters, digits and dashes")
    return config_dir() / "profiles" / name


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text())
    except FileNotFoundError as exc:
        raise AuthError(f"Missing {path}. Run: google-tool configure /path/to/client_secret.json") from exc
    except json.JSONDecodeError as exc:
        raise AuthError(f"Invalid JSON in {path}") from exc
    if not isinstance(value, dict):
        raise AuthError(f"Expected a JSON object in {path}")
    return value


def _oauth_client() -> dict[str, str]:
    document = _read_json(client_secrets_path())
    raw = document.get("installed")
    if not isinstance(raw, dict):
        raise AuthError("OAuth credentials must be a Google Desktop app client (the JSON must contain 'installed')")
    client_id = raw.get("client_id")
    if not isinstance(client_id, str) or not client_id:
        raise AuthError("OAuth client JSON is missing installed.client_id")
    result = {
        "client_id": client_id,
        "auth_uri": str(raw.get("auth_uri") or DEFAULT_AUTH_URI),
        "token_uri": str(raw.get("token_uri") or DEFAULT_TOKEN_URI),
    }
    secret = raw.get("client_secret")
    if isinstance(secret, str) and secret:
        result["client_secret"] = secret
    return result


def configure(source: str | Path) -> Path:
    """Validate and copy a downloaded Desktop OAuth client JSON file."""
    source_path = Path(source).expanduser().resolve()
    if not source_path.is_file():
        raise AuthError(f"OAuth client file does not exist: {source_path}")
    try:
        document = json.loads(source_path.read_text())
    except json.JSONDecodeError as exc:
        raise AuthError(f"OAuth client file is not valid JSON: {source_path}") from exc
    installed = document.get("installed") if isinstance(document, dict) else None
    if not isinstance(installed, dict) or not installed.get("client_id"):
        raise AuthError("Choose a Desktop app OAuth client; expected an 'installed.client_id' value")
    _private_dir(config_dir())
    destination = client_secrets_path()
    shutil.copyfile(source_path, destination)
    os.chmod(destination, 0o600)
    return destination


def _private_dir(directory: Path) -> None:
    """Create a directory, and any missing parents, with mode 0700; existing ones keep theirs."""
    if not directory.is_dir():
        _private_dir(directory.parent)
        directory.mkdir(mode=0o700, exist_ok=True)


def write_private_json(path: Path, value: dict[str, Any]) -> None:
    """Atomically write a JSON file with mode 0600."""
    _private_dir(path.parent)
    temporary = path.with_name(path.name + ".tmp")
    temporary.touch(mode=0o600)
    os.chmod(temporary, 0o600)
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def _token_request(payload: dict[str, str], client: dict[str, str], fix: str) -> dict[str, Any]:
    try:
        response = requests.post(client["token_uri"], data=payload, timeout=REQUEST_TIMEOUT)
    except requests.RequestException as exc:
        raise AuthError(f"Could not contact Google's OAuth token endpoint: {exc}") from exc
    try:
        body = response.json()
    except ValueError:
        body = {}
    if not response.ok:
        code = body.get("error") if isinstance(body, dict) else None
        detail = body.get("error_description") if isinstance(body, dict) else None
        message = f"Google OAuth failed ({code or response.status_code})"
        if detail:
            message += f": {detail}"
        if code == "invalid_grant":
            message += f". The authorization may have expired; {fix}"
        raise AuthError(message)
    if not isinstance(body, dict) or not body.get("access_token"):
        raise AuthError("Google OAuth response did not contain an access token")
    return body


class _CallbackServer(http.server.ThreadingHTTPServer):
    result: dict[str, str]
    expected_state: str


class _CallbackHandler(http.server.BaseHTTPRequestHandler):
    server: _CallbackServer

    def do_GET(self) -> None:  # noqa: N802
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        state = query.get("state", [""])[0]
        if not secrets.compare_digest(state, self.server.expected_state):
            self.server.result = {"error": "OAuth callback state did not match"}
            self._reply(400, "Authorization failed: the callback state did not match.")
            return
        error = query.get("error", [""])[0]
        if error:
            self.server.result = {"error": f"Google returned: {error}"}
            self._reply(400, "Google authorization was not completed. You may close this tab.")
            return
        code = query.get("code", [""])[0]
        if not code:
            self.server.result = {"error": "OAuth callback did not include a code"}
            self._reply(400, "Authorization failed: no code was returned.")
            return
        self.server.result = {"code": code}
        self._reply(200, "google-tool authorization complete. You may close this tab.")

    def _reply(self, status: int, message: str) -> None:
        body = f"<!doctype html><meta charset='utf-8'><title>google-tool</title><p>{message}</p>".encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    @override
    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return


def _authorization_code(client: dict[str, str], scopes: Sequence[str], timeout_seconds: int) -> dict[str, str]:
    """Run the browser flow; return the token request payload for the code Google sent back."""
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    expected_state = secrets.token_urlsafe(32)

    server = _CallbackServer(("127.0.0.1", 0), _CallbackHandler)
    server.result = {}
    server.expected_state = expected_state
    server.timeout = 1
    redirect_uri = f"http://127.0.0.1:{server.server_address[1]}"
    params = {
        "client_id": client["client_id"],
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(scopes),
        "access_type": "offline",
        "prompt": "select_account consent",  # the browser may be signed in to another profile's account
        "state": expected_state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    authorization_url = f"{client['auth_uri']}?{urllib.parse.urlencode(params)}"
    print("Opening Google authorization in your browser...")
    print(f"If it does not open, visit:\n{authorization_url}\n", flush=True)
    webbrowser.open(authorization_url)

    deadline = time.monotonic() + timeout_seconds
    while not server.result and time.monotonic() < deadline:
        server.handle_request()
    server.server_close()
    if not server.result:
        raise AuthError("Timed out waiting for Google authorization")
    if "error" in server.result:
        raise AuthError(server.result["error"])
    return {
        "code": server.result["code"],
        "code_verifier": verifier,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }


def _account_email(token: str) -> str | None:
    """The address a token belongs to, from the Gmail profile; None when its scopes don't allow reading that."""
    try:
        response = requests.get(
            GMAIL_PROFILE_URI, headers={"Authorization": f"Bearer {token}"}, timeout=REQUEST_TIMEOUT
        )
        email = response.json().get("emailAddress") if response.ok else None
    except (requests.RequestException, ValueError):
        return None
    return email if isinstance(email, str) else None


class SignIn:
    """One authorized Google account: its scopes and the file its tokens are stored in."""

    def __init__(self, token_file: str | Path, *, scopes: Sequence[str]) -> None:
        if isinstance(scopes, str) or not scopes:
            raise ValueError("scopes must be a non-empty list of scope URLs")
        self.token_file = Path(token_file).expanduser()
        self.scopes = tuple(scopes)
        self._profile: str | None = None

    @classmethod
    def profile(cls, name: str = DEFAULT_PROFILE) -> Self:
        """A profile's sign-in: the one the `google-tool` commands use."""
        signin = cls(profile_dir(name) / "state.json", scopes=SCOPES)
        signin._profile = name
        return signin

    @property
    def auth_command(self) -> str | None:
        """The command that signs this profile in; None for a script's own sign-in."""
        if self._profile is None:
            return None
        option = "" if self._profile == DEFAULT_PROFILE else f"--profile {self._profile} "
        return f"google-tool {option}auth"

    @property
    def _fix(self) -> str:
        command = self.auth_command
        return f"run: {command}" if command else "call authorize() to sign in again"

    def _load(self) -> dict[str, Any]:
        if not self.token_file.exists():
            raise AuthError(f"Google account is not authorized; {self._fix}")
        return _read_json(self.token_file)

    def authorize(self, timeout_seconds: int = 300) -> None:
        """Sign in through the browser and store the tokens, replacing any stored before."""
        client = _oauth_client()
        payload = {"client_id": client["client_id"], **_authorization_code(client, self.scopes, timeout_seconds)}
        if client.get("client_secret"):
            payload["client_secret"] = client["client_secret"]
        token = _token_request(payload, client, self._fix)
        if not token.get("refresh_token"):
            raise AuthError(f"Google did not return a refresh token. Revoke the app's access, then {self._fix}")
        state = {
            "access_token": token["access_token"],
            "refresh_token": token["refresh_token"],
            "expires_at": int(time.time()) + int(token.get("expires_in", 3600)),
            "scope": token.get("scope", " ".join(self.scopes)),
            "token_type": token.get("token_type", "Bearer"),
        }
        email = _account_email(token["access_token"])
        if email:
            state["account_email"] = email
        write_private_json(self.token_file, state)

    def access_token(self, *, force_refresh: bool = False) -> str:
        """Return a current access token, refreshing it when needed."""
        state = self._load()
        token = state.get("access_token")
        expiry = int(state.get("expires_at") or 0)
        if not force_refresh and isinstance(token, str) and token and expiry > int(time.time()) + 60:
            return token
        refresh_token = state.get("refresh_token")
        if not isinstance(refresh_token, str) or not refresh_token:
            raise AuthError(f"No Google refresh token is available; {self._fix}")
        client = _oauth_client()
        payload = {
            "client_id": client["client_id"],
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }
        if client.get("client_secret"):
            payload["client_secret"] = client["client_secret"]
        refreshed = _token_request(payload, client, self._fix)
        state.update(
            {
                "access_token": refreshed["access_token"],
                "expires_at": int(time.time()) + int(refreshed.get("expires_in", 3600)),
                "token_type": refreshed.get("token_type", state.get("token_type", "Bearer")),
            }
        )
        if refreshed.get("scope"):
            state["scope"] = refreshed["scope"]
        write_private_json(self.token_file, state)
        return str(refreshed["access_token"])

    @property
    def email(self) -> str | None:
        """The authorized address, if it could be read at sign-in."""
        value = self._load().get("account_email")
        return value if isinstance(value, str) else None

    def status(self) -> dict[str, Any]:
        """Return non-secret local authorization status."""
        result: dict[str, Any] = {"profile": self._profile, "configured": client_secrets_path().is_file()}
        if not self.token_file.is_file():
            return {**result, "authorized": False, "missing_scopes": list(self.scopes)}
        state = self._load()
        raw_scope = state.get("scope")
        granted = sorted(raw_scope.split()) if isinstance(raw_scope, str) else []
        return {
            **result,
            "authorized": bool(state.get("refresh_token")),
            "account_email": state.get("account_email"),
            "access_token_expires_at": state.get("expires_at"),
            "granted_scopes": granted,
            "missing_scopes": [scope for scope in self.scopes if scope not in granted],
            "state_file": str(self.token_file),
        }

    def clear(self) -> bool:
        """Delete the stored tokens, without touching the OAuth client; False when there were none."""
        if not self.token_file.exists():
            return False
        self.token_file.unlink()
        return True


# The profile the commands act on, set once by the command line.

_active = DEFAULT_PROFILE


def use_profile(name: str) -> None:
    global _active
    profile_dir(name)  # refuses an invalid name
    _active = name


def active() -> SignIn:
    return SignIn.profile(_active)


def active_dir() -> Path:
    return profile_dir(_active)


def not_authorized(what: str) -> str:
    """The message for a sign-in that lacks a scope."""
    return f"{what} access is not authorized yet; run `{active().auth_command}`."
