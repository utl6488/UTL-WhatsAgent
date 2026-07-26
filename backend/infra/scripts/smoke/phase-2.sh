#!/usr/bin/env bash
# Phase 2 smoke test — verifies the Alembic tree applies cleanly, is idempotent,
# and seeds the expected reference data.
#
# Assumes `make dev` (Phase 1) has already been run — this script only touches the
# database. Run from `backend/`. Exits non-zero on any failure.

set -euo pipefail

cd "$(dirname "$0")/../../.."

COMPOSE="docker compose -f infra/compose/docker-compose.yml"
PSQL="$COMPOSE exec -T postgres psql -U utl -d utl -tAX"

echo "==> Applying migrations (first pass)"
make migrate-up

echo ""
echo "==> Current revision"
make migrate-current

echo ""
echo "==> Applying migrations again — must be a no-op (idempotency check)"
make migrate-up

echo ""
echo "==> Verifying core tables exist"
EXPECTED_TABLES=(
  billing_plans companies users permissions roles
  role_permissions user_roles refresh_tokens audit_logs webhook_events
)
for tbl in "${EXPECTED_TABLES[@]}"; do
  echo -n "  - $tbl ... "
  if [ "$($PSQL -c "SELECT to_regclass('public.$tbl') IS NOT NULL")" = "t" ]; then
    echo "ok"
  else
    echo "MISSING"
    exit 1
  fi
done

echo ""
echo "==> Verifying seed counts"
PERM_COUNT=$($PSQL -c "SELECT count(*) FROM permissions")
ROLE_COUNT=$($PSQL -c "SELECT count(*) FROM roles WHERE company_id IS NULL AND is_system")
PLAN_COUNT=$($PSQL -c "SELECT count(*) FROM billing_plans")
echo "  permissions:      $PERM_COUNT (expected >= 20)"
echo "  system roles:     $ROLE_COUNT (expected 4: owner/admin/agent/viewer)"
echo "  billing plans:    $PLAN_COUNT (expected 4: free/starter/growth/enterprise)"

[ "$PERM_COUNT" -ge 20 ]  || { echo "unexpected permission count"; exit 1; }
[ "$ROLE_COUNT" = "4" ]   || { echo "unexpected system role count"; exit 1; }
[ "$PLAN_COUNT" = "4" ]   || { echo "unexpected billing plan count"; exit 1; }

echo ""
echo "==> Verifying owner role has every permission"
OWNER_PERMS=$($PSQL -c "\
  SELECT count(*) FROM role_permissions rp \
  JOIN roles r ON r.id = rp.role_id \
  WHERE r.company_id IS NULL AND r.name = 'owner'")
[ "$OWNER_PERMS" = "$PERM_COUNT" ] || {
  echo "owner has $OWNER_PERMS perms but there are $PERM_COUNT total"; exit 1
}
echo "  owner role → $OWNER_PERMS permissions (matches catalog)"

echo ""
echo "==> Phase 2 smoke test passed."
