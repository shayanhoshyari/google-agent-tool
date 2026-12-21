UV := $(shell command -v uv 2>/dev/null)

.PHONY: dev auth status lint test publish _check_uv

dev: _check_uv
	$(UV) sync --extra dev

auth: _check_uv
	$(UV) run google-tool auth

status: _check_uv
	$(UV) run google-tool status

lint: _check_uv
	$(UV) run --locked --extra dev ruff check .
	$(UV) run --locked --extra dev ruff format --check .
	$(UV) run --locked --extra dev ty check src/ scripts/install.py

test: _check_uv
	$(UV) run --extra dev pytest -q tests/

publish: _check_uv
	$(UV) run --script scripts/publish.py

_check_uv:
ifndef UV
	$(error uv not found. Install it from https://docs.astral.sh/uv/getting-started/installation/)
endif
