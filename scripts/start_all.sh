#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ -f "$ROOT_DIR/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$ROOT_DIR/.env"
  set +a
fi

WIKI_ROOT="${WIKI_ROOT:-/home/maoyd/wiki}"
API_GATEWAY_ROOT="${API_GATEWAY_ROOT:-$ROOT_DIR/apps/api-gateway}"
WEB_ROOT="${WEB_ROOT:-$ROOT_DIR/apps/web}"
REPORT_FINDER_ROOT="${REPORT_FINDER_ROOT:-$ROOT_DIR/services/report-finder}"
PDF2MD_ROOT="${PDF2MD_ROOT:-$ROOT_DIR/services/pdf-parser}"

FRONTEND_PORT="${FRONTEND_PORT:-5173}"
API_GATEWAY_PORT="${API_GATEWAY_PORT:-10081}"
REPORT_FINDER_PORT="${REPORT_FINDER_PORT:-8000}"
PDF2MD_PORT="${PDF2MD_PORT:-5000}"

export WIKI_ROOT

log() { printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*"; }
die() { printf '[FAIL] %s\n' "$*" >&2; exit 1; }

pids=()
cleanup() {
  if ((${#pids[@]})); then
    log "Stopping child processes: ${pids[*]}"
    for pid in "${pids[@]}"; do
      kill "$pid" 2>/dev/null || true
    done
    wait 2>/dev/null || true
  fi
}
trap cleanup EXIT SIGINT SIGTERM

wait_for_http() {
  local url=$1 name=$2 timeout=${3:-30}
  local i=0
  while ! curl -sf "$url" >/dev/null 2>&1; do
    i=$((i + 1))
    if ((i >= timeout)); then
      die "$name not ready after ${timeout}s: $url"
    fi
    sleep 1
  done
}

command -v uv >/dev/null 2>&1 || die "missing command: uv"
command -v node >/dev/null 2>&1 || die "missing command: node"
command -v npm >/dev/null 2>&1 || die "missing command: npm"

log "Starting report finder on $REPORT_FINDER_PORT"
(
  cd "$REPORT_FINDER_ROOT"
  uv run uvicorn report_finder_service.app:app --host 127.0.0.1 --port "$REPORT_FINDER_PORT"
) &
pids+=("$!")

log "Starting PDF parser on $PDF2MD_PORT"
(
  cd "$PDF2MD_ROOT"
  python app.py
) &
pids+=("$!")

log "Starting API gateway on $API_GATEWAY_PORT"
(
  cd "$API_GATEWAY_ROOT"
  uv sync
  uv run uvicorn main:app --reload --host 0.0.0.0 --port "$API_GATEWAY_PORT"
) &
pids+=("$!")

log "Starting web app on $FRONTEND_PORT"
(
  cd "$WEB_ROOT"
  npm install
  npm run dev -- --host 0.0.0.0 --port "$FRONTEND_PORT"
) &
pids+=("$!")

wait_for_http "http://127.0.0.1:$REPORT_FINDER_PORT/health" "report finder" 30
wait_for_http "http://127.0.0.1:$PDF2MD_PORT/api/health" "PDF parser" 30
wait_for_http "http://127.0.0.1:$API_GATEWAY_PORT/health" "API gateway" 30
wait_for_http "http://127.0.0.1:$FRONTEND_PORT" "web app" 30

log "FinSight is ready: http://127.0.0.1:$FRONTEND_PORT"
wait

