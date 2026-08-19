#!/usr/bin/env bash
set -Eeuo pipefail

APP_DIR="${APP_DIR:-/srv/apps/fitness/app}"
ENV_FILE="${ENV_FILE:-$APP_DIR/.env.selfhost}"
BACKUP_ROOT="${BACKUP_ROOT:-/srv/apps/backups/fitness}"
RETENTION_COUNT="${RETENTION_COUNT:-30}"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing env file: $ENV_FILE" >&2
  exit 1
fi

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

: "${POSTGRES_USER:?POSTGRES_USER is required}"
: "${POSTGRES_DB:?POSTGRES_DB is required}"

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
run_dir="$BACKUP_ROOT/$timestamp"
mkdir -p "$run_dir"

compose=(docker compose --env-file "$ENV_FILE" -f "$APP_DIR/docker-compose.yml")
db_dump="$run_dir/life-assistant-postgres-$timestamp.dump"
data_archive="$run_dir/life-assistant-data-$timestamp.tar.gz"
manifest="$run_dir/manifest-$timestamp.sha256"

echo "Writing PostgreSQL backup: $db_dump"
"${compose[@]}" exec -T postgres pg_dump \
  -U "$POSTGRES_USER" \
  -d "$POSTGRES_DB" \
  -Fc \
  --no-owner \
  --no-acl \
  > "$db_dump"

if [[ ! -s "$db_dump" ]]; then
  echo "PostgreSQL backup is empty: $db_dump" >&2
  exit 1
fi

app_data_dir="${LIFE_ASSISTANT_HOST_DATA_DIR:-$APP_DIR/selfhost-data/life-assistant}"
if [[ -d "$app_data_dir" ]]; then
  echo "Writing app data backup: $data_archive"
  tar -C "$(dirname "$app_data_dir")" -czf "$data_archive" "$(basename "$app_data_dir")"
else
  echo "App data directory does not exist yet; skipping data archive: $app_data_dir" >&2
fi

(
  cd "$run_dir"
  find . -maxdepth 1 -type f ! -name "$(basename "$manifest")" -print0 | sort -z | xargs -0 sha256sum > "$manifest"
)

echo "Rotating backups in $BACKUP_ROOT; keeping latest $RETENTION_COUNT runs"
mapfile -t backup_dirs < <(find "$BACKUP_ROOT" -mindepth 1 -maxdepth 1 -type d -name '20*Z' | sort)
if (( ${#backup_dirs[@]} > RETENTION_COUNT )); then
  remove_count=$(( ${#backup_dirs[@]} - RETENTION_COUNT ))
  for old_dir in "${backup_dirs[@]:0:remove_count}"; do
    echo "Removing old backup: $old_dir"
    rm -rf "$old_dir"
  done
fi

echo "Backup complete: $run_dir"
