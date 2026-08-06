#!/usr/bin/env bash
# Bring down docker infra + kill any leftover dev processes.
#
# Usage:
#   ./stop.sh          # stop containers, keep volumes (safe default)
#   ./stop.sh --reset  # ALSO drop persistent volumes (destroys DB data)

set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ -t 1 ]; then
  C_RESET=$'\033[0m'; C_BOLD=$'\033[1m'
  C_YELLOW=$'\033[33m'; C_GREEN=$'\033[32m'
else
  C_RESET=""; C_BOLD=""; C_YELLOW=""; C_GREEN=""
fi

step() { printf "%s==>%s %s\n" "${C_BOLD}${C_YELLOW}" "${C_RESET}" "$*"; }
ok()   { printf "%sok%s %s\n" "${C_GREEN}" "${C_RESET}" "$*"; }

# Kill any lingering dev.sh child processes by pattern.
step "killing leftover dev processes"
pkill -f "uvicorn app.main:app" 2>/dev/null || true
pkill -f "python -m app.entrypoint" 2>/dev/null || true
pkill -f "tsx watch src/main.ts" 2>/dev/null || true
pkill -f "next dev" 2>/dev/null || true
pkill -f "next-server" 2>/dev/null || true

# Free any lingering dev ports. `lsof` is universal on Kali; if a previous
# run orphaned a process we'll never find it by name, but we can find it by
# the port it's holding.
for port in 3000 8000 8080; do
  pids="$(lsof -tiTCP:${port} -sTCP:LISTEN 2>/dev/null || true)"
  if [ -n "${pids}" ]; then
    printf "  freeing port %s (pids: %s)\n" "${port}" "${pids}"
    # shellcheck disable=SC2086
    kill -TERM ${pids} 2>/dev/null || true
    sleep 1
    # shellcheck disable=SC2086
    kill -KILL ${pids} 2>/dev/null || true
  fi
done

# Only touch docker if the daemon is reachable — otherwise there's nothing to
# stop and we shouldn't return a scary error.
if ! docker info >/dev/null 2>&1; then
  ok "docker daemon not running — nothing to stop."
  exit 0
fi

case "${1:-}" in
  --reset)
    step "stopping containers AND dropping volumes (destructive)"
    ( cd "${ROOT}/backend" && make reset )
    ;;
  "")
    step "stopping docker containers (volumes preserved)"
    ( cd "${ROOT}/backend" && make down )
    ;;
  *)
    echo "unknown flag: $1  (use --reset to also drop volumes)" >&2
    exit 2
    ;;
esac

ok "stopped."
