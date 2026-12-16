# Description

`google-tool`: Gmail, Google Calendar, Drive and Sheets from the command line, with a skill for
agents and a small Python API for scripts.

# Boundaries

- `DESIGN.md`: the source of truth for behavior, scopes and security.
- `skills/xv-google/SKILL.md`: what an agent needs to use the commands.
- `skills/xv-binary-files/`: how xiaoverse keeps binaries out of git. Not published.
- `README.md`, `INSTALL.md`: for people. They link to `DESIGN.md` instead of repeating it.
- `src/google_tool/`: `__main__.py` is the command line, `auth.py` profiles and sign-in,
  `google_api.py` the HTTP calls, then one module per service. Only the names `__init__.py` exports
  are public ([Python API](DESIGN.md#12-python-api)).
- `scripts/publish.py`: what `make publish` runs. Not published.
- `tests/`: offline, with their own temporary state folder.
- `plans/`: one `NN-slug.md` per piece of new work, numbered after the last one. A finished plan gets
  a status line at the top and moves to `plans/archive/`, which live files never link into. Not
  published.
- `~/.local/state/google-tool/`: the OAuth client and tokens. They never go in the repo, and token
  values are never printed.

# Guidelines

- Change `DESIGN.md` first, then the code, the `xv-google` skill and the user docs.
- Ask the user before widening what the tool can do: sending mail, deleting, new scopes, or requests
  outside Google beyond `unsubscribe-one-click`. `files` only ever adds to its own Drive folder. See
  [scopes](DESIGN.md#4-oauth-scopes) and [security](DESIGN.md#9-security-and-data-flow).
- Run `make lint` and `make test` before handing off, and `make dev` after changing dependencies.
- A user-visible change gets a `CHANGELOG.md` entry and a version bump in `pyproject.toml`.
- `make publish` mirrors this folder to the public repo `shayanhoshyari/google-agent-tool`; xiaoverse
  is the source of truth. Keep everything published free of personal emails, IDs and other personal
  details, tests included.
