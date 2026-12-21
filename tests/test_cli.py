"""Offline tests for the command line: commands, argument mapping, input, output and errors."""

import inspect
import io
import json
from pathlib import Path
from typing import Any

import pytest

from google_tool import auth, calendar, drive, files_sync, gmail, local_files, sheets
from google_tool.__main__ import build_parser, main
from google_tool.google_api import GoogleAPIError

SETUP = {"configure", "auth", "status", "clear-auth", "files"}
# command line -> (module, function, arguments it must receive)
CALLS: list[tuple[list[str], Any, str, dict[str, Any]]] = [
    (["list-emails", "--query", "a b", "--max-results", "5"], gmail, "list_emails", {"query": "a b", "max_results": 5}),
    (["read-email", "m"], gmail, "read_email", {"message_id": "m"}),
    (["read-thread", "t", "--max-messages", "3"], gmail, "read_thread", {"thread_id": "t", "max_messages": 3}),
    (
        ["download-attachment", "m", "a.pdf", "--part-id", "2", "--path", "x/", "--overwrite"],
        gmail,
        "download_attachment",
        {"message_id": "m", "filename": "a.pdf", "part_id": "2", "path": "x/", "overwrite": True},
    ),
    (["list-senders", "--max-messages", "9"], gmail, "list_senders", {"max_messages": 9}),
    (["unsubscribe-one-click", "m"], gmail, "unsubscribe_one_click", {"message_id": "m"}),
    (["list-drafts", "--page-token", "p"], gmail, "list_drafts", {"page_token": "p"}),
    (["read-draft", "d"], gmail, "read_draft", {"draft_id": "d"}),
    (
        ["create-draft", "--to", "a@x.com", "b@x.com", "--to", "c@x.com", "--subject", "s", "--body", "- hi there"],
        gmail,
        "create_draft",
        {"to": ["a@x.com", "b@x.com", "c@x.com"], "subject": "s", "body": "- hi there"},
    ),
    (
        [
            "create-draft",
            "--reply-to-message-id",
            "m",
            "--body",
            "b",
            "--attachments",
            "f",
            "--body-format",
            "markdown",
        ],
        gmail,
        "create_draft",
        {"reply_to_message_id": "m", "body": "b", "attachments": ["f"], "body_format": "markdown"},
    ),
    (
        ["update-draft", "d", "--cc", "--remove-attachments", "a.pdf"],
        gmail,
        "update_draft",
        {"draft_id": "d", "cc": [], "remove_attachments": ["a.pdf"]},
    ),
    (["list-calendars"], calendar, "list_calendars", {}),
    (
        ["list-events", "--start", "s", "--end", "e", "--search", "q", "--calendar-id", "c"],
        calendar,
        "list_events",
        {"start": "s", "end": "e", "search": "q", "calendar_id": "c"},
    ),
    (["get-event", "e"], calendar, "get_event", {"event_id": "e", "calendar_id": "primary"}),
    (
        ["create-event", "Lunch", "--start", "s", "--end", "e", "--all-day", "--location", "l", "--description", "d"],
        calendar,
        "create_event",
        {"summary": "Lunch", "start": "s", "end": "e", "all_day": True, "location": "l", "description": "d"},
    ),
    (
        ["update-event", "e", "--summary", "n", "--no-all-day"],
        calendar,
        "update_event",
        {"event_id": "e", "summary": "n", "all_day": False},
    ),
    (["update-event", "e", "--location", "l"], calendar, "update_event", {"event_id": "e", "location": "l"}),
    (["update-event", "e", "--alert-minutes", "0"], calendar, "update_event", {"event_id": "e", "alert_minutes": 0}),
    (["delete-event", "e", "--calendar-id", "c"], calendar, "delete_event", {"event_id": "e", "calendar_id": "c"}),
    (
        ["respond-to-event", "e", "--response", "accepted", "--comment", "c"],
        calendar,
        "respond_to_event",
        {"event_id": "e", "response": "accepted", "comment": "c"},
    ),
    (["search-files", "--query", "q"], drive, "search_files", {"query": "q"}),
    (["get-file", "f"], drive, "get_file", {"file_id": "f"}),
    (["download-file", "f", "--path", "p"], drive, "download_file", {"file_id": "f", "path": "p", "overwrite": False}),
    (
        ["upload-file", "p", "--folder-id", "d", "--name", "n", "--convert"],
        drive,
        "upload_file",
        {"path": "p", "folder_id": "d", "name": "n", "convert": True},
    ),
    (["update-file", "f", "--name", "n"], drive, "update_file", {"file_id": "f", "name": "n"}),
    (["create-folder", "n", "--parent-id", "p"], drive, "create_folder", {"name": "n", "parent_id": "p"}),
    (["get-spreadsheet", "s"], sheets, "get_spreadsheet", {"spreadsheet_id": "s"}),
    (
        ["read-range", "s", "T!A1:B", "--render", "formula"],
        sheets,
        "read_range",
        {"spreadsheet_id": "s", "range_": "T!A1:B", "render": "formula"},
    ),
    (
        ["write-range", "s", "A1", "--values", '[["a", 1, null]]'],
        sheets,
        "write_range",
        {"spreadsheet_id": "s", "range_": "A1", "values": [["a", 1, None]]},
    ),
]


def _commands() -> set[str]:
    action = next(a for a in build_parser()._actions if a.dest == "command")
    return set(action.choices or ())


def _run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = 0
    try:
        main(list(argv))
    except SystemExit as exc:
        code = int(exc.code or 0)
    out, err = capsys.readouterr()
    return code, out, err


def _record(monkeypatch: pytest.MonkeyPatch, module: Any, name: str) -> dict[str, Any]:
    """Replace a service function with one that binds its arguments by the real signature."""
    signature = inspect.signature(getattr(module, name))
    seen: dict[str, Any] = {}

    def fake(*args: Any, **kwargs: Any) -> dict[str, Any]:
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        seen.update(bound.arguments)
        return {"name": "é"}

    monkeypatch.setattr(module, name, fake)
    return seen


def test_command_set_is_covered() -> None:
    assert _commands() == {call[0][0] for call in CALLS} | SETUP


def test_nothing_sends_or_deletes_mail() -> None:
    for name in _commands() - {"delete-event"}:
        assert not set(name.split("-")) & {"send", "forward", "delete", "trash"}
    assert not any(scope.endswith(("gmail.send", "gmail.modify", "mail.google.com/")) for scope in auth.SCOPES)


@pytest.mark.parametrize("name", sorted(_commands()))
def test_help(name: str, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = _run(capsys, name, "--help")
    assert code == 0 and "usage: google-tool" in out


@pytest.mark.parametrize(("argv", "module", "function", "expected"), CALLS, ids=[call[0][0] for call in CALLS])
def test_arguments_reach_the_function(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    module: Any,
    function: str,
    expected: dict[str, Any],
) -> None:
    seen = _record(monkeypatch, module, function)
    code, out, err = _run(capsys, *argv)
    assert (code, err) == (0, "")
    assert json.loads(out) == {"name": "é"} and "é" in out
    assert {key: seen[key] for key in expected} == expected
    for key in seen.keys() - expected.keys():  # anything not given stays at "not supplied"
        assert seen[key] in (None, False, "primary", "value"), key


def test_body_and_values_from_file_and_stdin(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    body = tmp_path / "body.md"
    body.write_text("# Hé\n\ntext\n", encoding="utf-8")
    draft = _record(monkeypatch, gmail, "create_draft")
    assert _run(capsys, "create-draft", "--to", "a@x.com", "--body-file", str(body))[0] == 0
    assert draft["body"] == "# Hé\n\ntext\n"

    rows = _record(monkeypatch, sheets, "write_range")
    monkeypatch.setattr("sys.stdin", io.StringIO('[["=A1", 2]]'))
    assert _run(capsys, "write-range", "s", "A1", "--values-file", "-")[0] == 0
    assert rows["values"] == [["=A1", 2]]


def test_bad_values_json(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = _run(capsys, "write-range", "s", "A1", "--values", "[[a]]")
    assert code == 1 and out == "" and "not valid JSON" in err


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["nope"],
        ["create-draft", "--to", "a@x.com"],
        ["create-draft", "--body", "a", "--body-file", "b"],
        ["write-range", "s", "A1"],
        ["--profile", "../x", "status"],
        ["serve"],
    ],
)
def test_usage_errors(argv: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    assert _run(capsys, *argv)[0] == 2


@pytest.mark.parametrize("error", [GoogleAPIError("boom", status=500), ValueError("boom"), OSError("boom")])
def test_errors_go_to_stderr(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], error: Exception
) -> None:
    def fail(_: str) -> None:
        raise error

    monkeypatch.setattr(gmail, "read_email", fail)
    assert _run(capsys, "read-email", "m") == (1, "", "google-tool: boom\n")


def test_profile_option(state_dir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = _run(capsys, "--profile", "work", "status")
    assert code == 0 and json.loads(out)["profile"] == "work"
    assert json.loads(_run(capsys, "status")[1])["profile"] == "default"
    assert _run(capsys, "--profile", "work", "read-email", "m") == (
        1,
        "",
        "google-tool: Google account is not authorized; run: google-tool --profile work auth\n",
    )


def test_clear_auth_removes_only_that_profile(state_dir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for name in ("default", "work"):
        auth.write_private_json(auth.profile_dir(name) / "state.json", {"refresh_token": "r"})
    assert _run(capsys, "--profile", "work", "clear-auth")[0] == 0
    assert not (state_dir / "profiles/work/state.json").exists()
    assert (state_dir / "profiles/default/state.json").exists()


def test_relative_paths_use_the_current_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.txt").write_text("x")
    assert local_files.local_file("a.txt", 10) == tmp_path / "a.txt"
    assert local_files.target("new/", tmp_path / "cache", "f.pdf", False) == tmp_path / "new" / "f.pdf"
    assert local_files.target("./b.txt", tmp_path / "cache", "f.pdf", False) == tmp_path / "b.txt"


def test_files_exit_codes(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    assert _run(capsys, "files", "init", str(tmp_path / "assets"))[0] == 0
    assert (tmp_path / "assets" / files_sync.MANIFEST).exists()
    (tmp_path / "assets" / "new.bin").write_bytes(b"x")
    assert _run(capsys, "files", "status", str(tmp_path))[0] == 1
