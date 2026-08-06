#!/usr/bin/env bash
# One-command local dev: docker infra + migrations + api + ai-worker + gateways + frontend.
#
# Usage:
#   ./dev.sh              # start everything (default)
#   ./dev.sh --no-qr      # skip whatsapp-qr-gateway
#   ./dev.sh --no-cloud   # skip whatsapp-gateway (Cloud API)
#   ./dev.sh --no-worker  # skip ai-worker
#   ./dev.sh --no-infra   # assume docker infra is already running
#
# Ctrl+C stops every service this script started. Docker containers keep
# running so you don't pay the startup tax on the next run — use `./stop.sh`
# if you want to bring them down too.

set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="${ROOT}/.dev-logs"
mkdir -p "${LOG_DIR}"

# ---- flags ----------------------------------------------------------------

RUN_INFRA=1
RUN_WORKER=1
RUN_CLOUD_GATEWAY=1
RUN_QR_GATEWAY=1

for arg in "$@"; do
  case "$arg" in
    --no-infra)   RUN_INFRA=0 ;;
    --no-worker)  RUN_WORKER=0 ;;
    --no-cloud)   RUN_CLOUD_GATEWAY=0 ;;
    --no-qr)      RUN_QR_GATEWAY=0 ;;
    -h|--help)
      sed -n '2,15p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "unknown flag: $arg" >&2
      exit 2
      ;;
  esac
done

# ---- colors ---------------------------------------------------------------

if [ -t 1 ]; then
  C_RESET=$'\033[0m'; C_DIM=$'\033[2m'; C_BOLD=$'\033[1m'
  C_GREEN=$'\033[32m'; C_YELLOW=$'\033[33m'; C_BLUE=$'\033[34m'; C_RED=$'\033[31m'
else
  C_RESET=""; C_DIM=""; C_BOLD=""; C_GREEN=""; C_YELLOW=""; C_BLUE=""; C_RED=""
fi

step() { printf "%s==>%s %s\n" "${C_BOLD}${C_BLUE}" "${C_RESET}" "$*"; }
warn() { printf "%s!!%s %s\n" "${C_YELLOW}" "${C_RESET}" "$*"; }
fail() { printf "%sxx%s %s\n" "${C_RED}" "${C_RESET}" "$*" >&2; exit 1; }
ok()   { printf "%sok%s %s\n" "${C_GREEN}" "${C_RESET}" "$*"; }

# ---- child-process bookkeeping -------------------------------------------

PIDS=()
NAMES=()

launch() {
  # launch NAME COMMAND [ARGS...]
  #
  # `setsid` puts each service in its OWN process group so on shutdown we can
  # kill the whole tree (pnpm → next dev, npm → tsx → node, uv → python, etc.)
  # with `kill -TERM -${pid}`. Without this, only the top-level shell dies and
  # grandchildren orphan onto init, wedging their ports for the next run.
  local name="$1"; shift
  local log="${LOG_DIR}/${name}.log"
  step "starting ${C_BOLD}${name}${C_RESET} (logs → ${log})"
  setsid "$@" >"${log}" 2>&1 &
  local pid=$!
  PIDS+=("${pid}")
  NAMES+=("${name}")
}

cleanup() {
  local ec=$?
  trap - INT TERM EXIT
  printf "\n%s==>%s stopping local services…\n" "${C_BOLD}${C_YELLOW}" "${C_RESET}"
  # Kill in reverse start order so consumers stop before producers. `-${pid}`
  # targets the whole process group we created with `setsid` in launch().
  local i
  for ((i=${#PIDS[@]}-1; i>=0; i--)); do
    local pid="${PIDS[$i]}"
    local name="${NAMES[$i]}"
    if kill -0 "${pid}" 2>/dev/null; then
      printf "  stopping %s (pid %s)\n" "${name}" "${pid}"
      kill -TERM "-${pid}" 2>/dev/null || kill -TERM "${pid}" 2>/dev/null || true
    fi
  done
  # Give them 5 s to exit gracefully, then SIGKILL stragglers.
  local waited=0
  while [ ${waited} -lt 5 ]; do
    local alive=0
    for pid in "${PIDS[@]}"; do
      kill -0 "${pid}" 2>/dev/null && alive=$((alive+1)) || true
    done
    [ ${alive} -eq 0 ] && break
    sleep 1
    waited=$((waited+1))
  done
  for pid in "${PIDS[@]}"; do
    kill -KILL "-${pid}" 2>/dev/null || kill -KILL "${pid}" 2>/dev/null || true
  done
  ok "done. docker containers still running — use ./stop.sh to bring them down."
  exit "${ec}"
}
trap cleanup INT TERM EXIT

# ---- preflight ------------------------------------------------------------

command -v uv     >/dev/null || fail "uv not found — install from https://docs.astral.sh/uv/"
command -v pnpm   >/dev/null || fail "pnpm not found — install from https://pnpm.io/installation"
command -v npm    >/dev/null || fail "npm not found"
command -v docker >/dev/null || fail "docker not found"

# Skip the daemon check when the user explicitly opts out of infra — they may
# have their own postgres/redis/etc. running natively.
if [ ${RUN_INFRA} -eq 1 ]; then
  if ! docker info >/dev/null 2>&1; then
    printf "%sxx%s docker daemon not reachable.\n\n" "${C_RED}" "${C_RESET}" >&2
    printf "your current docker context:\n" >&2
    docker context ls 2>&1 | sed 's/^/  /' >&2
    printf "\n%sfix — pick one:%s\n" "${C_BOLD}" "${C_RESET}" >&2
    printf "  A. start docker desktop:  systemctl --user start docker-desktop\n" >&2
    printf "  B. use system docker:     docker context use default && sudo systemctl start docker\n" >&2
    printf "\nthen retry: ./dev.sh\n" >&2
    printf "or skip infra entirely:  ./dev.sh --no-infra   (if you're running postgres/redis/etc. natively)\n" >&2
    exit 1
  fi
fi

# ---- 1. docker infra ------------------------------------------------------

if [ ${RUN_INFRA} -eq 1 ]; then
  step "bringing up docker infra (postgres, redis, rabbitmq, qdrant, minio, otel, jaeger, prometheus, grafana, mailhog)"
  ( cd "${ROOT}/backend" && make dev ) || fail "make dev failed"
  ok "infra healthy"

  # `make dev` also brings up api / ai-worker / whatsapp-gateway containers.
  # Their dev override runs `sleep infinity` (empty shells for exec), but the
  # ports (8000, 8080) stay bound. Stop them so our native uvicorn / node
  # processes can bind those ports for hot-reload.
  step "stopping compose api/ai-worker/whatsapp-gateway (running natively for hot-reload)"
  ( cd "${ROOT}/backend/infra/compose" && \
    docker compose -f docker-compose.yml -f docker-compose.override.yml \
      stop api ai-worker whatsapp-gateway >/dev/null 2>&1 ) || true
  ok "compose app containers stopped"
else
  warn "skipping docker infra (--no-infra)"
fi

# ---- 2. migrations --------------------------------------------------------

step "applying alembic migrations"
( cd "${ROOT}/backend" && make migrate-up >"${LOG_DIR}/migrate.log" 2>&1 ) \
  || { cat "${LOG_DIR}/migrate.log"; fail "migrations failed — see ${LOG_DIR}/migrate.log"; }
ok "migrations at head"

# ---- 3. api ---------------------------------------------------------------

launch "api" bash -c \
  "cd '${ROOT}/backend/services/api' && uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000"

# ---- 4. ai-worker ---------------------------------------------------------

if [ ${RUN_WORKER} -eq 1 ]; then
  launch "ai-worker" bash -c \
    "cd '${ROOT}/backend/services/ai-worker' && uv run python -m app.entrypoint"
else
  warn "skipping ai-worker (--no-worker)"
fi

# ---- 5. whatsapp-gateway (cloud api) --------------------------------------

if [ ${RUN_CLOUD_GATEWAY} -eq 1 ]; then
  # The Cloud API gateway hard-requires META_APP_SECRET at boot. Auto-skip if
  # not configured — user is presumably using the QR channel instead. Look in
  # env first, then backend/.env.
  meta_secret_set=0
  if [ -n "${META_APP_SECRET:-}" ]; then
    meta_secret_set=1
  elif [ -f "${ROOT}/backend/.env" ] && \
       grep -qE '^\s*META_APP_SECRET\s*=\s*\S' "${ROOT}/backend/.env"; then
    meta_secret_set=1
  fi

  if [ ${meta_secret_set} -eq 0 ]; then
    warn "whatsapp-gateway skipped — META_APP_SECRET not set (see backend/.env.example)"
  elif [ ! -d "${ROOT}/backend/node_modules" ]; then
    warn "whatsapp-gateway node_modules missing — skipping (run 'cd backend && npm install --workspaces')"
  else
    launch "whatsapp-gateway" bash -c \
      "cd '${ROOT}/backend/services/whatsapp-gateway' && npm run dev"
  fi
else
  warn "skipping whatsapp-gateway (--no-cloud)"
fi

# ---- 6. whatsapp-qr-gateway (baileys) -------------------------------------

if [ ${RUN_QR_GATEWAY} -eq 1 ]; then
  if [ -d "${ROOT}/backend/node_modules" ]; then
    launch "whatsapp-qr-gateway" bash -c \
      "cd '${ROOT}/backend/services/whatsapp-qr-gateway' && npm run dev"
  else
    warn "whatsapp-qr-gateway node_modules missing — skipping (run 'cd backend && npm install --workspaces')"
  fi
else
  warn "skipping whatsapp-qr-gateway (--no-qr)"
fi

# ---- 7. frontend ----------------------------------------------------------

if [ -d "${ROOT}/frontend/node_modules" ]; then
  launch "frontend" bash -c \
    "cd '${ROOT}/frontend' && pnpm dev"
else
  warn "frontend node_modules missing — skipping (run 'cd frontend && pnpm install')"
fi

# ---- ready banner ---------------------------------------------------------

sleep 1
printf "\n%s==== local dev ready ====%s\n" "${C_BOLD}${C_GREEN}" "${C_RESET}"
printf "  frontend   %shttp://localhost:3000%s\n" "${C_BLUE}" "${C_RESET}"
printf "  api        %shttp://localhost:8000%s   docs: %shttp://localhost:8000/docs%s\n" "${C_BLUE}" "${C_RESET}" "${C_BLUE}" "${C_RESET}"
printf "  rabbitmq   %shttp://localhost:15672%s  (guest/guest)\n" "${C_BLUE}" "${C_RESET}"
printf "  minio      %shttp://localhost:9001%s   (minioadmin/minioadmin)\n" "${C_BLUE}" "${C_RESET}"
printf "  mailhog    %shttp://localhost:8025%s\n" "${C_BLUE}" "${C_RESET}"
printf "  jaeger     %shttp://localhost:16686%s\n" "${C_BLUE}" "${C_RESET}"
printf "  grafana    %shttp://localhost:3001%s   (admin/admin)\n" "${C_BLUE}" "${C_RESET}"
printf "%slogs%s → %s   %sCtrl+C%s to stop\n\n" "${C_DIM}" "${C_RESET}" "${LOG_DIR}" "${C_BOLD}" "${C_RESET}"

# ---- follow all logs ------------------------------------------------------

# tail -F handles log rotation and files that don't exist yet.
tail -F -n 0 "${LOG_DIR}"/*.log 2>/dev/null &
TAIL_PID=$!
PIDS+=("${TAIL_PID}")
NAMES+=("tail")

# Wait forever (until Ctrl+C fires the trap). If a single service crashes
# (e.g. bad env), report it and keep the others running — don't tear the
# whole session down for one failure.
while true; do
  sleep 5
  for i in "${!PIDS[@]}"; do
    pid="${PIDS[$i]}"
    name="${NAMES[$i]}"
    if [ "${name}" = "tail" ]; then continue; fi
    if ! kill -0 "${pid}" 2>/dev/null; then
      # Drop the dead one from the arrays so we don't spam the log.
      unset "PIDS[$i]"; unset "NAMES[$i]"
      PIDS=("${PIDS[@]}"); NAMES=("${NAMES[@]}")
      printf "%s!!%s %s exited — see %s%s.log%s (other services still running)\n" \
        "${C_YELLOW}" "${C_RESET}" "${name}" "${C_DIM}${LOG_DIR}/" "${name}" "${C_RESET}"
    fi
  done
done
