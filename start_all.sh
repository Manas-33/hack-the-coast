#!/usr/bin/env bash
# Start backend + frontend together for the demo.
# Backend on :8001, frontend on :3001 (frontend proxies /api/* to backend).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
LOG_DIR="$ROOT/state/logs"
mkdir -p "$LOG_DIR"

cleanup() {
  echo "[start_all] shutting down..."
  [ -n "${BACKEND_PID:-}" ] && kill "$BACKEND_PID" 2>/dev/null || true
  [ -n "${FRONTEND_PID:-}" ] && kill "$FRONTEND_PID" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup INT TERM EXIT

echo "[start_all] booting backend on :8001"
(
  cd "$ROOT/backend"
  if [ ! -d .venv ]; then
    echo "ERROR: backend/.venv missing. Run: cd backend && python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt"
    exit 1
  fi
  source .venv/bin/activate
  if [ -f .env ]; then set -a; source .env; set +a; fi
  exec uvicorn app.main:app --host "${API_HOST:-127.0.0.1}" --port "${API_PORT:-8001}" --no-access-log
) > "$LOG_DIR/backend.log" 2>&1 &
BACKEND_PID=$!

# Wait for backend to be healthy
for i in {1..30}; do
  if curl -fsS "http://127.0.0.1:${API_PORT:-8001}/api/health" > /dev/null 2>&1; then
    echo "[start_all] backend healthy"
    break
  fi
  sleep 0.5
done

# Phase 5: pre-warm the LLM cache and lock the backtest aggregate so the
# Inbox KPIs and Decision Drawer traces render instantly on cold boot.
# Skip with SKIP_PREWARM=1 (e.g. for fast iteration during dev).
if [ "${SKIP_PREWARM:-0}" != "1" ]; then
  echo "[start_all] pre-warming LLM cache + backtest"
  (
    cd "$ROOT/backend"
    source .venv/bin/activate
    if [ -f .env ]; then set -a; source .env; set +a; fi
    python -m scripts.prewarm_demo
  ) > "$LOG_DIR/prewarm.log" 2>&1 || {
    echo "[start_all] prewarm failed; see $LOG_DIR/prewarm.log (continuing)"
  }
fi

echo "[start_all] booting frontend on :3001"
(
  cd "$ROOT/frontend"
  # Filter out the harmless macOS Node ≥22 'MallocStackLogging' noise that
  # Turbopack's child workers spam to stderr; keeps frontend.log readable.
  exec npm run dev -- --port 3001 --hostname 127.0.0.1 \
    2> >(grep -v 'MallocStackLogging' >&2)
) > "$LOG_DIR/frontend.log" 2>&1 &
FRONTEND_PID=$!

echo "[start_all] backend pid=$BACKEND_PID frontend pid=$FRONTEND_PID"
echo "[start_all] logs: $LOG_DIR/backend.log, $LOG_DIR/frontend.log, $LOG_DIR/prewarm.log"
echo "[start_all] open http://127.0.0.1:3001"
wait
