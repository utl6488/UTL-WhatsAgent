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
PY_TYPECHECK  := packages/shared-python/utl_shared

.DEFAULT_GOAL := help

.PHONY: help
help:
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage:\n  make \033[36m<target>\033[0m\n\nTargets:\n"} \
	  /^[a-zA-Z_-]+:.*?##/ { printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

# ---- Docker stack ---------------------------------------------------------

.PHONY: dev
dev: ## Bring the full local stack up with hot-reload overrides
	$(COMPOSE_DEV) up -d --wait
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
lint: install ## Run ruff + black --check
	uv run ruff check $(PY_SOURCES)
	uv run black --check $(PY_SOURCES)
	@echo "Node lint: not configured yet (Phase 5)"

.PHONY: format
format: install ## Auto-format Python sources
	uv run ruff check --fix $(PY_SOURCES)
	uv run black $(PY_SOURCES)

.PHONY: typecheck
typecheck: install ## Run mypy --strict
	uv run mypy $(PY_TYPECHECK)
	@echo "Node typecheck: not configured yet (Phase 5)"

.PHONY: test
test: test-unit ## Run the full test suite (unit only in Phase 1)

.PHONY: test-unit
test-unit: install ## Run unit tests
	uv run pytest

.PHONY: test-integration
test-integration: ## Integration tests (added Phase 2+)
	@echo "test-integration: not implemented yet (Phase 2+)"

.PHONY: test-e2e
test-e2e: ## Full-stack e2e tests (added Phase 5+)
	@echo "test-e2e: not implemented yet (Phase 5+)"

# ---- Migrations (Phase 2 wires the real Alembic env) ----------------------

.PHONY: migrate
migrate: ## Create a new Alembic revision. Usage: make migrate m="message"
	@echo "migrate: Alembic not initialized yet (Phase 2)"

.PHONY: migrate-up
migrate-up: ## Apply migrations (idempotent)
	@echo "migrate-up: Alembic not initialized yet (Phase 2)"

.PHONY: migrate-down
migrate-down: ## Roll back one migration
	@echo "migrate-down: Alembic not initialized yet (Phase 2)"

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
