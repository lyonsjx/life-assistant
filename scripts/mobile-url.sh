#!/usr/bin/env bash
set -u

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRONTEND_ENV="$ROOT_DIR/frontend/.env.local"

detect_ip() {
  if command -v ipconfig >/dev/null 2>&1; then
    ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true
    return
  fi
  if command -v hostname >/dev/null 2>&1; then
    hostname -I 2>/dev/null | awk '{print $1}' || true
  fi
}

LOCAL_IP="$(detect_ip)"
if [ -z "${LOCAL_IP:-}" ]; then
  LOCAL_IP="127.0.0.1"
  echo "Warning: could not detect a LAN IP. Falling back to 127.0.0.1."
fi

FRONTEND_URL="http://$LOCAL_IP:5173"
BACKEND_URL="http://$LOCAL_IP:8000"

echo "Life Assistant local-network URLs"
echo "Frontend: $FRONTEND_URL"
echo "Backend:  $BACKEND_URL"
echo
echo "Phone and Mac must be on the same trusted Wi-Fi network."

if [ -f "$FRONTEND_ENV" ] && grep -q "^VITE_API_BASE_URL=$BACKEND_URL$" "$FRONTEND_ENV"; then
  echo "OK: frontend/.env.local points at $BACKEND_URL"
else
  echo "Warning: frontend/.env.local does not contain:"
  echo "  VITE_API_BASE_URL=$BACKEND_URL"
  echo "Run: make setup"
fi

if command -v qrencode >/dev/null 2>&1; then
  echo
  echo "QR code for frontend URL:"
  qrencode -t ANSIUTF8 "$FRONTEND_URL"
else
  echo
  echo "qrencode is not installed; skipping QR code."
  echo "Optional install on macOS: brew install qrencode"
fi

