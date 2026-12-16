"""Offline tests for profiles, sign-ins and the public Client."""

import json
import time
from pathlib import Path
from typing import Any

import pytest

import google_tool
from google_tool import AuthError, Client, GoogleAPIError, auth, drive, google_api


class Response:
    def __init__(self, status: int, body: Any = None) -> None:
        self.status_code = status
        self.ok = status < 400
        self.reason = "reason"
        self._body = body
        self.content = b"" if body is None else json.dumps(body).encode()

    def json(self) -> Any:
        if self._body is None:
            raise ValueError("no body")
        return self._body


def _store(path: Path, **fields: Any) -> None:
    state = {"access_token": "old", "refresh_token": "refresh", "expires_at": int(time.time()) + 3600, **fields}
    auth.write_private_json(path, state)


@pytest.fixture
def oauth_client(state_dir: Path) -> None:
    auth.write_private_json(state_dir / "client_secrets.json", {"installed": {"client_id": "id"}})


@pytest.fixture
def refreshes(monkeypatch: pytest.MonkeyPatch, oauth_client: None) -> list[dict[str, str]]:
    sent: list[dict[str, str]] = []

    def post(url: str, data: dict[str, str], timeout: int) -> Response:
        sent.append(data)
        return Response(200, {"access_token": "new", "expires_in": 3600})

    monkeypatch.setattr(auth.requests, "post", post)
    return sent


def test_public_api() -> None:
    assert google_tool.__all__ == ["AuthError", "Client", "GoogleAPIError"]
    assert issubclass(AuthError, RuntimeError) and issubclass(GoogleAPIError, RuntimeError)


def test_profiles_have_their_own_files_and_share_the_oauth_client(state_dir: Path) -> None:
    assert Client.profile().token_file == Client.profile("default").token_file
    assert Client.profile().token_file == state_dir / "profiles" / "default" / "state.json"
    assert Client.profile("work").token_file == state_dir / "profiles" / "work" / "state.json"
    assert Client.profile("work").scopes == Client.profile().scopes
    assert auth.client_secrets_path() == state_dir / "client_secrets.json"


def test_drive_folder_ids_follow_the_active_profile(state_dir: Path) -> None:
    auth.use_profile("work")
    assert drive._folders_path() == state_dir / "profiles" / "work" / "drive.json"


@pytest.mark.parametrize("name", ["", "..", "a/b", "Work", "-a", "a b", "a\n"])
def test_bad_profile_names_are_refused(name: str) -> None:
    with pytest.raises(ValueError, match="Invalid profile name"):
        Client.profile(name)


def test_own_token_file_leaves_profiles_alone(state_dir: Path, tmp_path: Path, refreshes: list[dict[str, str]]) -> None:
    _store(Client.profile().token_file)
    before = Client.profile().token_file.read_bytes()
    own = Client(tmp_path / "new" / "token.json", scopes=["scope-a"])
    _store(own.token_file, expires_at=0)
    assert own.access_token() == "new"
    assert Client.profile().token_file.read_bytes() == before
    assert own.token_file.stat().st_mode & 0o777 == 0o600
    assert own.token_file.parent.stat().st_mode & 0o777 == 0o700


def test_scopes_must_be_a_list(tmp_path: Path) -> None:
    for scopes in ("scope-a", []):
        with pytest.raises(ValueError, match="scopes"):
            Client(tmp_path / "token.json", scopes=scopes)


def test_access_token_refreshes_only_near_expiry(refreshes: list[dict[str, str]]) -> None:
    client = Client.profile()
    _store(client.token_file)
    assert client.access_token() == "old"
    assert client.access_token(force_refresh=True) == "new"
    assert [data["grant_type"] for data in refreshes] == ["refresh_token"]
    assert client.access_token() == "new"  # stored


@pytest.mark.parametrize(
    ("profile", "command"), [("default", "google-tool auth"), ("work", "google-tool --profile work auth")]
)
def test_errors_name_the_profile(
    monkeypatch: pytest.MonkeyPatch, oauth_client: None, profile: str, command: str
) -> None:
    client = Client.profile(profile)
    with pytest.raises(AuthError, match=f"not authorized; run: {command}$"):
        client.access_token()
    _store(client.token_file, expires_at=0)
    monkeypatch.setattr(auth.requests, "post", lambda *a, **k: Response(400, {"error": "invalid_grant"}))
    with pytest.raises(AuthError, match=f"run: {command}$"):
        client.access_token()
    auth.use_profile(profile)
    assert f"`{command}`" in auth.not_authorized("Drive")


def test_a_scripts_own_sign_in_does_not_name_a_command(tmp_path: Path) -> None:
    with pytest.raises(AuthError, match=r"call authorize\(\)"):
        Client(tmp_path / "token.json", scopes=["scope-a"]).access_token()


def test_request_retries_once_on_a_401(monkeypatch: pytest.MonkeyPatch, refreshes: list[dict[str, str]]) -> None:
    client = Client.profile("work")
    _store(client.token_file)
    tokens: list[str] = []

    def send(method: str, url: str, **kwargs: Any) -> Response:
        tokens.append(kwargs["headers"]["Authorization"])
        return Response(200, {"ok": True}) if tokens[-1] == "Bearer new" else Response(401)

    monkeypatch.setattr(google_api.requests, "request", send)
    assert client.request("GET", "https://example.com", params={"a": 1}) == {"ok": True}
    assert tokens == ["Bearer old", "Bearer new"]


def test_request_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    client = Client.profile()
    _store(client.token_file)
    body = {"error": {"message": "No", "errors": [{"reason": "notFound"}]}}
    monkeypatch.setattr(google_api.requests, "request", lambda *a, **k: Response(404, body))
    with pytest.raises(GoogleAPIError) as caught:
        client.request("GET", "https://example.com")
    assert caught.value.status == 404 and caught.value.reasons == ("notFound",)


def test_authorize_stores_tokens_and_email(monkeypatch: pytest.MonkeyPatch, oauth_client: None, tmp_path: Path) -> None:
    asked: list[Any] = []

    def code(client: dict[str, str], scopes: Any, timeout: int) -> dict[str, str]:
        asked.append(tuple(scopes))
        return {"code": "c"}

    monkeypatch.setattr(auth, "_authorization_code", code)
    monkeypatch.setattr(
        auth.requests, "post", lambda *a, **k: Response(200, {"access_token": "t", "refresh_token": "r"})
    )
    monkeypatch.setattr(auth.requests, "get", lambda *a, **k: Response(200, {"emailAddress": "a@example.com"}))
    client = Client.profile("work")
    client.authorize()
    assert client.email == "a@example.com" and client.access_token() == "t"

    monkeypatch.setattr(auth.requests, "get", lambda *a, **k: Response(403, {"error": {}}))
    own = Client(tmp_path / "token.json", scopes=["scope-a"])
    own.authorize()
    assert own.email is None
    assert asked == [auth.SCOPES, ("scope-a",)]


def test_failed_authorize_keeps_the_stored_tokens(monkeypatch: pytest.MonkeyPatch, oauth_client: None) -> None:
    client = Client.profile()
    _store(client.token_file)
    monkeypatch.setattr(auth, "_authorization_code", lambda *a: {"code": "c"})
    monkeypatch.setattr(auth.requests, "post", lambda *a, **k: Response(200, {"access_token": "t"}))
    with pytest.raises(AuthError, match="refresh token"):
        client.authorize()
    assert client.access_token() == "old"
