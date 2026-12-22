"""CLI and module entry point: `google-tool [--profile NAME] <command>`. See DESIGN.md, "Commands"."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from google_tool import auth, calendar, drive, files_sync, gmail, sheets
from google_tool.auth import AuthError
from google_tool.google_api import GoogleAPIError

NEVER_SENDS = "Never sends: the user reviews and sends the draft from Gmail."


def build_parser() -> argparse.ArgumentParser:
    """The argument parser for every command; each subparser sets `run`, a function of the parsed arguments."""
    parser = argparse.ArgumentParser(
        prog="google-tool",
        description="Gmail, Google Calendar, Google Drive and Google Sheets."
        " Prints JSON; errors go to stderr with exit status 1.",
        epilog="Agents: load the xv-google skill first; it is the usage guide.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "--profile",
        default=auth.DEFAULT_PROFILE,
        metavar="NAME",
        help="The Google account to use, by the name it was signed in under (default: %(default)s)",
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def command(name: str, help: str, run: Callable[[argparse.Namespace], object]) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help, description=help, allow_abbrev=False)
        sub.set_defaults(run=run)
        return sub

    # Setup
    sub = command(
        "configure", "Store a downloaded Google Desktop OAuth client JSON, shared by all profiles", _configure
    )
    sub.add_argument("client_secrets")
    command("auth", "Authorize the profile's Google account in the browser (waits up to 5 minutes)", _auth)
    command("status", "Show the profile's authorization status, without secrets", _status)
    command("clear-auth", "Delete the profile's OAuth tokens", _clear_auth)

    # Gmail
    sub = command(
        "list-emails",
        "List messages with compact metadata; the inbox, unless --query is given",
        lambda a: gmail.list_emails(a.query, a.max_results, a.page_token),
    )
    sub.add_argument("--query", help="Gmail search, such as 'from:alice@example.com newer_than:7d'")
    _paging(sub, 50, 10)
    sub = command(
        "read-email",
        "Read one message: headers, text body and attachment list",
        lambda a: gmail.read_email(a.message_id),
    )
    sub.add_argument("message_id", help="Message ID; a draft's message_id works too")
    sub = command(
        "read-thread",
        "Read a thread's messages in chronological order",
        lambda a: gmail.read_thread(a.thread_id, a.max_messages),
    )
    sub.add_argument("thread_id")
    sub.add_argument("--max-messages", type=int, help="1 to 50 (default: 25)")
    sub = command(
        "download-attachment",
        "Save one attachment of a message or draft to local disk",
        lambda a: gmail.download_attachment(a.message_id, a.filename, a.part_id, a.path, a.overwrite),
    )
    sub.add_argument("message_id", help="Message ID; for a draft, its current message_id from read-draft")
    sub.add_argument("filename", help="Attachment name, as read-email, read-thread or read-draft lists it")
    sub.add_argument("--part-id", help="Only needed when two attachments share a name")
    _save_path(sub, "gmail/<message_id>/", "attachment name")
    sub = command(
        "list-senders",
        "Group recent messages by sender, with counts and unsubscribe methods (500 messages take about 25 seconds)",
        lambda a: gmail.list_senders(a.query, a.max_messages),
    )
    sub.add_argument("--query", help=f"Gmail search (default: {gmail.SENDERS_QUERY})")
    sub.add_argument("--max-messages", type=int, help="1 to 2000 (default: 500)")
    sub = command(
        "unsubscribe-one-click",
        "Unsubscribe through the one-click URL in this message's own header. Contacts the sender's server and"
        " cannot be undone from here; only for senders the user approved",
        lambda a: gmail.unsubscribe_one_click(a.message_id),
    )
    sub.add_argument("message_id", help="Such as unsubscribe_message_id from list-senders")
    sub = command(
        "list-drafts",
        "List drafts with recipients, subject and snippet",
        lambda a: gmail.list_drafts(a.query, a.max_results, a.page_token),
    )
    sub.add_argument("--query", help="Gmail search to filter the drafts")
    _paging(sub, 50, 10)
    sub = command(
        "read-draft",
        "Read one draft: headers, text body and attachment list",
        lambda a: gmail.read_draft(a.draft_id),
    )
    sub.add_argument("draft_id", help="Draft ID from list-drafts or create-draft")
    sub = command(
        "create-draft",
        f"Create a draft, optionally as a reply and with attachments. {NEVER_SENDS}",
        lambda a: gmail.create_draft(reply_to_message_id=a.reply_to_message_id, **_draft_fields(a)),
    )
    sub.add_argument(
        "--reply-to-message-id", metavar="ID", help="Reply to this message; --to and --subject then have defaults"
    )
    _draft_options(sub, body_required=True)
    sub = command(
        "update-draft",
        f"Change the given fields of a draft; the whole message is rewritten and its attachments kept. {NEVER_SENDS}",
        lambda a: gmail.update_draft(a.draft_id, remove_attachments=a.remove_attachments, **_draft_fields(a)),
    )
    sub.add_argument("draft_id", help="Draft ID from list-drafts or create-draft")
    _draft_options(sub, body_required=False)
    _list(sub, "--remove-attachments", "NAME", "Names of existing attachments to drop")

    # Calendar
    sub = command(
        "list-calendars",
        "List the calendars the account can see",
        lambda a: calendar.list_calendars(a.page_token, a.max_results),
    )
    _paging(sub, 250, 50)
    sub = command(
        "list-events",
        "List events in a time range, recurring instances included; the next seven days by default",
        lambda a: calendar.list_events(a.start, a.end, a.calendar_id, a.search, a.max_results, a.page_token),
    )
    sub.add_argument("--start", help="ISO 8601 with UTC offset")
    sub.add_argument("--end", help="ISO 8601 with UTC offset")
    sub.add_argument("--search", help="Free-text search")
    _calendar_id(sub)
    _paging(sub, 250, 50)
    sub = command("get-event", "Show one event", lambda a: calendar.get_event(a.event_id, a.calendar_id))
    _event_id(sub)
    sub = command(
        "create-event",
        "Create an event, with no attendees",
        lambda a: calendar.create_event(
            a.summary, a.start, a.end, a.description, a.location, a.calendar_id, a.all_day, a.alert_minutes
        ),
    )
    sub.add_argument("summary", help="Event title")
    sub.add_argument("--start", required=True, help="ISO 8601 with UTC offset; YYYY-MM-DD with --all-day")
    sub.add_argument("--end", required=True, help="Like --start; an all-day end date is exclusive")
    sub.add_argument("--all-day", action="store_true")
    sub.add_argument("--description")
    sub.add_argument("--location")
    sub.add_argument(
        "--alert-minutes",
        type=int,
        help="One popup alert this many minutes before the start (0: at the start), not the calendar's default",
    )
    _calendar_id(sub)
    sub = command(
        "update-event",
        "Change the given fields of an event; may notify the attendees of a shared one",
        lambda a: calendar.update_event(
            a.event_id, a.calendar_id, a.summary, a.start, a.end, a.description, a.location, a.all_day, a.alert_minutes
        ),
    )
    _event_id(sub)
    sub.add_argument("--summary", help="Event title")
    sub.add_argument("--start", help="Give --start and --end together")
    sub.add_argument("--end")
    sub.add_argument("--all-day", action=argparse.BooleanOptionalAction, help="Needs --start and --end")
    sub.add_argument("--description")
    sub.add_argument("--location")
    sub.add_argument(
        "--alert-minutes",
        type=int,
        help="One popup alert this many minutes before the start (0: at the start), not the calendar's default",
    )
    sub = command(
        "delete-event",
        "Delete an event; may notify the attendees of a shared one",
        lambda a: calendar.delete_event(a.event_id, a.calendar_id),
    )
    _event_id(sub)
    sub = command(
        "respond-to-event",
        "Answer an invitation; the organizer is notified",
        lambda a: calendar.respond_to_event(a.event_id, a.response, a.calendar_id, a.comment),
    )
    _event_id(sub)
    sub.add_argument("--response", required=True, choices=["accepted", "declined", "tentative"])
    sub.add_argument("--comment", help="Message to the organizer")

    # Drive
    sub = command(
        "search-files",
        "Search My Drive and Shared with me, trash excluded",
        lambda a: drive.search_files(a.query, a.max_results, a.page_token),
    )
    sub.add_argument("--query", help="Drive query, such as \"name contains 'resume'\"")
    _paging(sub, 100, 25)
    sub = command(
        "get-file",
        "Show one file's metadata, including created_by_app",
        lambda a: drive.get_file(a.file_id),
    )
    _file_id(sub)
    sub = command(
        "download-file",
        "Save a file to local disk: Docs as Markdown, Sheets as XLSX, Slides as text, Drawings as PNG",
        lambda a: drive.download_file(a.file_id, a.path, a.overwrite),
    )
    _file_id(sub)
    _save_path(sub, "<file_id>/", "Drive file name")
    sub = command(
        "upload-file",
        "Create a new Drive file from a local file, up to 100 MB",
        lambda a: drive.upload_file(a.path, a.folder_id, a.name, a.convert),
    )
    sub.add_argument("path", help="Local file")
    sub.add_argument("--folder-id", help="Parent folder (default: the app's Agent uploads folder)")
    sub.add_argument("--name", help="Drive file name (default: the local one)")
    sub.add_argument(
        "--convert", action="store_true", help="Convert .md, .txt, .docx to a Google Doc, .csv, .xlsx to a Google Sheet"
    )
    sub = command(
        "update-file",
        "Replace the contents of a file this app created, rename it, or both",
        lambda a: drive.update_file(a.file_id, a.path, a.name),
    )
    _file_id(sub)
    sub.add_argument("--path", help="Local file with the new contents, up to 100 MB")
    sub.add_argument("--name", help="New Drive file name")
    sub = command(
        "create-folder",
        "Find or create a folder by name; existed says which. One level: a / in the name does not nest",
        lambda a: drive.create_folder(a.name, a.parent_id),
    )
    sub.add_argument("name")
    sub.add_argument("--parent-id", help="Parent folder (default: the app's Agent uploads folder)")

    # Sheets
    sub = command(
        "get-spreadsheet",
        "Show a Google Sheet's title and tabs with their grid sizes",
        lambda a: sheets.get_spreadsheet(a.spreadsheet_id),
    )
    _spreadsheet_id(sub)
    sub = command(
        "read-range",
        f"Read cells as a list of rows, at most {sheets.MAX_CELLS:,} cells",
        lambda a: sheets.read_range(a.spreadsheet_id, a.range, a.render),
    )
    _spreadsheet_id(sub)
    _range(sub)
    sub.add_argument(
        "--render",
        choices=list(sheets.RENDER),
        default="value",
        help="value: as shown; formula: as typed; unformatted: raw numbers (default: %(default)s)",
    )
    sub = command(
        "write-range",
        "Write rows, as if typed, into a Sheet this app created, overwriting the cells from the range's top-left",
        lambda a: sheets.write_range(a.spreadsheet_id, a.range, _values(a)),
    )
    _spreadsheet_id(sub)
    _range(sub)
    rows = sub.add_mutually_exclusive_group(required=True)
    rows.add_argument(
        "--values",
        metavar="JSON",
        help='Rows, such as \'[["2026-11-08", 12.5, null]]\'; null keeps a cell, "" clears it',
    )
    rows.add_argument("--values-file", metavar="PATH", help="Read that JSON from a file; - is stdin")

    # Binary sync
    files = command(
        "files", "Sync folders of binaries with Drive through a files.toml manifest (see DESIGN.md)", _files
    )
    files.epilog = "Agents: load the xv-binary-files skill first; it is the usage guide."
    actions = files.add_subparsers(dest="files_command", required=True)
    init = actions.add_parser("init", help="Make a folder a binary folder: write its .gitignore and files.toml")
    init.add_argument("dir")
    for name, text in (
        ("status", "List missing, modified, and new files (offline); exit 1 if any"),
        ("pull", "Make each binary folder match its manifest: download missing and modified files"),
        ("push", "Make each manifest match its folder: upload new and modified files, drop missing ones"),
    ):
        action = actions.add_parser(name, help=text)
        action.add_argument("path", nargs="?", default=".", help="a folder to search, or a path inside one")
        if name == "push":
            action.add_argument("--dry-run", action="store_true", help="print the plan without uploading or writing")
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        auth.use_profile(args.profile)
    except ValueError as exc:
        parser.error(str(exc))
    try:
        result = args.run(args)
    except (AuthError, GoogleAPIError, ValueError, OSError) as exc:
        print(f"google-tool: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    if isinstance(result, _Exit):
        raise SystemExit(result.code)
    if result is not None:
        print(_render(result))


def _render(result: Any) -> str:
    """One JSON document, with each item of a top-level list on its own line."""

    def dump(value: Any) -> str:
        return json.dumps(value, ensure_ascii=False)

    def field(value: Any) -> str:
        if isinstance(value, list) and any(isinstance(item, dict | list) for item in value):
            return "[\n" + ",\n".join(dump(item) for item in value) + "\n]"
        return dump(value)

    if not isinstance(result, dict):
        return dump(result)
    return "{" + ", ".join(f"{dump(key)}: {field(value)}" for key, value in result.items()) + "}"


# Shared arguments


def _paging(sub: argparse.ArgumentParser, maximum: int, default: int) -> None:
    sub.add_argument("--max-results", type=int, help=f"1 to {maximum} (default: {default})")
    sub.add_argument("--page-token", help="next_page_token of the previous page")


def _list(sub: argparse.ArgumentParser, option: str, metavar: str, help: str) -> None:
    """An option that takes several values and can be repeated; given with none, it is an empty list."""
    sub.add_argument(option, nargs="*", action="extend", metavar=metavar, help=help)


def _save_path(sub: argparse.ArgumentParser, cache: str, name: str) -> None:
    sub.add_argument(
        "--path",
        help=f"File to save as; an existing directory, or a path ending in /, saves under the {name}"
        f" (default: $TMPDIR/google-tool/{cache}, overwritten)",
    )
    sub.add_argument("--overwrite", action="store_true", help="Replace an existing file at --path")


def _draft_options(sub: argparse.ArgumentParser, *, body_required: bool) -> None:
    body = sub.add_mutually_exclusive_group(required=body_required)
    body.add_argument("--body", metavar="TEXT")
    body.add_argument("--body-file", metavar="PATH", help="Read the body from a file; - is stdin")
    sub.add_argument("--body-format", choices=gmail.BODY_FORMATS, help="How to read the body (default: text)")
    clears = "" if body_required else "; none clears the field"
    _list(sub, "--to", "ADDRESS", f"Such as alice@example.com or 'Alice <alice@example.com>'{clears}")
    _list(sub, "--cc", "ADDRESS", f"Like --to{clears}")
    _list(sub, "--bcc", "ADDRESS", f"Like --to{clears}")
    sub.add_argument("--subject")
    _list(sub, "--attachments", "PATH", "Local files to attach, 25 MB in total; replaces one of the same name")
    _list(
        sub,
        "--inline-images",
        "PATH",
        "PNG, JPEG or GIF files to show in a Markdown body as ![alt](cid:name.jpg), or ![alt|180](cid:name.jpg)"
        " for a width of 180 pixels",
    )


def _draft_fields(args: argparse.Namespace) -> dict[str, Any]:
    body = args.body if args.body_file is None else _read_input(args.body_file)
    names = ("body_format", "to", "cc", "bcc", "subject", "attachments", "inline_images")
    return {"body": body, **{name: getattr(args, name) for name in names}}


def _calendar_id(sub: argparse.ArgumentParser) -> None:
    sub.add_argument("--calendar-id", default="primary", help="Calendar ID from list-calendars (default: %(default)s)")


def _event_id(sub: argparse.ArgumentParser) -> None:
    sub.add_argument("event_id", help="Event ID from list-events")
    _calendar_id(sub)


def _file_id(sub: argparse.ArgumentParser) -> None:
    sub.add_argument("file_id", help="File ID from search-files")


def _spreadsheet_id(sub: argparse.ArgumentParser) -> None:
    sub.add_argument("spreadsheet_id", help="File ID from search-files or the Sheet's URL")


def _range(sub: argparse.ArgumentParser) -> None:
    sub.add_argument("range", help="Such as 'Daily Usage!A1:F', 'Sheet1!A2', or a tab name alone")


def _read_input(path: str) -> str:
    if path == "-":
        return str(sys.stdin.read())
    return Path(path).expanduser().read_text(encoding="utf-8")


def _values(args: argparse.Namespace) -> Any:
    text = args.values if args.values_file is None else _read_input(args.values_file)
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"the values are not valid JSON: {exc}") from exc


# Commands that don't map to one function


class _Exit:
    """The result of a command that printed its own output: the exit status."""

    def __init__(self, code: int) -> None:
        self.code = code


def _configure(args: argparse.Namespace) -> None:
    destination = auth.configure(args.client_secrets)
    print(f"Saved Desktop OAuth client to {destination}")
    print(f"Next: {auth.active().auth_command}")


def _auth(args: argparse.Namespace) -> None:
    signin = auth.active()
    signin.authorize()
    print(f"Authorized {signin.email or 'a Google account'} as profile {args.profile}")


def _status(_args: argparse.Namespace) -> dict[str, Any]:
    return auth.active().status()


def _clear_auth(_args: argparse.Namespace) -> None:
    print("Removed local authorization." if auth.active().clear() else "No local authorization was present.")


def _files(args: argparse.Namespace) -> _Exit:
    return _Exit(_run_files(args))


def _run_files(args: argparse.Namespace) -> int:
    """Run a `files` command; return the exit code (0 done, 1 files failed or differ, 2 usage or manifest)."""
    if args.files_command == "init":
        try:
            created = files_sync.init(args.dir)
        except (files_sync.SyncError, OSError) as exc:
            print(exc, file=sys.stderr)
            return 2
        for path in created:
            print(f"created {path}")
        if not created:
            print(f"{args.dir} is already a binary folder")
        return 0
    try:
        folders = files_sync.find_folders(args.path)
    except files_sync.SyncError as exc:
        print(exc, file=sys.stderr)
        return 2
    if not folders:
        print(f"No {files_sync.MANIFEST} in or under {args.path}", file=sys.stderr)
        return 0
    command = args.files_command
    code = 0
    total: Counter[str] = Counter()
    for folder in folders:
        try:
            if command == "status":
                report = files_sync.status(folder)
            elif command == "pull":
                report = files_sync.pull(folder)
            else:
                report = files_sync.push(folder, dry_run=args.dry_run)
        except (files_sync.SyncError, OSError) as exc:
            print(exc, file=sys.stderr)
            code = 2
            continue
        for line in report.lines:
            print(line)
        for line in report.errors:
            print(line, file=sys.stderr)
        total.update(report.counts)
    if total["failed"] or (command == "status" and total.total()):
        code = max(code, 1)
    summary = ", ".join(f"{count} {verb}" for verb, count in total.items() if count)
    print(f"{command}: {summary or ('all files match' if command == 'status' else 'up to date')}")
    return code


if __name__ == "__main__":
    main()
