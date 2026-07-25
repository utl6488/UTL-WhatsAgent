#!/usr/bin/env bash
# Phase 1 smoke test — verifies scaffold + local stack come up healthy.
# Run from `backend/`. Exits non-zero on any failure.

set -euo pipefail

cd "$(dirname "$0")/../../.."

echo "==> Bringing up local stack (docker compose up -d --wait)"
make dev

echo ""
echo "==> Container status"
docker compose -f infra/compose/docker-compose.yml ps

echo ""
echo "==> Verifying each dependency answers"

check() {
  local name="$1"; shift
  echo -n "  - $name ... "
  if "$@" >/dev/null 2>&1; then
    echo "ok"
  else
    echo "FAIL"
    return 1
  fi
}

check postgres      docker compose -f infra/compose/docker-compose.yml exec -T postgres pg_isready -U utl
check redis         docker compose -f infra/compose/docker-compose.yml exec -T redis redis-cli ping
check rabbitmq      docker compose -f infra/compose/docker-compose.yml exec -T rabbitmq rabbitmq-diagnostics -q ping
check qdrant        curl -fsS http://localhost:6333/readyz
check minio         curl -fsS http://localhost:9000/minio/health/live
check jaeger        curl -fsS http://localhost:16686/
check prometheus    curl -fsS http://localhost:9090/-/ready
check grafana       curl -fsS http://localhost:3001/api/health
check mailhog       curl -fsS http://localhost:8025/

echo ""
echo "==> Phase 1 smoke test passed."
