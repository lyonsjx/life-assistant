# Self-Hosting Life Assistant on Linux

This guide moves the app from Railway to a private Linux server without changing product behavior. The target shape is Docker Compose, local PostgreSQL, the existing backend and frontend containers, one private Tailscale Serve URL, persistent local storage, automatic restarts, and nightly backups.

Do not delete or shut down Railway until the shutdown checklist at the end passes.

## Architecture

The current app is already split into two deployable services:

- Backend: FastAPI, SQLModel, Alembic, Uvicorn, `Dockerfile.backend`.
- Frontend: React/Vite build served by Nginx, `Dockerfile.frontend`.
- Database: SQLite for local development, PostgreSQL for production via `DATABASE_URL`.
- Migrations: Alembic under `backend/alembic`; the backend container runs `alembic upgrade head` before starting Uvicorn.
- Health endpoints: frontend `/health`, backend `/health`, plus deeper backend health under `/core/health/production`.
- Persistent files: `/data/life-assistant` in production, including static files, recipe images, uploads/import folders, housework photos, and app backups.

The self-hosting setup adds:

- `postgres` container with a persistent Docker volume mounted at `/var/lib/postgresql` for PostgreSQL 18 compatibility.
- `backend` container on the private Compose network only.
- `frontend` container bound to `127.0.0.1:8080`.
- A self-host Nginx config that proxies `/api/*` to the backend container.
- Tailscale Serve proxying `https://<host>.<tailnet>.ts.net` to `127.0.0.1:8080`.

PostgreSQL is not exposed to the LAN or internet. The backend is not exposed directly. The only host port is the frontend loopback port used by Tailscale.

## Server Layout

Recommended layout:

```bash
/srv/apps/fitness/
  app/        # git clone of this repository
  data/       # bind-mounted to /data/life-assistant in backend

/srv/apps/backups/fitness/
  20260819T030000Z/
    life-assistant-postgres-20260819T030000Z.dump
    life-assistant-data-20260819T030000Z.tar.gz
    manifest-20260819T030000Z.sha256
```

Create the directories:

```bash
sudo mkdir -p /srv/apps/fitness /srv/apps/backups/fitness
sudo chown -R "$USER":"$USER" /srv/apps/fitness /srv/apps/backups/fitness
```

## 1. Server Prerequisites

Install Docker and Compose. On Ubuntu/Debian:

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl git postgresql-client
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker "$USER"
newgrp docker
docker version
docker compose version
pg_dump --version
pg_restore --version
```

`postgresql-client` is used for local dump/restore tooling. The backup script uses `pg_dump` inside the Postgres container, but having host tools installed is useful during migration.

## 2. Install And Login To Tailscale

Install Tailscale on the Linux host:

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
tailscale status
```

Confirm the host has a MagicDNS name like:

```text
fitness-box.your-tailnet.ts.net
```

Use that name in `.env.selfhost`.

## 3. Clone Or Pull The Repository

```bash
cd /srv/apps/fitness
git clone https://github.com/lyonsjx/life-assistant.git app
cd /srv/apps/fitness/app
git pull --ff-only
```

## 4. Create The Self-Host Env File

```bash
cd /srv/apps/fitness/app
cp .env.selfhost.example .env.selfhost
chmod 600 .env.selfhost
```

Generate secrets:

```bash
openssl rand -hex 32
openssl rand -hex 32
openssl rand -hex 32
openssl rand -hex 32
```

Edit `.env.selfhost`:

```bash
nano .env.selfhost
```

Required values:

- `FRONTEND_PUBLIC_URL=https://<linux-host>.<tailnet>.ts.net`
- `BACKEND_PUBLIC_URL=https://<linux-host>.<tailnet>.ts.net/api`
- `CORS_ALLOWED_ORIGINS=https://<linux-host>.<tailnet>.ts.net`
- `VITE_API_BASE_URL=/api`
- `POSTGRES_PASSWORD=<long random password>`
- `DATABASE_URL=postgresql+psycopg://life_assistant:<same password>@postgres:5432/life_assistant`
- `SECRET_KEY=<stable random value>`
- `AUTH_TOKEN_SECRET=<stable random value>`
- `ENCRYPTION_KEY=<stable random value>`
- `CALENDAR_TOKEN_ENCRYPTION_KEY=<stable random value>`
- `LOGIN_PASSWORD_RESET_CODE=<temporary reset code>`

If Google Calendar is enabled, set:

```env
GOOGLE_REDIRECT_URI=https://<linux-host>.<tailnet>.ts.net/api/calendar/google/callback
```

and add that exact redirect URI in Google Cloud.

Do not use `CORS_ALLOWED_ORIGINS=*` in production.

## 5. Start PostgreSQL Only

```bash
cd /srv/apps/fitness/app
docker compose --env-file .env.selfhost up -d postgres
docker compose --env-file .env.selfhost ps
```

Wait until Postgres is healthy:

```bash
docker compose --env-file .env.selfhost exec postgres pg_isready -U life_assistant -d life_assistant
```

## 6. Backup Railway PostgreSQL First

Run this on a machine that has the Railway CLI linked to the current project and has `pg_dump` installed:

```bash
mkdir -p ~/life-assistant-railway-backups
cd ~/life-assistant-railway-backups
railway link
railway run --service Postgres -- sh -lc 'pg_dump "$DATABASE_PUBLIC_URL" -Fc --no-owner --no-acl -f railway-life-assistant-$(date -u +%Y%m%dT%H%M%SZ).dump'
ls -lh *.dump
```

If Railway injects `DATABASE_URL` but not `DATABASE_PUBLIC_URL`, use:

```bash
railway run --service Postgres -- sh -lc 'pg_dump "$DATABASE_URL" -Fc --no-owner --no-acl -f railway-life-assistant-$(date -u +%Y%m%dT%H%M%SZ).dump'
```

Verify the dump is non-empty:

```bash
DUMP="$(ls -t railway-life-assistant-*.dump | head -1)"
test -s "$DUMP" && echo "Dump exists and is non-empty: $DUMP"
pg_restore --list "$DUMP" | head -40
```

Copy the dump to the Linux server:

```bash
scp "$DUMP" james@<linux-host>:/srv/apps/fitness/
```

Keep this Railway dump somewhere safe even after the local restore works.

## 7. Restore The Railway Dump Locally

On the Linux server:

```bash
cd /srv/apps/fitness/app
export DUMP=/srv/apps/fitness/railway-life-assistant-YYYYMMDDTHHMMSSZ.dump
test -s "$DUMP"
```

For a fresh local database:

```bash
cat "$DUMP" | docker compose --env-file .env.selfhost exec -T postgres \
  pg_restore --no-owner --no-acl -U life_assistant -d life_assistant
```

If you need to wipe and re-restore the local self-host database:

```bash
docker compose --env-file .env.selfhost exec -T postgres \
  psql -U life_assistant -d postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'life_assistant';"
docker compose --env-file .env.selfhost exec -T postgres \
  dropdb -U life_assistant --if-exists life_assistant
docker compose --env-file .env.selfhost exec -T postgres \
  createdb -U life_assistant life_assistant
cat "$DUMP" | docker compose --env-file .env.selfhost exec -T postgres \
  pg_restore --no-owner --no-acl -U life_assistant -d life_assistant
```

`--no-owner --no-acl` avoids common ownership/permission mismatches when restoring a Railway-managed database into your own Postgres container.

## 8. Build And Start The App

```bash
cd /srv/apps/fitness/app
docker compose --env-file .env.selfhost up -d --build
docker compose --env-file .env.selfhost ps
```

The backend container runs `alembic upgrade head` before Uvicorn starts. To run migrations explicitly:

```bash
docker compose --env-file .env.selfhost run --rm backend alembic upgrade head
```

## 9. Verify The Restore

Check core tables and row counts:

```bash
docker compose --env-file .env.selfhost exec -T postgres psql -U life_assistant -d life_assistant <<'SQL'
SELECT 'liftingworkouttemplate' AS table_name, count(*) FROM liftingworkouttemplate
UNION ALL SELECT 'liftingworkout', count(*) FROM liftingworkout
UNION ALL SELECT 'liftingsetlog', count(*) FROM liftingsetlog
UNION ALL SELECT 'timeblock', count(*) FROM timeblock
UNION ALL SELECT 'schedulerequest', count(*) FROM schedulerequest
UNION ALL SELECT 'userauth', count(*) FROM userauth
ORDER BY table_name;
SQL
```

Check container health:

```bash
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://127.0.0.1:8080/api/health
curl -fsS http://127.0.0.1:8080/api/core/health/production
```

Open the local app from the Linux host or through an SSH tunnel:

```bash
ssh -L 8080:127.0.0.1:8080 james@<linux-host>
open http://127.0.0.1:8080
```

## 10. Enable Tailscale Serve

Once the containers are healthy, expose only the frontend loopback port through Tailscale:

```bash
sudo tailscale serve --bg --https=443 127.0.0.1:8080
tailscale serve status
```

Then open:

```text
https://<linux-host>.<tailnet>.ts.net
```

The frontend calls `/api`, and the self-host Nginx container proxies that to the backend container. You do not need public DNS, public router ports, Caddy, or a directly exposed backend port.

If your Tailscale CLI is older and rejects the explicit HTTPS form, use:

```bash
sudo tailscale serve --bg 127.0.0.1:8080
tailscale serve status
```

To turn Serve off:

```bash
sudo tailscale serve --https=443 off
```

## 11. Set Up Nightly Backups

The backup script writes:

- PostgreSQL custom-format dump.
- Tarball of the app data directory.
- SHA-256 manifest.
- Rotation keeping the latest 30 backup runs.

Run it manually once:

```bash
cd /srv/apps/fitness/app
APP_DIR=/srv/apps/fitness/app \
ENV_FILE=/srv/apps/fitness/app/.env.selfhost \
BACKUP_ROOT=/srv/apps/backups/fitness \
./scripts/selfhost-backup.sh
```

Install a cron job:

```bash
crontab -e
```

Add:

```cron
17 3 * * * APP_DIR=/srv/apps/fitness/app ENV_FILE=/srv/apps/fitness/app/.env.selfhost BACKUP_ROOT=/srv/apps/backups/fitness /srv/apps/fitness/app/scripts/selfhost-backup.sh >> /srv/apps/backups/fitness/backup.log 2>&1
```

Verify:

```bash
ls -lh /srv/apps/backups/fitness
tail -100 /srv/apps/backups/fitness/backup.log
```

Keep a separate secure copy of `.env.selfhost` in your password manager or encrypted backup. The normal backup script does not copy `.env.selfhost` because it contains secrets.

## 12. Restore From A Self-Hosted Backup

Pick a backup run:

```bash
BACKUP_RUN=/srv/apps/backups/fitness/20260819T030000Z
DB_DUMP="$(ls "$BACKUP_RUN"/life-assistant-postgres-*.dump)"
DATA_TAR="$(ls "$BACKUP_RUN"/life-assistant-data-*.tar.gz)"
```

Stop app containers except Postgres:

```bash
cd /srv/apps/fitness/app
docker compose --env-file .env.selfhost stop backend frontend
docker compose --env-file .env.selfhost up -d postgres
```

Restore Postgres:

```bash
docker compose --env-file .env.selfhost exec -T postgres \
  psql -U life_assistant -d postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'life_assistant';"
docker compose --env-file .env.selfhost exec -T postgres \
  dropdb -U life_assistant --if-exists life_assistant
docker compose --env-file .env.selfhost exec -T postgres \
  createdb -U life_assistant life_assistant
cat "$DB_DUMP" | docker compose --env-file .env.selfhost exec -T postgres \
  pg_restore --no-owner --no-acl -U life_assistant -d life_assistant
```

Restore app data:

```bash
mkdir -p /srv/apps/fitness
rm -rf /srv/apps/fitness/data
tar -C /srv/apps/fitness -xzf "$DATA_TAR"
```

Run migrations and restart:

```bash
docker compose --env-file .env.selfhost run --rm backend alembic upgrade head
docker compose --env-file .env.selfhost up -d
```

Repeat the verification commands from step 9.

## 13. Reboot And Restart Verification

Check Docker restart behavior:

```bash
docker compose --env-file .env.selfhost restart
docker compose --env-file .env.selfhost ps
curl -fsS http://127.0.0.1:8080/api/health
```

Check host reboot behavior:

```bash
sudo reboot
```

After the server comes back:

```bash
ssh james@<linux-host>
cd /srv/apps/fitness/app
docker compose --env-file .env.selfhost ps
tailscale serve status
curl -fsS http://127.0.0.1:8080/api/health
```

Because every container uses `restart: unless-stopped`, Docker should bring the stack back automatically after reboot.

## 14. Railway Shutdown Checklist

Do not shut Railway down until all of these pass:

- Local PostgreSQL row counts look right for `liftingworkouttemplate`, `liftingworkout`, `liftingsetlog`, `timeblock`, `schedulerequest`, and `userauth`.
- You can open the app locally at `http://127.0.0.1:8080`.
- You can open the app remotely at `https://<linux-host>.<tailnet>.ts.net`.
- You can log in with the existing user.
- Historical workouts are present in Fitness.
- Workout templates and set logs are present.
- Planner shows current and upcoming gym sessions.
- A create/edit/delete operation works, such as adding and deleting a test TimeBlock.
- Workout logging works: open a scheduled workout, log one test set, undo it if needed.
- Frontend reaches backend through `/api` with no CORS/session errors.
- Data survives `docker compose restart`.
- Data survives host reboot.
- Nightly backup script completes successfully and produces a non-empty `.dump`.
- Restore procedure is documented and has been tested at least once on a disposable database or throwaway server.
- A final fresh Railway `pg_dump -Fc` exists and is stored somewhere safe.

Only after that checklist passes should Railway be considered safe to pause or delete.

## Common Commands

Start/update:

```bash
cd /srv/apps/fitness/app
git pull --ff-only
docker compose --env-file .env.selfhost up -d --build
```

Logs:

```bash
docker compose --env-file .env.selfhost logs -f backend
docker compose --env-file .env.selfhost logs -f frontend
docker compose --env-file .env.selfhost logs -f postgres
```

Shell:

```bash
docker compose --env-file .env.selfhost exec backend sh
docker compose --env-file .env.selfhost exec postgres psql -U life_assistant -d life_assistant
```

Stop:

```bash
docker compose --env-file .env.selfhost down
```

Do not use `docker compose down -v` unless you intentionally want to delete the local Postgres volume.
