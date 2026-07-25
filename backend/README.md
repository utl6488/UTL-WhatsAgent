# UTL-WhatsAgent Backend

Monorepo for the three long-running backend services (`api`, `whatsapp-gateway`,
`ai-worker`) plus shared Python/Node packages. Architectural detail lives in
[`PLAN.md`](./PLAN.md); phase-by-phase task tracking lives in [`TASKS.md`](./TASKS.md).

## Layout

```
backend/
  pyproject.toml            # uv workspace root (virtual)
  uv.lock                   # single lockfile for the whole Python side
  .venv/                    # workspace venv (created by `uv sync`)
  packages/
    shared-python/          # utl-shared — editable workspace member
    shared-node/            # Node types + helpers (Phase 5+)
  services/
    api/                    # utl-api      — workspace member, `package = false`
    ai-worker/              # utl-ai-worker — workspace member, `package = false`
    whatsapp-gateway/       # Node.js Fastify service (not in uv workspace)
  migrations/               # Alembic (Phase 2)
  infra/                    # docker-compose, prometheus, grafana, otel, scripts
  tests/                    # cross-service e2e + load
```

See `PLAN.md` §2 for the full canonical tree.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) `>= 0.8`  (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
- Docker (with `docker compose` v2)
- Python 3.12 (uv will download it automatically if absent)
- GNU make

## Quick start

```bash
cd backend
make install    # uv sync --all-packages --all-groups → creates .venv
make dev        # bring up postgres + redis + rabbit + qdrant + minio + otel + jaeger + prom + grafana + mailhog
make test       # uv run pytest
make lint       # uv run ruff check + black --check
make typecheck  # uv run mypy --strict
make down       # stop containers (keep volumes)
make reset      # stop AND drop volumes
```

Run any Python command in the workspace with `uv run <cmd>` (no need to activate the venv).

Local UIs after `make dev`:

| Service     | URL                                    |
|-------------|----------------------------------------|
| RabbitMQ    | http://localhost:15672 (guest/guest)   |
| MinIO       | http://localhost:9001 (minioadmin x2)  |
| Jaeger      | http://localhost:16686                 |
| Prometheus  | http://localhost:9090                  |
| Grafana     | http://localhost:3001 (admin/admin)    |
| Mailhog     | http://localhost:8025                  |

## uv workspace notes

- The root `pyproject.toml` declares three workspace members and one dev dependency
  group. All Python tool config (ruff, black, mypy, pytest) lives there so every package
  shares the same rules.
- `packages/shared-python` builds as a wheel and is installed editably in the venv, so
  `import utl_shared.foo` works everywhere.
- `services/api` and `services/ai-worker` are declared `[tool.uv] package = false` —
  uv tracks their runtime deps in the shared lockfile but does **not** put them in
  site-packages. This prevents the two services' top-level `app` module from colliding
  in the shared venv. Services are run from their own directory via `uv run` (dev) or
  the Dockerfile's `WORKDIR` (prod).
- `uv.lock` is committed to git.

## Phase status

- **Phase 1** (this): repo scaffold, docker-compose stack, uv workspace with
  shared-python (settings + JSON logging), Makefile, CI (lint + typecheck + tests),
  placeholder service Dockerfiles.
- Later phases add Alembic + models, auth, admin APIs, the gateway, the LangGraph
  worker, and so on.
