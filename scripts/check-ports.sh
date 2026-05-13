#!/usr/bin/env bash
set -u

KILL=false
if [ "${1:-}" = "--kill" ]; then
  KILL=true
fi

check_port() {
  local port="$1"
  echo "Port $port"
  local pids
  pids="$(lsof -ti "tcp:$port" 2>/dev/null || true)"
  if [ -z "$pids" ]; then
    echo "  OK: available"
    return 0
  fi
  echo "  Warning: in use"
  lsof -nP -i "tcp:$port" 2>/dev/null | sed 's/^/  /'
  if [ "$KILL" = true ]; then
    echo "  Killing processes on port $port because --kill was provided."
    kill $pids
  else
    echo "  Suggested safe command if you own these processes:"
    echo "    scripts/check-ports.sh --kill"
  fi
}

check_port 8000
check_port 5173

