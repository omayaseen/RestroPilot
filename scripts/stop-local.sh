#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PGDATA="$ROOT/.pgdata"
LOG_DIR="$ROOT/.logs"

if [[ -x "/Library/PostgreSQL/19/bin/pg_ctl" ]]; then
  PG_BIN="/Library/PostgreSQL/19/bin"
elif command -v pg_ctl >/dev/null 2>&1; then
  PG_BIN="$(dirname "$(command -v pg_ctl)")"
else
  PG_BIN=""
fi

stop_if_matching() {
  local pid="$1"
  local pattern="$2"
  local label="$3"
  local cmd
  cmd="$(ps -p "$pid" -o command= 2>/dev/null || true)"
  if [[ -n "$cmd" && "$cmd" == *"$pattern"* ]]; then
    echo "Stopping RestroPilot ${label} (PID ${pid})..."
    kill -TERM "$pid" 2>/dev/null || true
    return 0
  fi
  return 1
}

echo "=== Stopping RestroPilot Local Services ==="
echo "(Other local services on port 8000 and system PostgreSQL on port 5432 are never touched.)"

# Stop frontend (PID file, then port 5173 matching RestroPilot/frontend)
if [[ -f "$LOG_DIR/frontend.pid" ]]; then
  stop_if_matching "$(cat "$LOG_DIR/frontend.pid")" "$ROOT/frontend" "frontend" || true
  rm -f "$LOG_DIR/frontend.pid"
fi
for pid in $(lsof -tiTCP:5173 -sTCP:LISTEN 2>/dev/null || true); do
  stop_if_matching "$pid" "$ROOT/frontend" "frontend" || true
done

# Stop backend (PID file, then port 8001 matching RestroPilot/backend)
if [[ -f "$LOG_DIR/backend.pid" ]]; then
  stop_if_matching "$(cat "$LOG_DIR/backend.pid")" "$ROOT/backend" "backend" || true
  rm -f "$LOG_DIR/backend.pid"
fi
for pid in $(lsof -tiTCP:8001 -sTCP:LISTEN 2>/dev/null || true); do
  stop_if_matching "$pid" "$ROOT/backend" "backend" || true
done

# Stop dedicated RestroPilot PostgreSQL (.pgdata) without deleting data
if [[ -n "$PG_BIN" && -f "$PGDATA/postmaster.pid" ]]; then
  echo "Stopping dedicated RestroPilot PostgreSQL (.pgdata)..."
  "$PG_BIN/pg_ctl" -D "$PGDATA" -m fast stop >/dev/null 2>&1 || true
fi

echo "Done. Existing demo data in .pgdata is preserved."
