"""What the commands print: only what an agent can't assume."""

import json
from typing import Any

import pytest

from google_tool import calendar, drive, gmail
from google_tool.__main__ import _render
from google_tool.utils import trim

ME = {"email": "me@example.com", "self": True}
EVENT = {
    "id": "e1",
    "status": "confirmed",
    "summary": "Pill",
    "start": {"dateTime": "2026-12-22T08:00:00-08:00", "timeZone": "America/Los_Angeles"},
    "end": {"dateTime": "2026-12-22T08:10:00-08:00", "timeZone": "America/Los_Angeles"},
    "organizer": ME,
    "creator": ME,
    "htmlLink": "https://example.com/e1",
    "updated": "2026-12-21T00:00:00Z",
}
PLAIN = {
    "id": "e1",
    "summary": "Pill",
    "start": "2026-12-22T08:00:00-08:00",
    "end": "2026-12-22T08:10:00-08:00",
}


def _message(key: str, received: str, **headers: str) -> dict[str, Any]:
    return {
        "id": key,
        "threadId": "t1",
        "internalDate": received,
        "snippet": "Hi",
        "payload": {
            "mimeType": "text/plain",
            "headers": [{"name": name, "value": value} for name, value in headers.items()],
            "body": {"data": "SGk="},
        },
    }


def test_render_puts_each_item_on_a_line() -> None:
    result = {"timezone": "UTC", "events": [{"id": "a", "alert_minutes": [0]}, {"id": "💊"}], "labels": ["x", "y"]}
    text = _render(result)
    assert json.loads(text) == result
    assert text.splitlines() == [
        '{"timezone": "UTC", "events": [',
        '{"id": "a", "alert_minutes": [0]},',
        '{"id": "💊"}',
        '], "labels": ["x", "y"]}',
    ]
    assert _render({"events": []}) == '{"events": []}'


def test_trim_keeps_zero_and_empty_text() -> None:
    assert trim({"a": 0, "b": "", "c": None, "d": False, "e": [], "f": {}, "g": True}) == {"a": 0, "b": "", "g": True}


def test_ordinary_event_is_short() -> None:
    assert calendar._event(EVENT, "America/Los_Angeles") == PLAIN
    assert calendar._event(EVENT) == {**PLAIN, "start_timezone": "America/Los_Angeles"}


def test_event_shows_what_is_out_of_the_ordinary() -> None:
    event = {
        **EVENT,
        "status": "tentative",
        "end": {"dateTime": "2026-12-22T11:10:00-05:00", "timeZone": "America/New_York"},
        "organizer": {"email": "boss@example.com"},
        "creator": {"email": "aide@example.com"},
        "attendees": [{**ME, "responseStatus": "needsAction"}],
        "reminders": {"useDefault": False},
    }
    assert calendar._event(event, "America/Los_Angeles") == {
        **PLAIN,
        "end": "2026-12-22T11:10:00-05:00",
        "status": "tentative",
        "end_timezone": "America/New_York",
        "organizer": {"email": "boss@example.com"},
        "creator": {"email": "aide@example.com"},
        "attendees": [{"email": "me@example.com", "response_status": "needsAction", "self": True}],
        "alert_minutes": [],
    }


def test_thread_is_in_order_and_names_itself_once(monkeypatch: pytest.MonkeyPatch) -> None:
    messages = [_message("b", "2000", Date="Tue"), _message("a", "1000"), _message("c", "3000")]
    monkeypatch.setattr(gmail, "request", lambda *args, **kwargs: {"id": "t1", "messages": messages})
    assert gmail.read_thread("t1", 2) == {
        "thread_id": "t1",
        "messages": [
            {"id": "a", "date": "1970-01-01T00:00:01Z", "body": "Hi"},
            {"id": "b", "date": "Tue", "body": "Hi"},
        ],
        "messages_truncated": True,
    }


def test_draft_shapes() -> None:
    draft = {"id": "d1", "message": _message("m1", "1000", To="a@example.com")}
    base = {"draft_id": "d1", "message_id": "m1", "thread_id": "t1", "to": "a@example.com"}
    assert gmail._normalize_draft(draft) == {**base, "body": "Hi"}
    assert gmail._normalize_draft(draft, include_body=False) == base
    assert gmail._draft_row(draft) == {**base, "snippet": "Hi"}


def test_failed_one_click_gives_the_other_methods(monkeypatch: pytest.MonkeyPatch) -> None:
    headers = {
        "From": "news@example.com",
        "List-Unsubscribe": "<https://example.com/u>, <mailto:stop@example.com>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }

    class Response:
        status_code = 500

    monkeypatch.setattr(gmail, "request", lambda *args, **kwargs: _message("m1", "1", **headers))
    monkeypatch.setattr(gmail, "_check_public_host", lambda host: None)
    monkeypatch.setattr(gmail.requests, "post", lambda *args, **kwargs: Response())
    result = gmail.unsubscribe_one_click("m1")
    assert result["ok"] is False and result["other_methods"] == {"mailto": {"to": "stop@example.com"}}


def test_file_names_only_other_owners() -> None:
    mine = {"id": "f", "owners": [{"emailAddress": "me@example.com", "me": True}]}
    theirs = {"id": "f", "owners": [{"emailAddress": "a@example.com", "me": False}]}
    assert drive._file(mine) == {"id": "f"}
    assert drive._file(theirs) == {"id": "f", "owners": [{"email": "a@example.com"}]}
