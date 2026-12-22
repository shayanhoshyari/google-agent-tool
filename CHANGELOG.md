# Changelog

## 0.14.0 - 2026-12-21

- Breaking: shorter output. Each item of a list is on its own line with no indentation, and `null`, false flags and empty lists are left out, so a missing flag means false.
- Breaking: events drop `html_link` and `updated`, and show `status`, time zones, `organizer` and `creator` only when they are out of the ordinary. `list-calendars` drops `background_color` and `selected`.
- Breaking: `unsubscribe` says `one_click: true` instead of giving the one-click URL and the fallbacks; `unsubscribe-one-click` gives the fallbacks as `other_methods` when it fails.
- Breaking: messages drop `internal_date`, and `snippet` where there is a body; `create-draft` and `update-draft` no longer repeat the body. Files show `owners` only when someone else owns them.
- Breaking: `query`, `result_size_estimate`, `calendar_id` in `list-events`, `render`, a tab's `index`, and `granted_scopes` and `access_token_expires_at` in `status` are gone.

## 0.13.0 - 2026-12-19

- `create-event` and `update-event` take `--alert-minutes N`: one popup alert N minutes before the start (0 is at the start) instead of the calendar's default alerts. Events show their own alerts as `alert_minutes`. No new scopes.

## 0.12.1 - 2026-12-16

- Fix: `upload-file` and `files push` look up their app folders only among folders the account owns. Before, with no cached folder ID, they could pick another account's app folder shared with this one, and uploads failed with a 403.

## 0.12.0 - 2026-12-16

- `create-draft` and `update-draft` take `--inline-images`: local PNG, JPEG or GIF files shown in a Markdown body as `![alt](cid:name.jpg)`, or `![alt|180](cid:name.jpg)` for a width of 180 pixels. They stay in the email after the draft is edited and sent from Gmail. A Markdown body that names a `cid:` image not supplied or in the draft is now refused. No new scopes.

## 0.11.0 - 2026-12-16

- Breaking: the MCP server is gone. Every tool is now a command of the same name with dashes (`list_emails` is `google-tool list-emails`), and the new `xv-google` skill teaches an agent to use them. `install` links the skill and no longer registers a server. Remove the old registration once: `claude mcp remove -s user google-mcp`, `codex mcp remove google-mcp`, `agy mcp remove google-mcp`.
- Profiles: `google-tool --profile <name> <command>` uses another Google account; without it the profile is `default`. `auth` shows Google's account picker.
- Breaking: tokens move into `profiles/<name>/` in the state folder; `client_secrets.json` stays. To keep your sign-in: `cd ~/.local/state/google-tool && mkdir -p -m 700 profiles/default && mv state.json drive.json profiles/default/` (`drive.json` may not exist).
- New Python API: `from google_tool import Client, AuthError, GoogleAPIError`. Everything else in the package is internal and may change.
- Local paths may be relative to the current directory. Draft bodies and sheet rows can come from a file or stdin (`--body-file`, `--values-file`).

## 0.10.0 - 2026-12-07

- Breaking: the command is now `google-tool` (was `google-mcp`), for both the CLI and `google-tool serve`. The MCP server keeps its registered name `google-mcp`, so tool names do not change.
- Breaking: OAuth files move from `~/.claude/google_mcp/config/` to `$XDG_STATE_HOME/google-tool/` (default `~/.local/state/google-tool/`); `GOOGLE_TOOL_STATE_DIR` overrides it (was `GOOGLE_MCP_CONFIG_DIR`). Move `client_secrets.json`, `state.json`, and `drive.json` there, or run `configure` and `auth` again (without `drive.json`, the app folders are found again by their marker).
- Breaking: `./install` replaces `make install`. The tool now runs from the clone (`bin/google-tool`, through `uv run`) instead of a standalone venv. `install` links the command into `~/.local/bin/` and registers `google-mcp` with Claude Code, Codex and Antigravity; Cursor and OpenCode are no longer registered. `./uninstall` undoes it. To upgrade, remove the old `google-mcp` entries from Cursor and OpenCode if you used them, run `./install`, then delete `~/.claude/google_mcp/`.
- Manifests that `files` writes name `google-tool files` in their header comment.
- The Python package is `google_tool` (was `google_mcp`) and the distribution `google-tool` (was `xiaoverse-google-mcp`); scripts that depend on it through a path source update both names. Downloads without `path` go to `$TMPDIR/google-tool/` (was `$TMPDIR/google_mcp/`). The Drive marker `appProperties` key stays `google_mcp`, so existing app-created files and folders keep working.

## 0.9.0 - 2026-11-30

- New Drive tool `create_folder(name, parent_id?)`: finds a folder of that name in the parent or creates one (marked `created_by_app`), returning `existed`. The parent defaults to `Agent uploads (don't edit)`; a shortcut, non-folder, or trashed parent is refused before any write. No new scopes.

## 0.8.0 - 2026-11-29

- `create_draft` and `update_draft` take `body_format: "markdown"`: the draft gets an HTML part rendered from the Markdown (bold, links, lists, headings) next to the Markdown source as plain text. Raw HTML in the Markdown shows as text. Default stays plain text. No new scopes.

## 0.7.0 - 2026-11-29

- New Sheets tools: `get_spreadsheet` (tabs and grid sizes), `read_range` (as shown, formulas, or raw values; 10,000-cell cap) on any Sheet the user can see, and `write_range` (as if typed, so formulas and dates work) on Sheets the app created. A write past a tab's grid adds the rows or columns first. No new scopes; enable the Google Sheets API in the Cloud project once.
- `update_file` takes `name` to rename an app-created file, with or without new contents; `path` is now optional.
- The two app folders are created as `Agent uploads (don't edit)` (was `mcp_default`) and `Repo files (don't edit)` (was `google_mcp_files`), to say they are link targets, not working folders. Both are found by ID and marker, so existing folders keep working under any name.

## 0.6.0 - 2026-11-16

- New `google-mcp files init|status|pull|push`: keep folders of binaries in Drive, tracked in git by a sorted `files.toml` manifest. Blobs go to an app-created `google_mcp_files` folder, are found by a `sha256` app property, and are never updated or deleted. No new scopes.
- Breaking: the MCP server runs only as `google-mcp serve`; bare `google-mcp` prints help. Re-run `make install` to update the Claude Code, Cursor, Codex, and OpenCode registrations.
- `drive.json` holds both app folder IDs.

## 0.5.3 - 2026-11-10

- `download_file` exports a Google Sheet as XLSX with every tab, instead of CSV of the first tab only.

## 0.5.2 - 2026-10-28

- HTML-only email bodies keep link targets as `[text](url)` instead of dropping them. Entities are decoded once, so URLs such as `?a=1&copy=2` are no longer mangled.

## 0.5.1 - 2026-10-28

- `list_senders` rows add `unsubscribe_message_id`, the message the `unsubscribe` value came from; `unsubscribe_one_click` now points at it instead of `latest_message_id`, which may have no header.
- Out-of-range `max_messages` in `list_senders` and `read_thread` is reported under its own name instead of `max_results`.

## 0.5.0 - 2026-10-28

- Unsubscribe: `list_emails`, `read_email`, and `read_thread` return a parsed `unsubscribe` field from `List-Unsubscribe` / `List-Unsubscribe-Post`.
- New `list_senders` groups recent mail by sender with counts, labels, and unsubscribe methods.
- New `unsubscribe_one_click` POSTs the RFC 8058 one-click unsubscribe to the URL in a message's own header. This is the server's only request outside Google. No new scopes.
- Add offline tests (`tests/`, `make test`) with `pytest` in the dev extra.

## 0.4.0 - 2026-10-22

- Gmail attachments: `read_email`, `read_thread`, and the new `read_draft` list attachments; the new `download_attachment` saves one to local disk.
- Drafts can attach local files (`attachments`, 25 MB total). `update_draft` keeps existing attachments, replaces one when a new file has the same name, and drops named ones with `remove_attachments`; it no longer refuses drafts with attachments.
- Drafts are saved through Gmail's media upload endpoint. No new scopes.
- Move the shared local path helpers out of `drive.py` into `local_files.py`.

## 0.3.0 - 2026-10-22

- Add Gmail drafts: `list_drafts`, `create_draft` (optionally threaded as a reply), and `update_draft`. Nothing is ever sent.
- Add the `gmail.compose` scope; run `google-mcp auth` once after upgrading.

## 0.2.0 - 2026-10-04

- Add Google Drive: `search_files`, `get_file`, `download_file` (exports Docs, Sheets, Slides, and Drawings), `upload_file`, and `update_file`.
- Drive reads cover the whole Drive; uploads and updates touch only files the app created (`drive.file`). Uploads default to an app-created `mcp_default` folder.
- Add `drive.readonly` and `drive.file` scopes; run `google-mcp auth` once after upgrading. `google-mcp status` now lists granted and missing scopes.
- Consolidate `src/DESIGN.md` and `HOW_IT_WORKS.md` into a root `DESIGN.md`.

## 0.1.0 - 2026-09-27

- Add local Desktop OAuth with PKCE and secure token storage.
- Add read-only Gmail message and thread tools.
- Add Google Calendar read, create, update, delete, and RSVP tools.
- Add standalone Claude Code/Cursor installation and personal-account setup documentation.
