"""The public client for scripts; see DESIGN.md, "Python API"."""

from __future__ import annotations

from typing import Any

from google_tool import google_api
from google_tool.auth import SignIn


class Client(SignIn):
    """A signed-in Google account that can call Google's APIs.

    `Client.profile("default")` is a profile of the `google-tool` command. `Client(token_file, scopes=[...])`
    is a script's own sign-in, with its own tokens and scopes.
    """

    def request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Issue an authenticated request and return the JSON object; retries once with a new token on a 401."""
        return google_api.request(method, url, params=params, json_body=json_body, signin=self)
