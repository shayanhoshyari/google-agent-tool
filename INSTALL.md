# Install and maintenance

## One-time Google setup

You need your own Google Cloud OAuth client. This works with a personal `@gmail.com` account and does not require Google Workspace Developer Preview access.

1. Open [Google Cloud Console](https://console.cloud.google.com/) and create or select a project.
2. In **APIs & Services → Library**, enable **Gmail API**, **Google Calendar API**, **Google Drive API**, and **Google Sheets API**. The Sheets API needs no extra scope; until it is enabled, the Sheets commands say so.
3. Open **Google Auth Platform** (or **APIs & Services → OAuth consent screen**, depending on the current Console UI).
4. Configure the app for **External** users and leave it in **Testing** mode. Add your personal Gmail address under **Test users**, and the address of every other account you will use.
5. Add these scopes to the consent configuration (what each is for: [DESIGN.md](DESIGN.md#4-oauth-scopes)):
   - `https://www.googleapis.com/auth/gmail.readonly`
   - `https://www.googleapis.com/auth/gmail.compose`
   - `https://www.googleapis.com/auth/calendar.calendarlist.readonly`
   - `https://www.googleapis.com/auth/calendar.events`
   - `https://www.googleapis.com/auth/drive.readonly`
   - `https://www.googleapis.com/auth/drive.file`
6. Open **Clients/Credentials**, create an **OAuth client ID**, choose **Desktop app**, and download its JSON file.
7. Keep that JSON private. Do not put it in this repository.

Google may show an unverified-app warning for your private Testing app. Continue only when the screen shows the Cloud project you created and the Gmail account you added as a test user. In Testing mode the authorization expires after seven days, so weekly reauthorization is expected.

## Install and authorize

You need [uv](https://docs.astral.sh/uv/getting-started/installation/). Clone the repository somewhere it can stay and run `install`:

```bash
git clone https://github.com/shayanhoshyari/google-agent-tool ~/code/google-agent-tool
cd ~/code/google-agent-tool
./install
```

`install` links `bin/google-tool` into `~/.local/bin/` (which should be on your `PATH`) and `skills/xv-google/` into `~/.claude/skills/` (Claude Code), `~/.agents/skills/` (Codex) and `~/.gemini/config/skills/` (Antigravity). `bin/google-tool` runs the command straight from the clone with `uv run`, so keep the folder; the first run builds `.venv/` there.

Then configure and authorize:

```bash
google-tool configure ~/Downloads/client_secret_....json
google-tool auth
google-tool status
```

`auth` opens Google in your browser and listens briefly on a random `127.0.0.1` port for Google's callback. Re-run `auth` whenever Google says the authorization has expired.

## More than one account

Each Google account is a profile. The commands above set up the one named `default`. To add another, make sure its address is a test user, then sign it in under a name of lowercase letters, digits and dashes, picking the right account in the browser:

```bash
google-tool --profile work auth
google-tool --profile work list-emails
```

The OAuth client is shared, so `configure` runs only once.

## Updates

`git pull`, then re-run `./install`, which changes only what differs. OAuth files live in their own folder (see [local files](#local-files)) and survive updates. When a release adds scopes (see [CHANGELOG.md](CHANGELOG.md)), add them to the consent screen and run `auth` once; until then `status` lists them under `missing_scopes` and the affected commands report that access is not authorized.

## Local files

OAuth files live in `~/.local/state/google-tool/`, under `$XDG_STATE_HOME` when set, or in `$GOOGLE_TOOL_STATE_DIR` when that is set:

- `client_secrets.json`: the OAuth client, shared by all profiles
- `profiles/<name>/state.json`: a profile's OAuth state and refresh token
- `profiles/<name>/drive.json`: its Drive folder IDs (`Agent uploads (don't edit)`, `Repo files (don't edit)`)

The folders and files are created with restrictive permissions.

## Removal

To remove a profile's local authorization only:

```bash
google-tool clear-auth                  # or: google-tool --profile work clear-auth
```

To revoke Google's copy of the grant, remove the app under your Google Account's third-party connections. To uninstall completely, run `./uninstall` in the clone, which removes the `google-tool` and skill links, then delete the clone and `~/.local/state/google-tool/`.
