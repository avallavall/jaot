# Deployment Guide — JAOT v2

**Target:** a self-hosted Linux server running Docker Compose
**Reverse proxy:** Caddy, reached through a Cloudflare tunnel (TLS ends at the Cloudflare edge)
**Domain:** jaot.io

---

## Compose files

Production runs from two files used together:

- `deploy/docker-compose.prod.yml` — the stack: 26 services across three Docker networks (`frontend`, `backend`, `monitoring`).
- `deploy/docker-compose.home.yml` — an overlay that builds the `api`, worker and `frontend` images on the host, replaces Caddy's config with `deploy/config/Caddyfile.home` (plain HTTP on port 80, no certificates) and adds `cloudflared`, the Cloudflare tunnel client.

The base file on its own names registry images (`ghcr.io/...`) that CI does not publish, and its `deploy/config/Caddyfile` makes Caddy obtain a Let's Encrypt certificate for `jaot.io` on ports 80/443. The overlay is what the deploy workflow uses and what this guide assumes.

Every command below is run from the checkout, with this shorthand:

```bash
cd /opt/jaot
COMPOSE="docker compose -f deploy/docker-compose.prod.yml -f deploy/docker-compose.home.yml --env-file .env.production"
```

`--env-file` is not optional: without it Compose cannot fill in the passwords and stops on the required variables. The checkout has to live at `/opt/jaot`: the Prometheus and node-exporter services mount absolute paths under it, and `deploy/backup.sh` and `deploy/restore.sh` hardcode it.

The domain is written into the files, not read from a variable: `FRONTEND_URL` and `ALLOWED_ORIGINS` in the compose file, the Caddyfiles, and the blackbox targets in `monitoring/prometheus/prometheus.yml`. Deploying under another domain means editing those.

---

## Services

Two of the 26 services in the base file are profile-gated and do not start with a plain `up -d`: the one-shot `migrate` runner and the Hexaly worker (`celery_worker_hexaly`, only on deployments holding a Hexaly platform licence). With the overlay's `cloudflared`, a normal production host runs **25 long-running containers**.

### Application

| Service | Container | Port | Description |
|---------|-----------|------|-------------|
| `postgres` | jaot_prod_postgres | 5432 (internal) | PostgreSQL 18 — primary database |
| `redis` | jaot_prod_redis | 6379 (internal) | Cache, rate limiting and Celery results |
| `rabbitmq` | jaot_prod_rabbitmq | 15672 (localhost) | Message broker (management UI on 15672) |
| `qdrant` | jaot_prod_qdrant | 6333 (internal) | Qdrant vector DB for RAG (384-dim, 290 docs indexed) |
| `api` | jaot_prod_api | 8001 (internal) | FastAPI backend, 4 Uvicorn workers |
| `celery_worker_default` | jaot_prod_celery_default | -- | Default queue (`jaot_default`): email, webhooks, cron (512 MB) |
| `celery_worker_scip` | jaot_prod_celery_scip | -- | SCIP solver queue (`solve_scip`) — 5 GB |
| `celery_worker_highs` | jaot_prod_celery_highs | -- | HiGHS solver queue (`solve_highs`) — 1.5 GB |
| `celery_worker_cbc` | jaot_prod_celery_cbc | -- | CBC solver queue (`solve_cbc`) — 1.5 GB; launches the `cbc` binary |
| `celery_worker_glpk` | jaot_prod_celery_glpk | -- | GLPK solver queue (`solve_glpk`) — 1.5 GB; launches `glpsol` |
| `celery_worker_jaos` | jaot_prod_celery_jaos | -- | JAOS solver queue (`solve_jaos`) — 1.5 GB; the JAOS library runs in-process |
| `celery_worker_compare` | jaot_prod_celery_compare | -- | Solver-comparison queue (`solve_compare`) — 3 GB; concurrency 1 |
| `celery_worker_hexaly` | jaot_prod_celery_hexaly | -- | Hexaly solver queue (`solve_hexaly`) — 2 GB; profile: hexaly |
| `celery_beat` | jaot_prod_beat | -- | Cron scheduler (DB-backed via sqlalchemy_celery_beat) |
| `frontend` | jaot_prod_frontend | 3000 (published by the overlay) | Next.js 16 (production build) |
| `caddy` | jaot_prod_caddy | 80, 443 | Reverse proxy and per-IP rate limiting; serves plain HTTP on 80 with the overlay |
| `cloudflared` | jaot_home_cloudflared | -- | Cloudflare tunnel client (overlay only); reaches Caddy at `caddy:80` |
| `migrate` | jaot_prod_migrate | -- | One-shot Alembic migration runner (profile: migrate) |

### Monitoring

| Service | Container | Port | Description |
|---------|-----------|------|-------------|
| `prometheus` | jaot_prod_prometheus | 9090 (localhost) | Metrics collection, 15d retention |
| `grafana` | jaot_prod_grafana | 3001 (localhost) | Dashboards and visualization |
| `alertmanager` | jaot_prod_alertmanager | 9093 (internal) | Alert routing and email notification via Resend |
| `node-exporter` | jaot_prod_node_exporter | 9100 (internal) | Host CPU, memory, disk, network metrics; also the backup-age metric |
| `cadvisor` | jaot_prod_cadvisor | 8080 (internal) | Per-container resource metrics |
| `postgres-exporter` | jaot_prod_postgres_exporter | 9187 (internal) | PostgreSQL connections, deadlocks |
| `redis-exporter` | jaot_prod_redis_exporter | 9121 (internal) | Redis memory, connected clients, hit rate |
| `celery-exporter` | jaot_prod_celery_exporter | 9808 (internal) | Celery task throughput, failure rate, queue depth |
| `blackbox-exporter` | jaot_prod_blackbox | 9115 (internal) | Probes `jaot.io:443` (certificate expiry) and the public health endpoint |

---

## Quick Start (Production)

### 1. Prepare environment

```bash
cd /opt/jaot
cp deploy/.env.production.example .env.production
```

Edit `.env.production` and set all `[REQUIRED]` values. Add `TUNNEL_TOKEN` (the token of your Cloudflare tunnel); the overlay needs it and the example file does not list it. Then create the two secret files the monitoring stack mounts:

```bash
mkdir -p secrets
echo "re_YOUR_KEY_HERE" > secrets/resend_api_key
chmod 600 secrets/resend_api_key

# The same value as QDRANT_API_KEY. Prometheus sends it when it scrapes Qdrant.
echo "YOUR_QDRANT_API_KEY" > secrets/qdrant_metrics_key
```

In the Cloudflare dashboard, point the tunnel's public hostname at `http://caddy:80`. No inbound port has to be opened on the server or the router.

### 2. Build the images and run database migrations

```bash
$COMPOSE --profile migrate build
$COMPOSE --profile migrate run --rm migrate
```

### 3. Start all services

```bash
$COMPOSE up -d
```

### 4. Verify

```bash
# Health check
curl -s https://jaot.io/api/v2/health/status | jq .

# Container status
$COMPOSE ps

# Grafana (SSH tunnel or localhost)
open http://localhost:3001

# Prometheus (SSH tunnel or localhost)
open http://localhost:9090
```

### 5. Schedule the database backup

```bash
bash deploy/backup.sh --dry-run        # checks Docker, the postgres container, the backup directory
bash deploy/backup.sh --install-cron   # daily at 03:00
```

Backups, restore and retention are described in [`deploy/DISASTER-RECOVERY.md`](../../deploy/DISASTER-RECOVERY.md).

---

## Automated deploy

`.github/workflows/deploy.yml` runs on a self-hosted GitHub Actions runner installed on the server itself. It starts when the CI workflow finishes green for a push to `main` (never for a pull request, never on a red build), or by hand with `workflow_dispatch`. It works in place on `/opt/jaot`:

1. `git fetch`, then `git reset --hard origin/main`. `.env.production` and `secrets/` are git-ignored, so they survive.
2. Build every image (`--profile migrate build`). A build failure stops the deploy before the schema is touched.
3. `bash deploy/backup.sh` — a fresh `pg_dump`. If the backup fails, the deploy stops: no snapshot, no migration.
4. Run the migrations (`--profile migrate run --rm --build migrate`).
5. `up -d --build` — recreate the containers whose image or definition changed.
6. Reload Caddy's config (`caddy reload`), because `up -d` does not recreate Caddy when only the mounted Caddyfile changed.
7. Prune dangling images and all but 10 GB of build cache.

Between step 4 and step 5 the old containers run against the new schema. That window is the time it takes to recreate them, since the images are already built.

---

## Configuration

JAOT uses a two-tier configuration architecture:

### Tier 1 — `.env.production` (infrastructure)

Loaded at container startup, before the database is available. Contains only infrastructure variables.

| Variable | Required | Description |
|----------|----------|-------------|
| `POSTGRES_PASSWORD` | Yes | PostgreSQL password |
| `REDIS_PASSWORD` | Yes | Redis password |
| `RABBITMQ_PASS` | Yes | RabbitMQ password |
| `JWT_SECRET` | Yes | Min 32 chars: `openssl rand -hex 32`. It also encrypts the secrets saved in the admin panel: [what happens if it changes](../../deploy/DISASTER-RECOVERY.md#8-the-jwt_secret-and-what-it-encrypts) |
| `QDRANT_API_KEY` | Yes | API key Qdrant enforces; the same value goes in `secrets/qdrant_metrics_key` |
| `GRAFANA_ADMIN_PASSWORD` | Yes | Grafana admin password |
| `ALERT_EMAIL_RECIPIENT` | Yes | Alert destination (e.g. ops@jaot.io) |
| `TUNNEL_TOKEN` | Yes, with the overlay | Cloudflare tunnel token used by `cloudflared` |
| `POSTGRES_USER` | No | Default: `jaot` |
| `POSTGRES_DB` | No | Default: `jaot` |
| `RABBITMQ_USER` | No | Default: `jaot` |
| `GRAFANA_ADMIN_USER` | No | Default: `jaot_admin` |
| `MAX_REQUEST_BODY_MB` | No | Largest accepted request body. Default `0` = **unlimited** |
| `NOTIFY_EMAIL` | No | Where `deploy/backup.sh` mails its result (needs `msmtp` on the host) |
| `STORAGEBOX_USER` | No | Account for the offsite copy `deploy/backup.sh` makes with rsync; unset = no offsite copy |

See `deploy/.env.production.example` for the full list. `WORKERS`, `DB_POOL_SIZE` and `DB_MAX_OVERFLOW` appear there, but the compose file sets them per service under `environment:`, which wins over the env file. Change them in `deploy/docker-compose.prod.yml`.

> **`MAX_REQUEST_BODY_MB` on a public instance.** The default is unlimited because a
> legitimate model is genuinely large — a 400×400 assignment model is ~30 MB of JSON, and
> nothing in this repo can honestly tell a self-hoster what their own hardware can take.
> That reasoning does not hold for an instance with open registration: there, set a real
> number (the old hardcoded value was 50). Uploads (`/solve/import`, LLM attachments) are
> exempt and enforce their own caps either way.

### Tier 2 — `platform_settings` DB table (business config)

All business configuration (limits and quotas, solver, LLM, email, security, secrets such as the LLM and SMTP keys) is stored in the `platform_settings` database table and managed via the admin panel at runtime. The source of truth for defaults is `app/services/settings_registry.py` (90 entries).

Access business config at runtime through `PlatformSettingsService` (PSS), not `settings.*` or environment variables.

### Secrets

| Secret | Path on the host | Used by |
|--------|-----------|---------|
| Resend API key | `/opt/jaot/secrets/resend_api_key` | Alertmanager (SMTP auth for email alerts) |
| Qdrant API key | `/opt/jaot/secrets/qdrant_metrics_key` | Prometheus (auth for the Qdrant scrape) |
| Hexaly licence | `/etc/jaot/hexaly.lic` | `celery_worker_hexaly` only (profile: hexaly) |

---

## Monitoring

### Architecture

```
Prometheus (11 scrape jobs) ──→ Alert Rules (48 alerts, 14 groups)
    │                              │
    ├── jaot-api (/metrics)        ├──→ Alertmanager ──→ Email (Resend SMTP)
    ├── jaot-workers (port 8002)   │
    ├── node-exporter              │
    ├── cadvisor                   └──→ Grafana dashboards
    ├── postgres-exporter
    ├── redis-exporter
    ├── rabbitmq
    ├── celery-exporter
    ├── qdrant
    └── blackbox-exporter (TLS probe, HTTP probe)
```

Prometheus scrapes every 15 seconds by default (30 seconds for the slower exporters, 5 minutes for the two blackbox probes) and evaluates alert rules every 15 seconds. Data is retained for 15 days. Alertmanager routes alerts to email via Resend SMTP. Grafana auto-provisions a Prometheus datasource and its dashboards on first boot.

### Access

| UI | URL | Auth |
|----|-----|------|
| Grafana | `http://localhost:3001` | `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD` |
| Prometheus | `http://localhost:9090` | None (localhost-only binding) |
| RabbitMQ | `http://localhost:15672` | `RABBITMQ_USER` / `RABBITMQ_PASS` |

These ports are bound to `127.0.0.1` and are not exposed externally. Access them via SSH tunnel:

```bash
ssh -i ~/.ssh/<your-key> -L 3001:127.0.0.1:3001 -L 9090:127.0.0.1:9090 <user>@<your-server>
```

Alertmanager publishes no port on the host. Firing alerts are visible in Prometheus under `/alerts`.

### Dashboards

Two dashboards are auto-provisioned from `monitoring/grafana/dashboards/`: `jaot-overview.json` and `solver-workers.json`. Grafana loads them on startup and re-reads the files every 30 seconds. No manual import is required.

### Alert Rules

48 alerts organized into 14 groups. The core operational groups:

| Group | Rules | Key alerts |
|-------|-------|------------|
| `jaot-api` | 6 | HighApiErrorRate (>10% 5xx), HighApiLatencyP99 (>5s), ApiDown, ApiDbPoolSaturated (>90%), ApiDbPoolNearCapacity (>75%), WorkerMetricsDown |
| `jaot-infrastructure` | 4 | ContainerOomKilled, HighDiskUsage (>85%), HostHighMemoryUsage (>90%), HostHighCpuUsage (>85%) |
| `jaot-postgres` | 4 | PostgresDown, DbConnectionPoolExhausted (>90%), PostgresHighConnectionCount (>80%), PostgresDeadlocks |
| `jaot-rabbitmq` | 4 | RabbitmqDown, CeleryQueueBacklog (>100 msgs), RabbitmqHighMemoryUsage (>85%), RabbitmqUnackedMessages (>50) |
| `jaot-redis` | 2 | RedisDown, RedisHighMemoryUsage (>85%) |
| `jaot-celery` | 6 | CeleryExporterDown, CeleryTaskFailureRateHigh (>10%), CeleryQueueDepthHigh (>50), SolverQueueBacklogWarn (>50), SolverQueueBacklogCritical (>200), DefaultQueueOOMRisk |
| `jaot-containers` | 6 | TlsCertExpiringSoon (<7d), CeleryWorkerDown, ContainerHighMemoryUsage (>85%), ContainerRestarted (1-2 in 10m), ContainerRestarting (>2 in 15m), ContainerMetricsMissing |
| `jaot-backups` | 2 | BackupTooOld (no successful backup in 28 h), BackupMetricAbsent |

Plus `jaot-hexaly-platform-license`, `jaot-qdrant`, `jaot-llm`, `jaot-security`, `contact_form`, and `jaot-queue-routing`. Full rule definitions live in `monitoring/prometheus/alert_rules.yml`.

Critical alerts repeat every 1 hour. Warning alerts repeat every 4 hours. Inhibit rules suppress downstream alerts when the root cause is already firing (e.g., `PostgresDown` inhibits all connection/deadlock alerts).

### Monitoring Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `GRAFANA_ADMIN_USER` | No | Default: `jaot_admin` |
| `GRAFANA_ADMIN_PASSWORD` | Yes | Grafana admin password |
| `ALERT_EMAIL_RECIPIENT` | Yes | Email address for alert notifications |

The Resend API key must be placed at `secrets/resend_api_key` (file-mounted into Alertmanager at `/run/secrets/resend_api_key`). It is never passed as an environment variable.

---

## Database Migrations

Migrations use Alembic and run as a one-shot container via the `migrate` profile:

```bash
# Run pending migrations (--build so the runner carries the migrations of the current checkout)
$COMPOSE --profile migrate run --rm --build migrate

# Check current revision (from API container)
$COMPOSE exec api alembic -c infra/alembic.ini current
```

A migration may DROP or RENAME when that is the right change, but a rollback only restores the container image — never the schema. So any migration that cannot be undone by its own `downgrade()` needs a database backup taken before the deploy, and a line saying so in the deploy plan. The deploy workflow takes that backup itself, right before it migrates.

### Changing `max_connections`

`deploy/config/postgresql.conf` sets `max_connections` (120). Postgres reads it only when it starts. The deploy restarts the app services and never restarts `postgres`, so a new value has no effect until someone restarts that container:

```bash
$COMPOSE restart postgres

# Confirm the new value
docker exec jaot_prod_postgres psql -U jaot -d jaot -c "SHOW max_connections;"
```

The restart takes a few seconds. Requests that need the database fail during that time. The connection budget behind the number is in [05-celery-queue-workers.md](../ARCHITECTURE/05-infrastructure/05-celery-queue-workers.md#pool-sizes).

---

## Local Development (without Docker)

```bash
# Start only the infrastructure dependencies.
# Include qdrant, or RAG silently degrades and the AI assistant loses its grounding.
docker compose up -d postgres rabbitmq redis qdrant

# Backend
cp .env.example .env          # DATABASE_URL etc. already point at localhost
source venv/bin/activate
pip install -r requirements.txt
alembic -c infra/alembic.ini upgrade head
python scripts/ensure_admin_api_key.py
python run.py                 # http://localhost:8001
```

`run.py` applies pending migrations itself when `DEBUG=True`, which is what
`.env.example` sets. With `DEBUG=False` it skips them and you must run the
`migrate` container instead.

```bash
# Frontend — Node 24
cd frontend
npm ci
npm run dev   # http://localhost:3000
```

---

## Logs and Diagnostics

```bash
# Tail logs for a specific service.
# There is no service called "celery_worker" in production — each solver gets
# its own queue-bound worker. Use the exact name from the Services table.
$COMPOSE logs -f api
$COMPOSE logs -f celery_worker_default
$COMPOSE logs -f celery_worker_scip
$COMPOSE logs -f prometheus

# Shell into a container
$COMPOSE exec api bash
$COMPOSE exec postgres psql -U jaot -d jaot

# Restart a service
$COMPOSE restart api

# Log rotation
# json-file driver: max 50MB per file, 10 files retained (cloudflared: 10MB, 5 files)
```

---

## Troubleshooting

**API does not start** — Verify that postgres, rabbitmq, redis and qdrant are healthy:
```bash
$COMPOSE ps
$COMPOSE logs api
```

**Database connection errors:**
```bash
$COMPOSE logs postgres
$COMPOSE exec postgres psql -U jaot -d jaot -c "\dt"
```

**Celery does not process tasks:** find out which queue is stuck first. A solve
sits in `solve_scip`, `solve_highs`, `solve_cbc`, `solve_glpk`, `solve_jaos` or `solve_compare`;
everything else sits in `jaot_default`.
```bash
$COMPOSE logs celery_worker_default
$COMPOSE logs celery_worker_scip
# Queue depth per queue
$COMPOSE exec rabbitmq rabbitmqctl list_queues name messages consumers
# Or the RabbitMQ management UI at http://localhost:15672
```

**The site is unreachable from outside** — Check the tunnel first: `$COMPOSE logs cloudflared`. `cloudflared` only starts once Caddy is healthy, so an unhealthy Caddy keeps the tunnel down too.

**Frontend does not connect to API** — The production frontend uses `API_PROXY_URL=http://api:8001` and Caddy proxies browser requests from the same origin. Verify Caddy is healthy and the `frontend` network is intact.

**Alertmanager not sending emails** — Verify:
1. `secrets/resend_api_key` exists and contains a valid key
2. `ALERT_EMAIL_RECIPIENT` is set in `.env.production`
3. Check logs: `$COMPOSE logs alertmanager`

**Prometheus targets down** — Check scrape targets at `http://localhost:9090/targets`. A target showing `DOWN` means the exporter is unreachable on the `monitoring` or `backend` network. A Qdrant target answering 401 means `secrets/qdrant_metrics_key` does not hold the `QDRANT_API_KEY` value.

---

## Security Hardening

All production containers run with:
- `no-new-privileges: true`
- `cap_drop: ALL` (minimal capabilities added back per service)
- `read_only: true` filesystem where possible (API, Celery, frontend, migrate)
- Dedicated `tmpfs` mounts for `/tmp` — 256 MB on the API and the Celery
  workers, 64 MB on the smaller services

  **The API's 256 MB is what decides the largest model file a reader can
  import.** An upload is written there twice: once as it arrives (Starlette
  spools any multipart part over 1 MB) and once when the importer hands the
  file to SCIP. `app/shared/core/upload_capacity.py` checks Content-Length
  against the free space before reading the body and answers 413 with what the
  server can take, so raising the ceiling means raising this `tmpfs`.
- Memory limits enforced per container (32 MB to 5 GB)
- Monitoring ports bound to `127.0.0.1` only
- Docker socket mounted read-only (cAdvisor only)

### Pre-deployment Checklist

- [ ] All `[REQUIRED]` variables and `TUNNEL_TOKEN` set in `.env.production`
- [ ] `secrets/resend_api_key` and `secrets/qdrant_metrics_key` created
- [ ] Default passwords changed (PostgreSQL, RabbitMQ, Redis, Grafana)
- [ ] `JWT_SECRET` generated with `openssl rand -hex 32`, and a copy of `.env.production` kept off the server
- [ ] The Cloudflare tunnel's public hostname routes to `http://caddy:80`
- [ ] Migrations applied before starting the stack
- [ ] Backup cron installed (`bash deploy/backup.sh --install-cron`)
