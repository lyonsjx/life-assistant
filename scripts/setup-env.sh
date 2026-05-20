#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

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
BACKEND_URL="http://$LOCAL_IP:8000"

echo "Setting up Life Assistant development environment"

if [ ! -d "$ROOT_DIR/backend" ]; then
  echo "Error: backend/ folder not found."
  exit 1
fi
if [ ! -d "$ROOT_DIR/frontend" ]; then
  echo "Error: frontend/ folder not found."
  exit 1
fi

if [ ! -d "$ROOT_DIR/backend/.venv" ]; then
  echo "Creating backend virtualenv..."
  python3 -m venv "$ROOT_DIR/backend/.venv"
else
  echo "OK: backend virtualenv exists"
fi

if [ -f "$ROOT_DIR/backend/requirements.txt" ]; then
  echo "Installing backend requirements..."
  "$ROOT_DIR/backend/.venv/bin/python" -m pip install -r "$ROOT_DIR/backend/requirements.txt"
elif [ -f "$ROOT_DIR/backend/pyproject.toml" ]; then
  echo "Installing backend pyproject..."
  "$ROOT_DIR/backend/.venv/bin/python" -m pip install -e "$ROOT_DIR/backend"
else
  echo "Warning: no backend requirements.txt or pyproject.toml found."
fi

if [ ! -d "$ROOT_DIR/frontend/node_modules" ]; then
  echo "Installing frontend dependencies..."
  (cd "$ROOT_DIR/frontend" && npm install)
else
  echo "OK: frontend node_modules exists"
fi

if [ "${SKIP_PLAYWRIGHT_INSTALL:-0}" = "1" ]; then
  echo "Warning: SKIP_PLAYWRIGHT_INSTALL=1; browser smoke tests may need Chromium installed later."
else
  echo "Installing Playwright Chromium for browser smoke tests..."
  (cd "$ROOT_DIR/frontend" && npx playwright install chromium)
fi

FRONTEND_ENV="$ROOT_DIR/frontend/.env.local"
LINE="VITE_API_BASE_URL=$BACKEND_URL"
if [ ! -f "$FRONTEND_ENV" ]; then
  echo "$LINE" > "$FRONTEND_ENV"
  echo "Created frontend/.env.local"
elif grep -q "^VITE_API_BASE_URL=" "$FRONTEND_ENV"; then
  if ! grep -q "^$LINE$" "$FRONTEND_ENV"; then
    cp "$FRONTEND_ENV" "$FRONTEND_ENV.bak.$(date +%Y%m%d%H%M%S)"
    tmp="$(mktemp)"
    sed "s|^VITE_API_BASE_URL=.*|$LINE|" "$FRONTEND_ENV" > "$tmp"
    mv "$tmp" "$FRONTEND_ENV"
    echo "Updated frontend/.env.local and backed up the previous file."
  else
    echo "OK: frontend/.env.local already has $LINE"
  fi
else
  cp "$FRONTEND_ENV" "$FRONTEND_ENV.bak.$(date +%Y%m%d%H%M%S)"
  printf "\n%s\n" "$LINE" >> "$FRONTEND_ENV"
  echo "Added VITE_API_BASE_URL to frontend/.env.local and backed up the previous file."
fi

echo
echo "Next steps:"
echo "  make dev"
echo "  make mobile-url"
echo "  open http://localhost:5173"
