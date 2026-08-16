SHELL := /bin/bash
.DEFAULT_GOAL := help

.PHONY: help bootstrap setup models find-pymss-model doctor start run stop restart status logs test validate lint format smoke smoke-generate clean-runtime clean-output

help:
	@printf '%s\n' \
	  'make bootstrap       - install dependencies, clone pinned ACE-Step; no model download' \
	  'make models          - download ACE-Step XL + 4B LM + chosen pymss model' \
	  'make find-pymss-model - locate an existing exact checkpoint on this Mac' \
	  'make setup           - bootstrap then models' \
	  'make doctor          - verify architecture, commands, envs, models and services' \
	  'make start           - start ACE-Step API and the local workbench' \
	  'make run             - alias for make start (also used by start_workbench.command)' \
	  'make stop            - stop both services' \
	  'make restart         - stop then start' \
	  'make status          - show process and HTTP status' \
	  'make logs            - tail both service logs' \
	  'make test            - run unit tests' \
	  'make validate        - shell syntax, Python compile, tests, JS syntax' \
	  'make lint            - ruff check' \
	  'make format          - ruff format and fix safe lint issues' \
	  'make smoke           - HTTP health and model-list checks only' \
	  'make smoke-generate  - submit one 10-second ACE-Step draft job' \
	  'make clean-runtime   - remove PIDs and transient logs only' \
	  'make clean-output    - remove output only after explicit confirmation'

bootstrap:
	./scripts/bootstrap_macos.sh --yes --skip-models

models:
	./scripts/download_models.sh

find-pymss-model:
	./scripts/find_pymss_model.sh

setup:
	./scripts/bootstrap_macos.sh --yes

doctor:
	./scripts/doctor.sh

start:
	./scripts/start_all.sh

run: start

stop:
	./scripts/stop_all.sh

restart: stop start

status:
	./scripts/status.sh

logs:
	@mkdir -p logs
	@touch logs/acestep-api.log logs/workbench.log
	tail -n 100 -f logs/acestep-api.log logs/workbench.log

test:
	@test -x .venv-app/bin/python || { echo 'Run make bootstrap first.'; exit 1; }
	.venv-app/bin/python -m pytest -q

validate:
	bash -n scripts/*.sh
	@test -x .venv-app/bin/python || { echo 'Run make bootstrap first.'; exit 1; }
	.venv-app/bin/python -m compileall -q workbench tools scripts
	.venv-app/bin/python -m pytest -q
	@if command -v node >/dev/null 2>&1; then node --check workbench/static/app.js; else echo 'node not installed; JS syntax check skipped'; fi

lint:
	@test -x .venv-app/bin/ruff || { echo 'Run make bootstrap first.'; exit 1; }
	.venv-app/bin/ruff check workbench tools scripts tests

format:
	@test -x .venv-app/bin/ruff || { echo 'Run make bootstrap first.'; exit 1; }
	.venv-app/bin/ruff format workbench tools scripts tests
	.venv-app/bin/ruff check --fix workbench tools scripts tests

smoke:
	@test -x .venv-app/bin/python || { echo 'Run make bootstrap first.'; exit 1; }
	.venv-app/bin/python scripts/smoke_test.py

smoke-generate:
	@test -x .venv-app/bin/python || { echo 'Run make bootstrap first.'; exit 1; }
	.venv-app/bin/python scripts/smoke_test.py --generate

clean-runtime:
	rm -rf .run
	rm -f logs/*.log

clean-output:
	@read -r -p 'Delete all files under output/? [y/N] ' answer; \
	[[ "$$answer" == 'y' || "$$answer" == 'Y' ]] && rm -rf output/* || true
