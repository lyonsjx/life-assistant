#!/usr/bin/env bash
set -u

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_DIR="$ROOT_DIR/.dev/pids"

stop_one() {
  local name="$1"
  local file="$PID_DIR/$name.pid"
  if [ ! -f "$file" ]; then
    echo "$name: no PID file"
    return
  fi
  local pid
  pid="$(cat "$file")"
  if [ -z "$pid" ]; then
    rm -f "$file"
    echo "$name: stale empty PID file removed"
    return
  fi
  if kill -0 "$pid" 2>/dev/null; then
    echo "Stopping $name PID $pid"
    kill "$pid"
  else
    echo "$name: PID $pid is not running"
  fi
  rm -f "$file"
}

stop_one backend
stop_one frontend
echo "Done."

