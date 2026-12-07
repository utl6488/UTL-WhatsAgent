# UTL-WhatsAgent backend — developer entry points (uv workspace edition).
# See `backend/PLAN.md` §12 for the full command inventory.
#
# All Python work is orchestrated through `uv` (https://docs.astral.sh/uv/). A single
# `.venv` at the workspace root holds shared-python (editable) plus every dev tool. The
# api and ai-worker services are workspace members marked `package = false`, so their
# runtime deps live in the same lockfile but their source is only reachable when Python
# is invoked from their own directory (via `uv run`).
#
# Docker commands run against `infra/compose/docker-compose.yml`. `docker compose` auto-
# loads `docker-compose.override.yml` from the same directory for dev-mode overrides.

SHELL         := /bin/bash
COMPOSE_DIR   := infra/compose
COMPOSE       := docker compose -f $(COMPOSE_DIR)/docker-compose.yml
COMPOSE_DEV   := $(COMPOSE) -f $(COMPOSE_DIR)/docker-compose.override.yml

# Python tree touched by lint/format/typecheck. Extend as new services get real code.
PY_SOURCES    := packages/shared-python/utl_shared services/api/app services/ai-worker/app
# Two `app` packages live at different paths — mypy can't diff both in one run because
# the `app` module name collides. `typecheck` invokes mypy twice with disjoint targets.
PY_TYPECHECK_A := packages/shared-python/utl_shared services/api/app
PY_TYPECHECK_B := services/ai-worker/app

.DEFAULT_GOAL := help

.PHONY: help
help:
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage:\n  make \033[36m<target>\033[0m\n\nTargets:\n"} \
	  /^[a-zA-Z_-]+:.*?##/ { printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

# ---- Docker stack ---------------------------------------------------------

.PHONY: dev
dev: ## Bring the full local stack up with hot-reload overrides
	$(COMPOSE_DEV) up -d --wait
	@echo "Ensuring postgres extensions (pgcrypto, pg_trgm, pg_stat_statements)…"
	@$(COMPOSE) exec -T postgres psql -U utl -d utl -v ON_ERROR_STOP=1 -q \
	  -c "CREATE EXTENSION IF NOT EXISTS pgcrypto;" \
	  -c "CREATE EXTENSION IF NOT EXISTS pg_trgm;" \
	  -c "CREATE EXTENSION IF NOT EXISTS pg_stat_statements;" >/dev/null
	$(COMPOSE_DEV) --profile init run --rm minio-init
	@echo ""
	@echo "Stack ready. UIs:"
	@echo "  RabbitMQ    http://localhost:15672  (guest/guest)"
	@echo "  MinIO       http://localhost:9001   (minioadmin/minioadmin)"
	@echo "  Jaeger      http://localhost:16686"
	@echo "  Prometheus  http://localhost:9090"
	@echo "  Grafana     http://localhost:3001   (admin/admin)"
	@echo "  Mailhog     http://localhost:8025"

.PHONY: down
down: ## Stop and remove containers
	$(COMPOSE_DEV) down

.PHONY: reset
reset: ## Stop containers AND drop persistent volumes (destructive)
	$(COMPOSE_DEV) down -v

.PHONY: logs
logs: ## Tail logs for all services
	$(COMPOSE_DEV) logs -f --tail=100

.PHONY: ps
ps: ## Show container status
	$(COMPOSE) ps

# ---- Python quality gates -------------------------------------------------

.PHONY: install
install: ## Sync the uv workspace venv (all packages + dev group)
	uv sync --all-packages --all-groups

.PHONY: lock
lock: ## Regenerate uv.lock without installing
	uv lock

.PHONY: lint
lint: install ## Run ruff + black --check (Python) + Node lint
	uv run ruff check $(PY_SOURCES)
	uv run black --check $(PY_SOURCES)
	@echo "Node lint: run \`make node-lint\` (blocking wiring lands in Phase 14 CI)"

.PHONY: format
format: install ## Auto-format Python sources
	uv run ruff check --fix $(PY_SOURCES)
	uv run black $(PY_SOURCES)

.PHONY: typecheck
typecheck: install node-install ## Run mypy --strict + Node tsc
	uv run mypy $(PY_TYPECHECK_A)
	uv run mypy $(PY_TYPECHECK_B)
	$(MAKE) node-typecheck

.PHONY: test
test: test-unit test-worker node-test ## Run Python (api + ai-worker) + Node test suites

.PHONY: test-unit
test-unit: install ## Run shared-python + api unit tests
	uv run pytest

.PHONY: test-worker
test-worker: install ## Run ai-worker unit tests (separate module namespace)
	cd services/ai-worker && uv run pytest tests

# ---- Node workspace (@utl/shared-node + @utl/whatsapp-gateway) -----------
# npm workspaces at the backend root; run through `npm run --workspaces`.

.PHONY: node-install
node-install: ## Install Node workspace deps
	npm install

.PHONY: node-lint
node-lint: node-install ## eslint on all Node workspaces
	npm run lint --workspaces --if-present

.PHONY: node-typecheck
node-typecheck: node-install ## tsc --noEmit on all Node workspaces
	npm run typecheck --workspaces --if-present

.PHONY: node-test
node-test: node-install ## vitest on all Node workspaces
	npm run test --workspaces --if-present

.PHONY: test-integration
test-integration: ## Integration tests (added Phase 2+)
	@echo "test-integration: not implemented yet (Phase 2+)"

.PHONY: test-e2e
test-e2e: ## Full-stack e2e tests (added Phase 5+)
	@echo "test-e2e: not implemented yet (Phase 5+)"

# ---- Migrations -----------------------------------------------------------
# Alembic lives at `migrations/` and reads DATABASE_URL from the environment (see
# migrations/env.py). Overriding `DATABASE_URL` on the command line targets a scratch
# database — useful for tests: `DATABASE_URL=... make migrate-up`.

ALEMBIC := uv run alembic -c migrations/alembic.ini

.PHONY: migrate
migrate: install ## Create a new Alembic revision. Usage: make migrate m="message"
	@if [ -z "$(m)" ]; then echo "usage: make migrate m=\"message\"" >&2; exit 2; fi
	$(ALEMBIC) revision --autogenerate -m "$(m)"

.PHONY: migrate-up
migrate-up: install ## Apply all pending migrations (idempotent)
	$(ALEMBIC) upgrade head

.PHONY: migrate-down
migrate-down: install ## Roll back one migration
	$(ALEMBIC) downgrade -1

.PHONY: migrate-current
migrate-current: install ## Show current DB revision
	$(ALEMBIC) current

.PHONY: migrate-history
migrate-history: install ## Show migration history
	$(ALEMBIC) history --verbose

# ---- Seed / shells --------------------------------------------------------

.PHONY: seed
seed: ## Populate demo tenant / users / KB / prompts (Phase 4+)
	@echo "seed: seed script lives at infra/scripts/seed_data.py (added Phase 4)"

.PHONY: shell-api
shell-api: ## Interactive shell in the api container
	$(COMPOSE_DEV) exec api bash

.PHONY: shell-worker
shell-worker: ## Interactive shell in the ai-worker container
	$(COMPOSE_DEV) exec ai-worker bash

.PHONY: shell-gateway
shell-gateway: ## Interactive shell in the whatsapp-gateway container
	$(COMPOSE_DEV) exec whatsapp-gateway sh

.PHONY: psql
psql: ## Open a psql session against the dev database
	$(COMPOSE) exec postgres psql -U utl -d utl

.PHONY: clean
clean: ## Remove venv, caches, and generated files (destructive)
	rm -rf .venv .mypy_cache .ruff_cache .pytest_cache
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
