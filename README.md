# Google Tool

> [!TIP]
> This tool is one part of a larger setup. [xiaoverse-operating-model](https://github.com/shayanhoshyari/xiaoverse-operating-model)
> shows how I run life admin, projects and agent tools from one git repo of markdown, and how
> this tool fits in with the others.

A command-line tool for a personal Google account: Gmail, Google Calendar, Google Drive, and Google Sheets through Google's public APIs. It comes with a skill that teaches a coding agent (Claude Code, Codex and others that read `SKILL.md` skills) to use it, and a small Python API for scripts. The code and OAuth tokens stay on your computer; requests go directly to Google over HTTPS.

> [!NOTE]
> This is a personal project, shaped around the author's own use: a small, fixed set of commands with deliberately narrow permissions. For broader coverage, see [Google Workspace CLI](https://github.com/googleworkspace/cli), which uses a similar local OAuth setup but exposes every Google Workspace API through Google's Discovery Service.

What it can change:

- **Gmail** messages are read-only. Drafts can be created and edited, as plain text or formatted from Markdown, with attachments and pictures in the body, but are never sent; you send them from Gmail. Google has no drafts-only permission, so the authorization technically allows sending, but no command does it.
- **Unsubscribe**: one-click unsubscribe from mailing lists that support it sends a request to the sender's server, the only request that does not go to Google.
- **Calendar** commands create, update, delete, and RSVP to events. Changes to shared events and RSVPs can notify other people.
- **Drive** reads cover your whole Drive; uploads and new folders go wherever you can write, and updates and renames only touch files this app created.
- **Sheets** cells can be read in any spreadsheet you can see, and written only in spreadsheets this app created (for example an `.xlsx` uploaded with conversion).

## Install

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and your own Google Cloud OAuth client ([INSTALL.md](INSTALL.md#one-time-google-setup) walks through it). Then:

```bash
git clone https://github.com/shayanhoshyari/google-agent-tool ~/code/google-agent-tool
cd ~/code/google-agent-tool
./install
google-tool configure ~/Downloads/client_secret_....json
google-tool auth
google-tool list-events
```

`install` links the `google-tool` command into `~/.local/bin/` and the skill into the skill folders of Claude Code, Codex and Antigravity. The tool runs from the clone, so keep the folder; after a `git pull`, run `./install` again. `./uninstall` removes the links.

## Commands

`google-tool --help` lists them and `google-tool <command> --help` their flags. Output is JSON; errors go to stderr with exit status 1.

| Service | Commands |
|---|---|
| Gmail | `list-emails`, `read-email`, `read-thread`, `download-attachment`, `list-senders`, `unsubscribe-one-click`, `list-drafts`, `read-draft`, `create-draft`, `update-draft` |
| Calendar | `list-calendars`, `list-events`, `get-event`, `create-event`, `update-event`, `delete-event`, `respond-to-event` |
| Drive | `search-files`, `get-file`, `download-file`, `upload-file`, `create-folder`, `update-file` |
| Sheets | `get-spreadsheet`, `read-range`, `write-range` |
| Setup | `configure`, `auth`, `status`, `clear-auth` |

For a second Google account, sign it in under a name with `google-tool --profile work auth`, then put `--profile work` before any command.

## Agent skill

[skills/xv-google/SKILL.md](skills/xv-google/SKILL.md) tells an agent when and how to use the commands, and the rules it follows.

## Python API

For scripts that need a Google API the commands don't cover, with this tool's sign-in or one of their own ([DESIGN.md](DESIGN.md#12-python-api)):

```python
from google_tool import Client

google = Client.profile("default")
print(google.request("GET", "https://www.googleapis.com/calendar/v3/users/me/calendarList"))
```

## Binary sync CLI

`google-tool files pull` / `push` keep a folder of binaries that code needs (assets, data) in your Drive, with only a small sorted `files.toml` manifest in git. Uploads go to an app-created `Repo files (don't edit)` folder and are never changed or deleted. See [DESIGN.md](DESIGN.md#11-binary-sync-cli).

## More

- [INSTALL.md](INSTALL.md): Google Cloud setup, authorization, updates, local files, removal.
- [DESIGN.md](DESIGN.md): behavior, scopes, API calls, and security.
- [CHANGELOG.md](CHANGELOG.md): releases, including which ones add scopes.
