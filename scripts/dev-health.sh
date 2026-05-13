#!/usr/bin/env bash
set -u

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

ok() { echo "OK: $*"; }
warn() { echo "Warning: $*"; }
err() { echo "Error: $*"; }

if curl -fsS http://localhost:8000/health >/tmp/life-assistant-health.json 2>/dev/null; then
  ok "backend /health reachable"
else
  err "backend /health not reachable"
fi

if curl -fsS http://localhost:5173 >/dev/null 2>&1; then
  ok "frontend reachable"
else
  warn "frontend not reachable at http://localhost:5173"
fi

if curl -fsS http://localhost:8000/auth/status >/tmp/life-assistant-auth.json 2>/dev/null; then
  ok "auth status endpoint reachable"
  cat /tmp/life-assistant-auth.json
  echo
else
  warn "auth status endpoint not reachable"
fi

if curl -fsS http://localhost:8000/core/health/dev >/tmp/life-assistant-dev-health.json 2>/dev/null; then
  ok "dev health endpoint reachable"
  cat /tmp/life-assistant-dev-health.json
  echo
else
  warn "dev health endpoint not reachable or requires login"
fi

for folder in "$HOME/Documents/LifeAssistant/backups" "$HOME/Documents/LifeAssistant/finance-imports" "$HOME/Documents/LifeAssistant/housework/photos"; do
  if [ -d "$folder" ]; then
    ok "folder exists: $folder"
  else
    warn "folder missing: $folder"
  fi
done

