"""Every test gets its own state folder, so none can read or change the real sign-in."""

from pathlib import Path

import pytest

from google_tool import auth


@pytest.fixture(autouse=True)
def state_dir(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory) -> Path:
    directory = tmp_path_factory.mktemp("state")
    monkeypatch.setenv("GOOGLE_TOOL_STATE_DIR", str(directory))
    monkeypatch.setattr(auth, "_active", auth.DEFAULT_PROFILE)
    return directory
