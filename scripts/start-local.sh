#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PGDATA="$ROOT/.pgdata"
LOG_DIR="$ROOT/.logs"
ENV_FILE="$ROOT/.env"
RESTART_SERVICES=0

if [[ "${1:-}" == "--restart" ]]; then
  RESTART_SERVICES=1
fi

mkdir -p "$LOG_DIR"

# Load non-comment key=value settings from .env safely without executing values or printing secrets.
if [[ -f "$ENV_FILE" ]]; then
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%$'\r'}"
    [[ -z "$line" || "$line" =~ ^[[:space:]]*# ]] && continue
    if [[ "$line" =~ ^[[:space:]]*([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]]; then
      key="${BASH_REMATCH[1]}"
      val="${BASH_REMATCH[2]}"
      val="${val#\"}"
      val="${val%\"}"
      val="${val#\'}"
      val="${val%\'}"
      export "$key=$val"
    fi
  done < "$ENV_FILE"
fi

PG_HOST="${POSTGRES_HOST:-127.0.0.1}"
PG_PORT="${POSTGRES_PORT:-5433}"
PG_DB="${POSTGRES_DB:-restropilot}"
PG_USER="${POSTGRES_USER:-restropilot}"
PG_PASSWORD="${POSTGRES_PASSWORD:-restropilot_dev_password}"
API_HOST="${BACKEND_HOST:-127.0.0.1}"
API_PORT="${BACKEND_PORT:-8001}"
WEB_PORT=5173

if [[ -x "/Library/PostgreSQL/19/bin/pg_ctl" ]]; then
  PG_BIN="/Library/PostgreSQL/19/bin"
elif command -v pg_ctl >/dev/null 2>&1; then
  PG_BIN="$(dirname "$(command -v pg_ctl)")"
else
  echo "Error: PostgreSQL binaries (pg_ctl, initdb, psql) not found." >&2
  exit 1
fi

pid_matches_restropilot() {
  local pid="$1"
  local pattern="$2"
  local cmd
  cmd="$(ps -p "$pid" -o command= 2>/dev/null || true)"
  [[ -n "$cmd" && "$cmd" == *"$pattern"* ]]
}

stop_port_if_restropilot() {
  local port="$1"
  local pattern="$2"
  local label="$3"
  local pids
  pids="$(lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)"
  for pid in $pids; do
    if pid_matches_restropilot "$pid" "$pattern"; then
      echo "Stopping existing RestroPilot ${label} (PID ${pid})..."
      kill -TERM "$pid" 2>/dev/null || true
    fi
  done
  sleep 1
}

echo "=== RestroPilot Local Startup ==="

# 1. Initialize dedicated PostgreSQL cluster ONLY if it does not already exist
if [[ ! -f "$PGDATA/PG_VERSION" ]]; then
  echo "Initializing persistent local PostgreSQL cluster at .pgdata (port ${PG_PORT})..."
  PWFILE="$(mktemp "$LOG_DIR/pgpass.XXXXXX")"
  chmod 600 "$PWFILE"
  printf "%s\n" "$PG_PASSWORD" > "$PWFILE"
  "$PG_BIN/initdb" -D "$PGDATA" -U "$PG_USER" --pwfile="$PWFILE" --auth=scram-sha-256 >/dev/null
  rm -f "$PWFILE"
fi

# 2. Start PostgreSQL on PG_PORT if not already accepting connections
if ! "$PG_BIN/pg_isready" -h "$PG_HOST" -p "$PG_PORT" >/dev/null 2>&1; then
  echo "Starting local PostgreSQL on ${PG_HOST}:${PG_PORT}..."
  "$PG_BIN/pg_ctl" -D "$PGDATA" -l "$LOG_DIR/postgres.log" -o "-p ${PG_PORT} -h ${PG_HOST} -k ${LOG_DIR}" start >/dev/null
  for _ in $(seq 1 40); do
    if "$PG_BIN/pg_isready" -h "$PG_HOST" -p "$PG_PORT" >/dev/null 2>&1; then
      break
    fi
    sleep 0.25
  done
fi

if ! "$PG_BIN/pg_isready" -h "$PG_HOST" -p "$PG_PORT" >/dev/null 2>&1; then
  echo "Error: PostgreSQL failed to start on ${PG_HOST}:${PG_PORT}. Check .logs/postgres.log." >&2
  exit 1
fi

# 3. Ensure target database exists (never drops or resets existing DB)
DB_EXISTS="$(PGPASSWORD="$PG_PASSWORD" "$PG_BIN/psql" -h "$PG_HOST" -p "$PG_PORT" -U "$PG_USER" -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='${PG_DB}';")"
if [[ "$DB_EXISTS" != "1" ]]; then
  echo "Creating database '${PG_DB}'..."
  PGPASSWORD="$PG_PASSWORD" "$PG_BIN/createdb" -h "$PG_HOST" -p "$PG_PORT" -U "$PG_USER" -O "$PG_USER" "$PG_DB"
fi

# 4. Run Alembic migrations & idempotent demo seed
cd "$ROOT/backend"
echo "Applying Alembic migrations..."
.venv/bin/alembic upgrade head
echo "Ensuring demo data is seeded (idempotent, preserves existing data)..."
.venv/bin/python -m app.cli seed-demo

# 5. Start or restart RestroPilot backend on API_PORT (never touches port 8000)
if [[ "$RESTART_SERVICES" -eq 1 ]]; then
  stop_port_if_restropilot "$API_PORT" "$ROOT/backend" "backend"
fi

if ! lsof -tiTCP:"$API_PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Starting RestroPilot backend on http://${API_HOST}:${API_PORT}..."
  nohup "$ROOT/backend/.venv/bin/uvicorn" app.main:app --host "$API_HOST" --port "$API_PORT" \
    >"$LOG_DIR/backend.log" 2>&1 </dev/null &
  echo $! > "$LOG_DIR/backend.pid"
else
  EXISTING_API_PID="$(lsof -tiTCP:"$API_PORT" -sTCP:LISTEN | head -n 1)"
  echo "Backend port ${API_PORT} already listening (PID ${EXISTING_API_PID}); leaving it running."
fi

for _ in $(seq 1 40); do
  if curl -sf "http://${API_HOST}:${API_PORT}/api/v1/health/live" >/dev/null 2>&1; then
    break
  fi
  sleep 0.25
done

# 6. Start or restart RestroPilot frontend on WEB_PORT
if [[ "$RESTART_SERVICES" -eq 1 ]]; then
  stop_port_if_restropilot "$WEB_PORT" "$ROOT/frontend" "frontend"
fi

if ! lsof -tiTCP:"$WEB_PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Starting RestroPilot frontend on http://localhost:${WEB_PORT}..."
  cd "$ROOT/frontend"
  nohup bash -c "tail -f /dev/null | \"$ROOT/frontend/node_modules/.bin/vite\" --host 0.0.0.0 --port \"$WEB_PORT\"" \
    >"$LOG_DIR/frontend.log" 2>&1 </dev/null &
  echo $! > "$LOG_DIR/frontend.pid"
else
  EXISTING_WEB_PID="$(lsof -tiTCP:"$WEB_PORT" -sTCP:LISTEN | head -n 1)"
  echo "Frontend port ${WEB_PORT} already listening (PID ${EXISTING_WEB_PID}); leaving it running."
fi

for _ in $(seq 1 40); do
  if curl -sf "http://localhost:${WEB_PORT}/" >/dev/null 2>&1; then
    break
  fi
  sleep 0.25
done

echo ""
echo "RestroPilot is ready for local QA:"
echo "  Frontend : http://localhost:${WEB_PORT}"
echo "  Backend  : http://${API_HOST}:${API_PORT}"
echo "  Swagger  : http://${API_HOST}:${API_PORT}/docs"
echo "  Health   : http://${API_HOST}:${API_PORT}/api/v1/health"
echo "  Demo Info: http://${API_HOST}:${API_PORT}/api/v1/demo/info"
echo "  Database : ${PG_HOST}:${PG_PORT}/${PG_DB} (.pgdata)"
echo "  Logs     : .logs/{postgres,backend,frontend}.log"
