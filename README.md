# Google MCP

> [!TIP]
> This tool is one part of a larger setup. [xiaoverse-operating-model](https://github.com/shayanhoshyari/xiaoverse-operating-model)
> shows how I run life admin, projects and agent tools from one git repo of markdown, and how
> this tool fits in with the others.

A local MCP server for a personal Google account: Gmail, Google Calendar, Google Drive, and Google Sheets through Google's public APIs. The code and OAuth tokens stay on your computer; requests go directly to Google over HTTPS.

> [!NOTE]
> This is a personal project, shaped around the author's own use: a small, fixed set of tools with deliberately narrow permissions. For broader coverage, see [Google Workspace CLI](https://github.com/googleworkspace/cli), which uses a similar local OAuth setup but exposes every Google Workspace API through Google's Discovery Service.

What it can change:

- **Gmail** messages are read-only. Drafts can be created and edited, as plain text or formatted from Markdown, with attachments, but are never sent; you send them from Gmail. Google has no drafts-only permission, so the authorization technically allows sending, but no tool does it.
- **Unsubscribe**: one-click unsubscribe from mailing lists that support it sends a request to the sender's server, the only request that does not go to Google.
- **Calendar** tools create, update, delete, and RSVP to events. Changes to shared events and RSVPs can notify other people.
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
```

`install` links the `google-tool` command into `~/.local/bin/` and registers the MCP server `google-mcp` with Claude Code, Codex and Antigravity, whichever are installed. The tool runs from the clone, so keep the folder; after a `git pull`, run `./install` again. `./uninstall` removes the link and the registrations. Restart your MCP client after installing.

## Tools

- Gmail: `list_emails`, `read_email`, `read_thread`, `download_attachment`, `list_senders`, `unsubscribe_one_click`, `list_drafts`, `read_draft`, `create_draft`, `update_draft`
- Calendar: `list_calendars`, `list_events`, `get_event`, `create_event`, `update_event`, `delete_event`, `respond_to_event`
- Drive: `search_files`, `get_file`, `download_file`, `upload_file`, `create_folder`, `update_file`
- Sheets: `get_spreadsheet`, `read_range`, `write_range`

## Binary sync CLI

`google-tool files pull` / `push` keep a folder of binaries that code needs (assets, data) in your Drive, with only a small sorted `files.toml` manifest in git. Uploads go to an app-created `Repo files (don't edit)` folder and are never changed or deleted. See [DESIGN.md](DESIGN.md#11-binary-sync-cli).

## More

- [INSTALL.md](INSTALL.md): Google Cloud setup, authorization, updates, local files, removal.
- [DESIGN.md](DESIGN.md): tool behavior, scopes, API calls, and security.
- [CHANGELOG.md](CHANGELOG.md): releases, including which ones add scopes.
