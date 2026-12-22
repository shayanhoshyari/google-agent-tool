"""Offline tests for plain-text and Markdown drafts, against a fake Gmail that stores the uploaded MIME."""

from __future__ import annotations

import base64
from email import message_from_bytes, policy
from email.message import EmailMessage
from pathlib import Path
from typing import Any

import pytest

from google_tool import gmail

SOURCE = "Hi **Sam**,\n\nSee [the doc](https://example.com/doc).\n\n- one\n- two\n\nThanks,\nAlex"


def _encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _payload(part: EmailMessage, part_id: str = "") -> dict[str, Any]:
    """Shape a parsed MIME tree like Gmail's format=full payload."""
    result: dict[str, Any] = {
        "partId": part_id,
        "mimeType": part.get_content_type(),
        "filename": part.get_filename() or "",
        "headers": [{"name": name, "value": str(value)} for name, value in part.items()],
        "body": {},
    }
    if part.is_multipart():
        children = list(part.iter_parts())
        result["parts"] = [_payload(child, f"{part_id}.{i}" if part_id else str(i)) for i, child in enumerate(children)]
    else:
        data = part.get_payload(decode=True) or b""
        result["body"] = {"data": _encode(data), "size": len(data)}
    return result


class FakeGmail:
    def __init__(self) -> None:
        self.raw: dict[str, bytes] = {}

    def message(self, draft_id: str = "d1") -> EmailMessage:
        return message_from_bytes(self.raw[draft_id], policy=policy.default)  # ty: ignore[invalid-return-type]

    def upload(self, method: str, url: str, *, metadata: dict[str, Any], media: bytes, media_type: str) -> dict:
        draft_id = metadata.get("id", "d1")
        self.raw[draft_id] = media
        return {"id": draft_id}

    def request(self, method: str, url: str, **_: Any) -> dict[str, Any]:
        draft_id = url.rsplit("/", 1)[-1]
        payload = _payload(self.message(draft_id))
        return {"id": draft_id, "message": {"id": f"m-{draft_id}", "payload": payload}}


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeGmail:
    google = FakeGmail()
    monkeypatch.setattr(gmail, "multipart_upload", google.upload)
    monkeypatch.setattr(gmail, "request", google.request)
    return google


def _parts(message: EmailMessage) -> dict[str, str]:
    return {
        part.get_content_type(): part.get_content()
        for part in message.walk()
        if part.get_content_type() in {"text/plain", "text/html"}
    }


def test_default_stays_plain_text(fake: FakeGmail) -> None:
    gmail.create_draft(body=SOURCE, to=["a@example.com"])
    message = fake.message()
    assert message.get_content_type() == "text/plain"
    assert message.get_content().rstrip("\n") == SOURCE


def test_markdown_draft_has_source_and_html(fake: FakeGmail) -> None:
    draft = gmail.create_draft(body=SOURCE, body_format="markdown", to=["a@example.com"])
    message = fake.message()
    assert message.get_content_type() == "multipart/alternative"
    parts = _parts(message)
    assert parts["text/plain"].rstrip("\n") == SOURCE
    html = parts["text/html"]
    assert "<strong>Sam</strong>" in html
    assert '<a href="https://example.com/doc">the doc</a>' in html
    assert "<li>one</li>" in html
    assert "Thanks,<br>" in html
    assert gmail.read_draft(draft["draft_id"])["body"] == SOURCE  # read_draft returns the Markdown source


def test_raw_html_is_shown_as_text(fake: FakeGmail) -> None:
    gmail.create_draft(body='Hi <img src="https://x.test/p.gif"> <b>x</b>', body_format="markdown", to=["a@x.test"])
    html = _parts(fake.message())["text/html"]
    assert "<img" not in html and "<b>" not in html
    assert "&lt;b&gt;x&lt;/b&gt;" in html


def test_markdown_with_attachment_nests_alternative(fake: FakeGmail, tmp_path: Path) -> None:
    file = tmp_path / "notes.txt"
    file.write_text("attached")
    draft = gmail.create_draft(body=SOURCE, body_format="markdown", to=["a@example.com"], attachments=[str(file)])
    message = fake.message()
    assert message.get_content_type() == "multipart/mixed"
    types = [part.get_content_type() for part in message.iter_parts()]
    assert types == ["multipart/alternative", "text/plain"]
    assert [item["filename"] for item in draft["attachments"]] == ["notes.txt"]
    assert gmail.read_draft(draft["draft_id"])["body"] == SOURCE


def test_update_with_markdown_body_replaces_it(fake: FakeGmail) -> None:
    gmail.create_draft(body="old", to=["a@example.com"])
    gmail.update_draft("d1", body="**new**", body_format="markdown")
    parts = _parts(fake.message())
    assert parts["text/plain"].strip() == "**new**"
    assert "<strong>new</strong>" in parts["text/html"]


def test_update_without_body_leaves_plain_text(fake: FakeGmail) -> None:
    gmail.create_draft(body=SOURCE, body_format="markdown", to=["a@example.com"])
    gmail.update_draft("d1", subject="Changed")
    message = fake.message()
    assert message.get_content_type() == "text/plain"
    assert message.get_content().rstrip("\n") == SOURCE
    assert message["Subject"] == "Changed"


def test_body_format_needs_body(fake: FakeGmail) -> None:
    gmail.create_draft(body="x", to=["a@example.com"])
    with pytest.raises(ValueError, match="body_format"):
        gmail.update_draft("d1", subject="s", body_format="markdown")


def test_unknown_body_format_is_rejected(fake: FakeGmail) -> None:
    with pytest.raises(ValueError, match="body_format"):
        gmail.create_draft(body="x", body_format="html", to=["a@example.com"])


TABLE = "| Picture | Item |\n|---|---|\n| ![Box\\|180](cid:Box.jpg) | **Box** |"


def _image(folder: Path, name: str, data: bytes = b"picture") -> str:
    file = folder / name
    file.write_bytes(data)
    return str(file)


def _images(message: EmailMessage) -> list[EmailMessage]:
    return [part for part in message.walk() if part.get_content_maintype() == "image"]  # ty: ignore[invalid-return-type]


def _create(body: str, *images: str, **fields: Any) -> dict[str, Any]:
    return gmail.create_draft(
        body=body, body_format="markdown", to=["a@example.com"], inline_images=list(images), **fields
    )


def test_inline_image_sits_with_the_html(fake: FakeGmail, tmp_path: Path) -> None:
    draft = _create(TABLE, _image(tmp_path, "Box.jpg"))
    message = fake.message()
    assert [part.get_content_type() for part in message.walk()] == [
        "multipart/alternative",
        "text/plain",
        "multipart/related",
        "text/html",
        "image/jpeg",
    ]
    (image,) = _images(message)
    content_id = image["X-Attachment-Id"]  # Gmail drops the image on sending without this header
    assert content_id.startswith("ii_google_tool_")
    assert image["Content-ID"] == f"<{content_id}>"
    assert image.get_content_disposition() == "inline"
    assert image.get_content() == b"picture"
    assert f'<img src="cid:{content_id}" alt="Box" width="180"' in _parts(message)["text/html"]
    assert gmail.read_draft(draft["draft_id"])["body"] == TABLE
    assert [(item["filename"], item["inline"]) for item in draft["attachments"]] == [("Box.jpg", True)]


def test_inline_images_with_an_attachment(fake: FakeGmail, tmp_path: Path) -> None:
    body = "![One](cid:a.png) ![Two \\| 90](cid:my%20photo.gif)"
    file = _image(tmp_path, "notes.txt")
    _create(body, _image(tmp_path, "a.png", b"1"), _image(tmp_path, "my photo.gif", b"2"), attachments=[file])
    message = fake.message()
    assert [part.get_content_type() for part in message.iter_parts()] == ["multipart/alternative", "text/plain"]
    first, second = _images(message)
    html = _parts_html(message)
    assert f'<img src="cid:{first["X-Attachment-Id"]}" alt="One"' in html
    assert f'<img src="cid:{second["X-Attachment-Id"]}" alt="Two" width="90"' in html


def _parts_html(message: EmailMessage) -> str:
    return next(part.get_content() for part in message.walk() if part.get_content_type() == "text/html")


def test_accents_in_a_name_match_in_either_form(fake: FakeGmail, tmp_path: Path) -> None:
    _create("![x](cid:caf\u00e9.png)", _image(tmp_path, "cafe\u0301.png"))
    assert len(_images(fake.message())) == 1


def test_remote_image_is_left_alone(fake: FakeGmail) -> None:
    _create("![Logo|50](https://example.com/a.png)")
    assert '<img src="https://example.com/a.png" alt="Logo|50"' in _parts_html(fake.message())


def test_inline_image_errors_write_nothing(fake: FakeGmail, tmp_path: Path) -> None:
    box = _image(tmp_path, "Box.jpg")
    other = tmp_path / "other"
    other.mkdir()
    with pytest.raises(ValueError, match="neither in inline_images"):
        _create("![x](cid:missing.jpg)")
    with pytest.raises(ValueError, match="not used"):
        _create("No picture", box)
    with pytest.raises(ValueError, match="same file name"):
        _create(TABLE, box, _image(other, "Box.jpg"))
    with pytest.raises(ValueError, match="PNG, JPEG or GIF"):
        _create("![x](cid:a.svg)", _image(tmp_path, "a.svg"))
    with pytest.raises(ValueError, match="body_format markdown"):
        gmail.create_draft(body=TABLE, to=["a@example.com"], inline_images=[box])
    assert fake.raw == {}


def test_update_reuses_replaces_and_drops_inline_images(fake: FakeGmail, tmp_path: Path) -> None:
    _create(TABLE, _image(tmp_path, "Box.jpg", b"old"))
    gmail.update_draft("d1", body="Again ![Box](cid:Box.jpg)", body_format="markdown")
    assert [part.get_content() for part in _images(fake.message())] == [b"old"]
    new = _image(tmp_path, "Box.jpg", b"new")
    gmail.update_draft("d1", body=TABLE, body_format="markdown", inline_images=[new])
    assert [part.get_content() for part in _images(fake.message())] == [b"new"]
    with pytest.raises(ValueError, match="needs a body"):
        gmail.update_draft("d1", inline_images=[new])
    gmail.update_draft("d1", body="No picture", body_format="markdown")
    assert _images(fake.message()) == []


def test_update_without_markdown_keeps_images_as_attachments(fake: FakeGmail, tmp_path: Path) -> None:
    _create(TABLE, _image(tmp_path, "Box.jpg"))
    gmail.update_draft("d1", subject="Changed")
    (image,) = _images(fake.message())
    assert image.get_content_disposition() == "attachment"
    assert "X-Attachment-Id" not in image


def test_image_pasted_in_gmail_is_kept_or_shown(fake: FakeGmail) -> None:
    message = EmailMessage()
    message["To"] = "a@example.com"
    message.set_content("Hi")
    message.add_attachment(b"pasted", "image", "png", filename="image.png", cid="<ii_abc>")
    fake.raw["d1"] = message.as_bytes()
    gmail.update_draft("d1", body="**Hi**", body_format="markdown")
    (image,) = _images(fake.message())
    assert image.get_content_disposition() == "attachment"
    gmail.update_draft("d1", body="![Pasted](cid:image.png)", body_format="markdown")
    (image,) = _images(fake.message())
    assert image.get_content_disposition() == "inline"


def test_ambiguous_image_name_in_a_draft_is_refused(fake: FakeGmail) -> None:
    message = EmailMessage()
    message["To"] = "a@example.com"
    message.set_content("Hi")
    for data in (b"1", b"2"):
        message.add_attachment(data, "image", "png", filename="image.png")
    fake.raw["d1"] = message.as_bytes()
    with pytest.raises(ValueError, match="more than one file"):
        gmail.update_draft("d1", body="![x](cid:image.png)", body_format="markdown")
