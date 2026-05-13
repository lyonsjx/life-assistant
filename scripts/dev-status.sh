#!/usr/bin/env bash
set -u

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_DIR="$ROOT_DIR/.dev/pids"

detect_ip() {
  if command -v ipconfig >/dev/null 2>&1; then
    ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true
    return
  fi
  hostname -I 2>/dev/null | awk '{print $1}' || true
}

status_one() {
  local name="$1"
  local file="$PID_DIR/$name.pid"
  if [ -f "$file" ] && kill -0 "$(cat "$file")" 2>/dev/null; then
    echo "OK: $name running (PID $(cat "$file"))"
  else
    echo "Warning: $name not running from stored PID"
  fi
}

LOCAL_IP="$(detect_ip)"
[ -n "${LOCAL_IP:-}" ] || LOCAL_IP="127.0.0.1"

status_one backend
status_one frontend
echo
"$ROOT_DIR/scripts/check-ports.sh"
echo
if curl -fsS http://localhost:8000/health >/dev/null 2>&1; then
  echo "OK: backend health endpoint reachable"
else
  echo "Warning: backend health endpoint not reachable"
fi
echo "Local frontend:  http://localhost:5173"
echo "Mobile frontend: http://$LOCAL_IP:5173"
echo "Detected local IP: $LOCAL_IP"

