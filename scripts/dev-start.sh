#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEV_DIR="$ROOT_DIR/.dev"
PID_DIR="$DEV_DIR/pids"
LOG_DIR="$DEV_DIR/logs"
mkdir -p "$PID_DIR" "$LOG_DIR"

detect_ip() {
  if command -v ipconfig >/dev/null 2>&1; then
    ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true
    return
  fi
  hostname -I 2>/dev/null | awk '{print $1}' || true
}

LOCAL_IP="$(detect_ip)"
if [ -z "${LOCAL_IP:-}" ]; then
  LOCAL_IP="127.0.0.1"
fi

require_layout() {
  [ -d "$ROOT_DIR/backend" ] || { echo "Error: backend/ folder not found."; exit 1; }
  [ -d "$ROOT_DIR/frontend" ] || { echo "Error: frontend/ folder not found."; exit 1; }
}

port_available() {
  local port="$1"
  [ -z "$(lsof -ti "tcp:$port" 2>/dev/null || true)" ]
}

start_backend() {
  if [ ! -x "$ROOT_DIR/backend/.venv/bin/python" ]; then
    echo "Error: backend/.venv is missing. Run: make setup"
    exit 1
  fi
  if ! "$ROOT_DIR/backend/.venv/bin/python" - <<'PY' >/dev/null 2>&1
import uvicorn, fastapi, sqlmodel
PY
  then
    echo "Error: backend dependencies are missing. Run: make setup"
    exit 1
  fi
  if ! port_available 8000; then
    echo "Error: port 8000 is already in use."
    "$ROOT_DIR/scripts/check-ports.sh"
    exit 1
  fi
  echo "Starting backend on 0.0.0.0:8000..."
  (
    cd "$ROOT_DIR/backend"
    source .venv/bin/activate
    exec uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
  ) > "$LOG_DIR/backend.log" 2>&1 &
  echo $! > "$PID_DIR/backend.pid"
}

start_frontend() {
  if [ ! -d "$ROOT_DIR/frontend/node_modules" ]; then
    echo "Error: frontend/node_modules is missing. Run: make setup"
    exit 1
  fi
  if ! port_available 5173; then
    echo "Error: port 5173 is already in use."
    "$ROOT_DIR/scripts/check-ports.sh"
    exit 1
  fi
  echo "Starting frontend on 0.0.0.0:5173..."
  (
    cd "$ROOT_DIR/frontend"
    export VITE_API_BASE_URL="http://$LOCAL_IP:8000"
    exec npm run dev -- --host 0.0.0.0 --port 5173
  ) > "$LOG_DIR/frontend.log" 2>&1 &
  echo $! > "$PID_DIR/frontend.pid"
}

require_layout
start_backend
start_frontend

echo
echo "Life Assistant started"
echo "Local frontend:  http://localhost:5173"
echo "Local backend:   http://localhost:8000"
echo "Mobile frontend: http://$LOCAL_IP:5173"
echo "Mobile backend:  http://$LOCAL_IP:8000"
echo
echo "Logs:"
echo "  $LOG_DIR/backend.log"
echo "  $LOG_DIR/frontend.log"
echo
echo "Phone access requires the phone and Mac to be on the same trusted Wi-Fi."
echo "Do not expose these URLs to the public internet."
