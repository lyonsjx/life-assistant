#!/usr/bin/env bash
set -u

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STATUS=0

ok() { echo "OK: $*"; }
warn() { echo "Warning: $*"; }
err() { echo "Error: $*"; STATUS=1; }

command -v python3 >/dev/null 2>&1 && ok "python3 found ($(python3 --version 2>&1))" || err "python3 not found"
command -v node >/dev/null 2>&1 && ok "node found ($(node --version 2>&1))" || err "node not found"
command -v npm >/dev/null 2>&1 && ok "npm found ($(npm --version 2>&1))" || err "npm not found"
command -v sqlite3 >/dev/null 2>&1 && ok "sqlite3 found" || warn "sqlite3 not found; only needed for manual database inspection"

if [ -d "$ROOT_DIR/backend" ]; then
  ok "backend/ exists"
else
  err "backend/ folder not found"
fi

if [ -d "$ROOT_DIR/frontend" ]; then
  ok "frontend/ exists"
else
  err "frontend/ folder not found"
fi

if [ -x "$ROOT_DIR/backend/.venv/bin/python" ]; then
  ok "backend virtualenv exists"
  "$ROOT_DIR/backend/.venv/bin/python" - <<'PY' >/dev/null 2>&1
import fastapi, sqlmodel, uvicorn
PY
  if [ $? -eq 0 ]; then
    ok "backend Python dependencies import"
  else
    err "backend dependencies missing; run make setup"
  fi
else
  err "backend/.venv missing; run make setup"
fi

if [ -d "$ROOT_DIR/frontend/node_modules" ]; then
  ok "frontend node_modules exists"
else
  err "frontend/node_modules missing; run make setup"
fi

if [ -f "$ROOT_DIR/frontend/package.json" ] && grep -q '"dev"' "$ROOT_DIR/frontend/package.json"; then
  ok "frontend npm dev script found"
else
  err "frontend npm dev script missing"
fi

exit "$STATUS"

