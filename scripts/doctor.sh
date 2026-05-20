#!/usr/bin/env bash
set -u

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
echo "Life Assistant doctor"
echo
echo "== Dependencies =="
"$ROOT_DIR/scripts/check-deps.sh"
echo
echo "== Ports =="
"$ROOT_DIR/scripts/check-ports.sh"
echo
echo "== Backend import =="
if [ -x "$ROOT_DIR/backend/.venv/bin/python" ]; then
  (cd "$ROOT_DIR/backend" && .venv/bin/python - <<'PY'
import app.main
print("OK: backend app imports")
PY
  ) || echo "Error: backend app import failed"
else
  echo "Error: backend/.venv missing"
fi
echo
echo "== Frontend checks =="
if [ -d "$ROOT_DIR/frontend/node_modules" ]; then
  (cd "$ROOT_DIR/frontend" && npm run test:routes && npm run test:states && npm run test:forms && npm run test:next-action)
else
  echo "Warning: frontend/node_modules missing; skipping frontend checks"
fi
echo
echo "== Frontend build =="
if [ -d "$ROOT_DIR/frontend/node_modules" ]; then
  (cd "$ROOT_DIR/frontend" && npm run build)
else
  echo "Warning: frontend/node_modules missing; skipping build"
fi
echo
echo "== Browser smoke =="
if [ "${SKIP_SMOKE:-0}" = "1" ]; then
  echo "Warning: SKIP_SMOKE=1; skipping browser smoke"
elif [ -d "$ROOT_DIR/frontend/node_modules" ]; then
  (cd "$ROOT_DIR/frontend" && npm run test:smoke)
else
  echo "Warning: frontend/node_modules missing; skipping browser smoke"
fi
echo
echo "== Health =="
"$ROOT_DIR/scripts/dev-health.sh"
echo
echo "== Mobile URL =="
"$ROOT_DIR/scripts/mobile-url.sh"
