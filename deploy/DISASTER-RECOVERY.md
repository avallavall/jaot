# JAOT Disaster Recovery Runbook

Domain: jaot.io
Deploy directory on the server: `/opt/jaot`
Compose files: `deploy/docker-compose.prod.yml` plus the overlay `deploy/docker-compose.home.yml`

All commands run on the server. The `docker compose` commands assume this shorthand, set once per shell:

```bash
cd /opt/jaot
COMPOSE="docker compose -f deploy/docker-compose.prod.yml -f deploy/docker-compose.home.yml --env-file .env.production"
```

Always pass both files and the env file. `up -d` with the base file alone would recreate the containers without the overlay: registry images instead of the locally built ones, and Caddy's Let's Encrypt config instead of the tunnel one.

---

## Table of Contents

1. [Database Restore](#1-database-restore)
2. [Service Recovery](#2-service-recovery)
3. [Rollback](#3-rollback)
4. [Common Incidents](#4-common-incidents)
5. [Monitoring and Alerts](#5-monitoring-and-alerts)
6. [Solver License Management (Hexaly BYOL)](#6-solver-license-management-hexaly-byol)
7. [Backup Verification](#7-backup-verification)
8. [The JWT_SECRET and What It Encrypts](#8-the-jwt_secret-and-what-it-encrypts)

---

## 1. Database Restore

### 1.1 List Available Backups

```bash
bash /opt/jaot/deploy/restore.sh --list
```

This prints all backups organized by tier (daily, weekly, monthly) from `/opt/jaot/backups/`.

### 1.2 Restore from a Local Backup

```bash
bash /opt/jaot/deploy/restore.sh /opt/jaot/backups/daily/jaot_2026-03-25_0300.dump
```

The restore process:

1. Validates the backup file with `pg_restore --list`
2. Stops application services (api, the seven Celery workers other than Hexaly, celery_beat, frontend). If they cannot be stopped, the restore aborts
3. Runs `pg_restore -U jaot -d jaot --clean --if-exists` inside the `jaot_prod_postgres` container
4. Verifies the restore (table count, row count sanity check on `users` and `organizations`)
5. Starts the stopped services again

**Note:** `pg_restore` may return a non-zero exit code for non-fatal warnings (e.g., "relation does not exist" during `--clean`). The script treats these as warnings, not failures.

**After a backup older than the last migration**, bring the schema up to date. The script does not do it, and the code that starts expects the current one:

```bash
$COMPOSE --profile migrate run --rm migrate
$COMPOSE restart api
```

**The secrets of the admin panel** (Anthropic key, mail password...) come back with the backup:

- A backup from before they were encrypted (3.12.0 and older) holds them in plain text. They work at once, and the API encrypts them when it starts.
- A later one holds them encrypted, and needs the `JWT_SECRET` the server had when it was taken. With another one, see [§8](#8-the-jwt_secret-and-what-it-encrypts).

### 1.3 Restore from Offsite

Requires `STORAGEBOX_USER` set in `/opt/jaot/.env.production`.

```bash
# Restore the most recent offsite backup
bash /opt/jaot/deploy/restore.sh --from-offsite

# Restore a backup from a specific date
bash /opt/jaot/deploy/restore.sh --from-offsite 2026-03-20
```

The script:
1. Fetches backups from the offsite storage host (configured via `STORAGEBOX_USER`) at `jaot-backups/daily/` via rsync over SSH port 23
2. Finds the most recent `.dump` file matching the date pattern
3. Proceeds with the standard restore process (stop services, pg_restore, verify, restart)
4. Cleans up the temporary download directory

### 1.4 Restore Encrypted Backups

If backups were encrypted with GPG (indicated by a `.gpg` extension), the restore script handles decryption automatically.

**Prerequisite:** The encryption key must exist at `/opt/jaot/.backup-key.gpg`.

```bash
# Works the same as a normal restore -- decryption is automatic
bash /opt/jaot/deploy/restore.sh /opt/jaot/backups/daily/jaot_2026-03-25_0300.dump.gpg
```

If the key is missing, the script exits with:
`Backup is encrypted but no key found at /opt/jaot/.backup-key.gpg`

**Recovery if key is lost:** Restore from an unencrypted backup (if available) or from the offsite backup target (backups are synced in whatever format they were created).

### 1.5 Verification After Restore

The restore script performs automatic verification:

- **Table count:** Queries `information_schema.tables` -- fails if zero tables found
- **Row count sanity check:** Counts rows in `users` and `organizations` tables

To manually verify:

```bash
# Check table count
docker exec jaot_prod_postgres psql -U jaot -d jaot -c \
  "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE';"

# Check key tables
docker exec jaot_prod_postgres psql -U jaot -d jaot -c \
  "SELECT 'users' as tbl, count(*) FROM users UNION ALL SELECT 'organizations', count(*) FROM organizations;"

# Verify the API is responding (port 8001 is not published on the host)
docker inspect --format='{{.State.Health.Status}}' jaot_prod_api
curl -s https://jaot.io/api/v2/health/status
```

---

## 2. Service Recovery

### 2.1 Container Names

| Service | Container Name | Memory Limit |
|---------|---------------|-------------|
| PostgreSQL | `jaot_prod_postgres` | 2560 MB |
| Redis | `jaot_prod_redis` | 384 MB |
| RabbitMQ | `jaot_prod_rabbitmq` | 512 MB |
| Qdrant (RAG) | `jaot_prod_qdrant` | 384 MB |
| API (FastAPI) | `jaot_prod_api` | 5 GB |
| Celery Worker (default) | `jaot_prod_celery_default` | 512 MB |
| Celery Worker (SCIP) | `jaot_prod_celery_scip` | 5 GB |
| Celery Worker (HiGHS) | `jaot_prod_celery_highs` | 1.5 GB |
| Celery Worker (CBC) | `jaot_prod_celery_cbc` | 1.5 GB |
| Celery Worker (GLPK) | `jaot_prod_celery_glpk` | 1.5 GB |
| Celery Worker (JAOS) | `jaot_prod_celery_jaos` | 1.5 GB |
| Celery Worker (compare) | `jaot_prod_celery_compare` | 3 GB |
| Celery Worker (Hexaly) | `jaot_prod_celery_hexaly` | 2 GB |
| Celery Beat | `jaot_prod_beat` | 256 MB |
| Frontend (Next.js) | `jaot_prod_frontend` | 1 GB |
| Caddy (reverse proxy) | `jaot_prod_caddy` | 256 MB |
| cloudflared (Cloudflare tunnel) | `jaot_home_cloudflared` | 128 MB |
| Prometheus | `jaot_prod_prometheus` | 512 MB |
| Grafana | `jaot_prod_grafana` | 384 MB |
| Alertmanager | `jaot_prod_alertmanager` | 64 MB |
| Node Exporter | `jaot_prod_node_exporter` | 64 MB |
| cAdvisor | `jaot_prod_cadvisor` | 256 MB |
| Postgres Exporter | `jaot_prod_postgres_exporter` | 64 MB |
| Redis Exporter | `jaot_prod_redis_exporter` | 32 MB |
| Blackbox Exporter | `jaot_prod_blackbox` | 32 MB |
| Celery Exporter | `jaot_prod_celery_exporter` | 256 MB |

### 2.2 Restart an Individual Service

```bash
cd /opt/jaot

# Restart a single service without touching its dependencies
$COMPOSE up -d --no-deps <service>

# Examples:
$COMPOSE up -d --no-deps api
$COMPOSE up -d --no-deps celery_worker_scip
$COMPOSE up -d --no-deps frontend
$COMPOSE up -d --no-deps caddy
$COMPOSE up -d --no-deps cloudflared
```

There is no service called `celery_worker`: each queue has its own worker (`celery_worker_default`, `_scip`, `_highs`, `_cbc`, `_glpk`, `_jaos`, `_compare`).

### 2.3 Restart the Entire Stack

```bash
cd /opt/jaot

# Graceful restart (recommended)
$COMPOSE down
$COMPOSE up -d

# Hard restart (if containers are stuck)
$COMPOSE kill
$COMPOSE up -d
```

### 2.4 Check Service Health

```bash
# All services at once
$COMPOSE ps

# Specific container health
docker inspect --format='{{.State.Health.Status}}' jaot_prod_api
docker inspect --format='{{json .State.Health}}' jaot_prod_api
```

**Health check endpoints:**

| Service | Health Check |
|---------|-------------|
| API | `python -c "import urllib.request; urllib.request.urlopen('http://localhost:8001/api/v2/health/status')"` |
| Celery Worker | `celery -A app.shared.core.celery_app inspect ping --timeout 5` |
| Celery Beat | PID file check: `kill -0 $(cat /tmp/celery-beat.pid)` |
| Frontend | `wget --spider -q http://127.0.0.1:3000/en` |
| Caddy | `wget --no-verbose --tries=1 --spider --header=Host:jaot.io http://localhost:80` |
| PostgreSQL | `pg_isready -U $POSTGRES_USER` |
| Redis | `REDISCLI_AUTH=$REDIS_PASSWORD redis-cli ping` |
| RabbitMQ | `rabbitmq-diagnostics -q ping` |
| Alertmanager | `wget --spider -q http://localhost:9093/-/healthy` |

### 2.5 Read Logs

```bash
cd /opt/jaot

# Follow logs for a specific service
$COMPOSE logs -f api
$COMPOSE logs -f celery_worker_default
$COMPOSE logs -f celery_worker_scip
$COMPOSE logs -f frontend
$COMPOSE logs -f postgres
$COMPOSE logs -f caddy

# Last 100 lines of a service
$COMPOSE logs --tail=100 api

# All services (combined)
$COMPOSE logs -f

# Direct Docker logs (with timestamps)
docker logs --since 30m jaot_prod_api
docker logs --since 1h --timestamps jaot_prod_celery_scip
```

**Log configuration:** All containers use the `json-file` log driver with `max-size: 50m` and `max-file: 10` (500 MB max per service); `cloudflared` keeps 5 files of 10 MB.

**Backup logs:**
- Backup log: `/opt/jaot/backups/backup.log`
- Restore log: `/opt/jaot/backups/restore.log`

---

## 3. Rollback

### 3.1 Rollback a Deploy

There is no rollback command and no `:rollback` image tag. The deploy workflow (`.github/workflows/deploy.yml`) always builds `origin/main` on the server and prunes the images it replaced, so going back means building the older code again.

**Preferred: revert on `main`.** Revert the bad commit and push. When CI passes, the deploy workflow rebuilds and restarts the stack like any other deploy.

```bash
git revert <bad-commit>
git push origin main
```

### 3.2 Rollback by Hand on the Server

Use this when CI is unavailable or too slow for the incident.

```bash
cd /opt/jaot
git log --oneline -10            # find the last known-good commit
git checkout <commit-hash>
$COMPOSE up -d --build
```

The next deploy runs `git checkout main` and `git reset --hard origin/main`, so this state lasts only until then. Fix or revert `main` before the next push.

### 3.3 If Only the Database Needs Fixing

```bash
bash /opt/jaot/deploy/restore.sh --list
bash /opt/jaot/deploy/restore.sh /opt/jaot/backups/daily/<latest-good-backup>.dump
```

Every deploy takes a dump right before it migrates. The one the bad deploy took (the last file in `daily/` written before its migration ran) is the pre-migration state; anything written to the database after it is lost on restore.

### 3.4 Database Rollback Warning

**Rollback does NOT revert database migrations.** A rollback restores the container images, not the schema. A migration may DROP or RENAME when that is the right change (owner, 2026-08-02). Such a migration needs a backup taken before the deploy and a note in the deploy plan, because restoring that backup is the only way back.

### 3.5 Going Back Past the Encrypted Secrets

3.12.0 and older cannot read the secrets that a later version encrypted: they would send the encrypted text as the mail password and as the Anthropic key. Decrypt them before starting the older code, with the application stopped. An API that restarts in between encrypts them again.

```bash
cd /opt/jaot
$COMPOSE stop api celery_worker_default celery_beat
$COMPOSE --profile migrate run --rm migrate \
  alembic -c infra/alembic.ini downgrade 20261217_drop_user_columns
git checkout <older-commit>
$COMPOSE up -d --build
```

Reverting on `main` alone ([§3.1](#31-rollback-a-deploy)) does not work here: the revert removes the migration file, and the deploy stops at the migration step because it does not know the revision the database is at. Run the block above first, then push the revert.

---

## 4. Common Incidents

### 4.1 Database Connection Exhaustion

**Alert:** `DbConnectionPoolExhausted` (critical, >90% of max connections) or `PostgresHighConnectionCount` (warning, >80%)

**Symptoms:** API returns 500 errors, new connections refused.

**PostgreSQL config:** `max_connections = 120` (from `deploy/config/postgresql.conf`). Postgres reads it only at start; see `docs/operations/DEPLOYMENT.md#changing-max_connections`.
**App pool:** `DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=5` on each API process, `celery_worker_default`, `celery_worker_scip` and `celery_beat`; 2/2 on the five single-concurrency workers. Worst case ≈ 90 connections, ≈ 100 with the Hexaly profile. The budget is in `docs/ARCHITECTURE/05-infrastructure/05-celery-queue-workers.md#pool-sizes`.

**Diagnosis:**

```bash
# Check current connections
docker exec jaot_prod_postgres psql -U jaot -d jaot -c \
  "SELECT state, count(*) FROM pg_stat_activity GROUP BY state ORDER BY count DESC;"

# Check connections by application
docker exec jaot_prod_postgres psql -U jaot -d jaot -c \
  "SELECT application_name, state, count(*) FROM pg_stat_activity GROUP BY 1, 2 ORDER BY 3 DESC;"

# Find long-running queries
docker exec jaot_prod_postgres psql -U jaot -d jaot -c \
  "SELECT pid, now() - pg_stat_activity.query_start AS duration, query, state
   FROM pg_stat_activity
   WHERE state != 'idle'
   ORDER BY duration DESC
   LIMIT 10;"
```

**Resolution:**

```bash
# 1. Kill idle connections older than 5 minutes
docker exec jaot_prod_postgres psql -U jaot -d jaot -c \
  "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE state = 'idle' AND query_start < now() - interval '5 minutes';"

# 2. Restart the API and Celery to reset all connection pools
$COMPOSE restart api celery_worker_default celery_worker_scip celery_worker_highs \
  celery_worker_cbc celery_worker_glpk celery_worker_jaos celery_worker_compare celery_beat
```

### 4.2 Redis Memory Full

**Alert:** `RedisHighMemoryUsage` (warning, >85% of max)

**Redis config:** `maxmemory 256mb`, `maxmemory-policy allkeys-lru` (from `deploy/config/redis.conf`)

**Diagnosis:**

```bash
# The password is not in your shell: read it from the env file first
REDIS_PASSWORD=$(grep '^REDIS_PASSWORD=' /opt/jaot/.env.production | cut -d= -f2-)

# Check memory usage
docker exec jaot_prod_redis redis-cli -a "$REDIS_PASSWORD" INFO memory

# Check largest keys
docker exec jaot_prod_redis redis-cli -a "$REDIS_PASSWORD" --bigkeys
```

**Resolution:**

Redis is configured with `allkeys-lru` eviction, so it will automatically evict least-recently-used keys when memory is full. The data stored (rate limit counters, the Celery result backend) is ephemeral.

```bash
# If you need to empty it immediately. Rate limits and cache rebuild, but solves that are
# running or not yet fetched lose their stored result. FLUSHALL does not exist here: it is
# turned off in deploy/config/redis.conf.
docker exec -e REDISCLI_AUTH="$REDIS_PASSWORD" jaot_prod_redis \
  sh -c 'redis-cli --scan | xargs -r redis-cli DEL'

# Restart Redis
$COMPOSE restart redis
```

### 4.3 RabbitMQ Queue Backlog

**Alerts:**
- `CeleryQueueBacklog` (warning, >100 messages ready for >10 minutes)
- `RabbitmqUnackedMessages` (warning, >50 unacked messages for >10 minutes)

**Diagnosis:**

```bash
# Check queue status via management API (bound to 127.0.0.1:15672)
docker exec jaot_prod_rabbitmq rabbitmqctl list_queues name messages_ready messages_unacknowledged consumers

# Check if Celery workers are connected (inspect asks every worker, from any worker container)
docker exec jaot_prod_celery_default celery -A app.shared.core.celery_app inspect active
docker exec jaot_prod_celery_default celery -A app.shared.core.celery_app inspect reserved
```

Queues: `jaot_default` (email, webhooks, cron) and one per solver worker — `solve_scip`, `solve_highs`, `solve_cbc`, `solve_glpk`, `solve_jaos`, `solve_compare` (plus `solve_hexaly` with the Hexaly profile). The service for a queue is `celery_worker_<name>`, its container `jaot_prod_celery_<name>`.

**Resolution:**

```bash
# 1. Check if the worker of the backed-up queue is alive (example: solve_scip)
docker inspect --format='{{.State.Health.Status}}' jaot_prod_celery_scip

# 2. Restart that worker
$COMPOSE restart celery_worker_scip

# 3. If the queue is poisoned (stuck messages), purge it. The messages are lost.
docker exec jaot_prod_rabbitmq rabbitmqctl purge_queue solve_scip

# 4. Restart Celery Beat (cron scheduler) if scheduled tasks are affected
$COMPOSE restart celery_beat
```

### 4.4 Disk Space Full

**Alert:** `HighDiskUsage` (warning, <15% free)

**Diagnosis:**

```bash
# Check disk usage
df -h /

# Check Docker disk usage
docker system df
docker system df -v

# Check backup directory size
du -sh /opt/jaot/backups/*

# Check Docker log sizes
du -sh /var/lib/docker/containers/*/
```

**Resolution:**

```bash
# 1. Prune Docker resources (images, containers, build cache older than 7 days)
docker system prune -f --filter 'until=168h'

# 2. Prune dangling and unused images
docker image prune -a -f

# 3. Manually prune old backups (beyond normal retention)
ls -la /opt/jaot/backups/daily/
rm /opt/jaot/backups/daily/jaot_2026-03-01_0300.dump  # remove specific old backups

# 4. Clear Docker build cache (each deploy already trims it to 10 GB)
docker builder prune -f

# 5. Check and truncate large log files
truncate -s 0 /opt/jaot/backups/backup.log
```

### 4.5 TLS Certificate Issues

**Alert:** `TlsCertExpiringSoon` (warning, <7 days until expiry)

With the tunnel overlay, TLS ends at the Cloudflare edge. Caddy runs with `auto_https off` (`deploy/config/Caddyfile.home`) and holds no certificate, so the certificate the alert probes on `jaot.io:443` is the one Cloudflare serves. Restarting Caddy does not renew anything.

**Diagnosis:**

```bash
# Check current certificate from outside
openssl s_client -connect jaot.io:443 -servername jaot.io </dev/null 2>/dev/null | openssl x509 -noout -dates

# Check that the tunnel is connected
docker logs --since 1h jaot_home_cloudflared 2>&1 | tail -50
```

**Resolution:** the certificate is managed on the Cloudflare side. If the site is unreachable rather than serving an old certificate, restart the tunnel:

```bash
$COMPOSE restart cloudflared
```

### 4.6 OOM Kills

**Alert:** `ContainerOomKilled` (critical, immediate) or `ContainerHighMemoryUsage` (warning, >85% of limit)

**Diagnosis:**

```bash
# Check system-wide OOM events
dmesg | grep -i "oom\|killed process" | tail -20

# Check which containers were killed
docker ps -a --filter "status=exited" --format "{{.Names}} {{.Status}}"

# Check container memory usage
docker stats --no-stream --format "table {{.Name}}\t{{.MemUsage}}\t{{.MemPerc}}"
```

**Resolution:**

```bash
# 1. Restart the killed container
$COMPOSE up -d --no-deps <service>

# 2. Check if the problem is the SCIP solver (celery_worker_scip, or the api on import/export)
docker logs --since 30m jaot_prod_celery_scip | grep -i "memory\|oom\|killed"
docker logs --since 30m jaot_prod_api | grep -i "memory\|oom\|killed"

# 3. If OOM kills are recurring, check for memory leaks
docker stats --format "table {{.Name}}\t{{.MemUsage}}"
# Watch for steadily increasing memory over time
```

The memory limit of every container is in the table in [§2.1](#21-container-names).

---

## 5. Monitoring and Alerts

### 5.1 Where to Check Alerts

**Alertmanager** publishes no port on the host: it is reachable only inside the `monitoring` Docker network. Two ways to see what is firing:

```bash
# Prometheus UI (see 5.3): http://localhost:9090/alerts

# Or ask Alertmanager from inside its container
docker exec jaot_prod_alertmanager amtool alert query --alertmanager.url=http://localhost:9093
```

**Alert routing:** All alerts are sent via email to the address in `ALERT_EMAIL_RECIPIENT` (set in `.env.production`, substituted into the Alertmanager config at container start) through Resend SMTP (`smtp.resend.com:587`). Critical alerts repeat every 1 hour; warnings repeat every 4 hours.

**Alert inhibition rules:**
- If PostgreSQL is down, connection pool and deadlock alerts are suppressed
- If RabbitMQ is down, queue backlog and unacked message alerts are suppressed
- If Redis is down, Redis memory alerts are suppressed
- If a critical alert fires, the corresponding warning-severity alert is suppressed

### 5.2 How to Access Grafana

Grafana runs at `127.0.0.1:3001` on the server.

```bash
# SSH tunnel to access Grafana
ssh -L 3001:127.0.0.1:3001 <user>@<your-server>
# Then open http://localhost:3001 in your browser
```

**Credentials:** Username is `jaot_admin` (or `GRAFANA_ADMIN_USER` from `.env.production`). Password is set via `GRAFANA_ADMIN_PASSWORD` in `.env.production`.

**Data sources:** Prometheus (auto-provisioned).

**Dashboards:** Auto-provisioned from `/opt/jaot/monitoring/grafana/dashboards/`.

### 5.3 How to Access Prometheus

```bash
# SSH tunnel
ssh -L 9090:127.0.0.1:9090 <user>@<your-server>
# Then open http://localhost:9090 in your browser
```

Prometheus retains data for 15 days (`--storage.tsdb.retention.time=15d`).

### 5.4 How to Access RabbitMQ Management UI

```bash
# SSH tunnel
ssh -L 15672:127.0.0.1:15672 <user>@<your-server>
# Then open http://localhost:15672 in your browser
```

Credentials: `RABBITMQ_USER` and `RABBITMQ_PASS` from `.env.production`.

### 5.5 Silence Alerts During Maintenance

Alertmanager has no published port, so silences are managed with `amtool` inside its container:

```bash
AM="docker exec jaot_prod_alertmanager amtool --alertmanager.url=http://localhost:9093"

# Create a 2-hour silence for all alerts
$AM silence add 'alertname=~".+"' --duration=2h --author=operator --comment="Planned maintenance"

# List active silences
$AM silence query

# Delete a silence
$AM silence expire <silence-id>
```

### 5.6 Active Alert Rules

**47 alert rules across 14 groups** (see `monitoring/prometheus/alert_rules.yml`):

| Alert | Severity | Condition |
|-------|----------|-----------|
| **API** | | |
| HighApiErrorRate | critical | >10% of requests returning 5xx for 5m |
| HighApiLatencyP99 | warning | P99 latency >5s for 5m (excludes /solve) |
| ApiDown | critical | Prometheus cannot scrape API metrics for 1m |
| **Infrastructure** | | |
| ContainerOomKilled | critical | Any OOM kill on host (immediate) |
| HighDiskUsage | warning | <15% disk space free for 5m |
| HostHighMemoryUsage | warning | <10% available RAM for 5m |
| HostHighCpuUsage | warning | >85% CPU for 5m |
| **PostgreSQL** | | |
| DbConnectionPoolExhausted | critical | >90% of max_connections for 5m |
| PostgresDown | critical | Exporter cannot connect for 1m |
| PostgresHighConnectionCount | warning | >80% of max_connections for 5m |
| PostgresDeadlocks | warning | Deadlocks occurring for 5m |
| **RabbitMQ** | | |
| CeleryQueueBacklog | warning | >100 ready messages for 10m |
| RabbitmqDown | critical | Node not responding for 1m |
| RabbitmqHighMemoryUsage | warning | >85% of memory limit for 5m |
| RabbitmqUnackedMessages | warning | >50 unacked messages for 10m |
| **Redis** | | |
| RedisDown | critical | Redis unreachable for 1m |
| RedisHighMemoryUsage | warning | >85% of maxmemory for 5m |
| **Celery** | | |
| CeleryExporterDown | critical | Celery exporter unreachable for 5m |
| CeleryTaskFailureRateHigh | warning | >10% task failure rate |
| CeleryQueueDepthHigh | warning | >50 messages in any queue |
| **Containers** | | |
| TlsCertExpiringSoon | warning | Certificate expires within 7 days |
| CeleryWorkerDown | critical | Container not seen for 2m |
| ContainerHighMemoryUsage | warning | >85% of memory limit for 5m |
| ContainerRestarted | warning | 1 or 2 restarts in 10m |
| ContainerRestarting | warning | >2 restarts in 15m |
| ContainerMetricsMissing | warning | cAdvisor exports no container names for 10m |
| **Backups** | | |
| BackupTooOld | critical | No successful backup in the last 28 hours |
| BackupMetricAbsent | critical | Backup metric missing for 2h |
| *(+ 19 more rules: 2 in jaot-api, 3 in jaot-celery, and the jaot-hexaly-platform-license, jaot-qdrant, jaot-llm, jaot-security, contact_form, jaot-queue-routing groups)* | | |

### 5.7 Contact Information

- **Alert recipient:** the `ALERT_EMAIL_RECIPIENT` value in `.env.production`
- **Alert sender:** JAOT Alerts <noreply@jaot.io>
- **SMTP provider:** Resend (smtp.resend.com:587)
- **SMTP credential location:** `/opt/jaot/secrets/resend_api_key` (mounted into Alertmanager container)

---

## 6. Solver License Management (Hexaly BYOL)

Hexaly uses an instance-level platform license. The deploy operator mounts a single `.lic` file (BYOL) at `/etc/jaot/hexaly.lic` into the `celery_worker_hexaly` container. There is no per-organization license upload, no database table for licenses, and no encryption key rotation — the license is a plaintext file on the deploy host.

### 6.1 Hexaly Worker Recovery

The `celery_worker_hexaly` service runs a dedicated Docker image (`jaot-worker-hexaly`) that carries the `hexaly` SDK. The base `jaot-worker` image does NOT have the SDK — routing a Hexaly task to a base worker would fail with `Hexaly SDK is not installed on this worker`.

At container startup `HexalyAdapter.__init__` reads `/etc/jaot/hexaly.lic` and fails fast (RuntimeError → Docker healthcheck marks the container unhealthy) if the file is missing or already expired. The other workers are unaffected.

**Verify the Hexaly worker is healthy:**

```bash
docker inspect --format='{{.State.Health.Status}}' jaot_prod_celery_hexaly
docker logs --tail=50 jaot_prod_celery_hexaly 2>&1 | grep -E "solve_hexaly|ready"
```

Expected log lines at worker startup:
```
Platform Hexaly license loaded: fingerprint=<8-hex> expires_at=...
[tasks] ... (hexaly@<hostname>) ready.
... Connected to amqp://...
... [queues] ... solve_hexaly exchange=solve_hexaly(direct) ...
```

**Restart only the Hexaly worker:**

```bash
$COMPOSE --profile hexaly up -d --no-deps celery_worker_hexaly
```

**Build the image.** Neither compose file builds `jaot-worker-hexaly` and CI does not publish it. Build it on the host from `deploy/docker/Dockerfile.worker.hexaly`, which extends the base worker image (built by a normal deploy) and installs `requirements-hexaly.txt`, then start the worker:

```bash
cd /opt/jaot
docker build -f deploy/docker/Dockerfile.worker.hexaly -t ghcr.io/avallavall/jaot-worker-hexaly:latest .
$COMPOSE --profile hexaly up -d --no-deps celery_worker_hexaly
```

Rebuild it after a deploy that changes the worker code: the deploy workflow rebuilds the base worker image but not this one. Deployments without Hexaly leave the profile off; the rest of the stack is unaffected.

### 6.2 `hexaly` Wheel Source

The Hexaly worker image installs the pinned SDK from `requirements-hexaly.txt` (wheel served from `https://pip.hexaly.com`) — it is an optional extra, NOT part of `requirements.txt`. The index is public; the commercial gate is the runtime license (BYOL), not the SDK wheel itself. Pin bumps go through a dedicated plan — the HxSolutionStatus enum ordinals have changed between minor versions before, and our adapter's name-based fallback catches that but should not be relied on silently.

### 6.3 License Lifecycle (BYOL — instance level)

1. **Operator obtains a `.lic` file** from Hexaly support (one file per deployment instance).
2. **Place the file on the deploy host** at a path that will be bind-mounted into the container, e.g.:
   ```bash
   sudo cp hexaly.lic /etc/jaot/hexaly.lic
   sudo chown root:root /etc/jaot/hexaly.lic
   sudo chmod 600 /etc/jaot/hexaly.lic
   ```
3. **Ensure the volume mount is configured** in `deploy/docker-compose.prod.yml` under the `celery_worker_hexaly` service:
   ```yaml
   volumes:
     - /etc/jaot/hexaly.lic:/etc/jaot/hexaly.lic:ro
   ```
4. **Restart the Hexaly worker** so `HexalyAdapter.__init__` picks up the new file:
   ```bash
   cd /opt/jaot
   $COMPOSE --profile hexaly up -d --no-deps celery_worker_hexaly
   ```
5. **Verify the worker is healthy** (see §6.1 above). The startup log should include `Platform Hexaly license loaded` with the file's sha256-prefix fingerprint and parsed `expires_at`.
6. **Per-solve activation:** `hexaly_license_scope()` injects the license plaintext into `HX_LICENSE_CONTENT` for the duration of the solve only, then clears it — defense-in-depth so a leaked exception cannot carry the license to the next task on the same worker process.
7. **Expiry monitoring:** the Hexaly worker reads the file at each Prometheus scrape and reports `jaot_hexaly_platform_license_days_remaining` (Alertmanager alert group `jaot-hexaly-platform-license`). The value is `-1` (sentinel) when the expiry line cannot be parsed. Without the Hexaly worker there is no such metric.

### 6.4 Replacing / Rotating the License

License rotation = swap the `.lic` file on the deploy host and restart the Hexaly worker. There is no encryption-key rotation.

**Procedure:**

1. **Place the new `.lic` on the deploy host:**
   ```bash
   sudo cp new-hexaly.lic /etc/jaot/hexaly.lic
   sudo chown root:root /etc/jaot/hexaly.lic
   sudo chmod 600 /etc/jaot/hexaly.lic
   ```

2. **Restart the Hexaly worker:**
   ```bash
   cd /opt/jaot
   $COMPOSE --profile hexaly up -d --no-deps celery_worker_hexaly
   ```

3. **Confirm the worker picked up the new license** — the startup log must show the new fingerprint (sha256[:8] of the new `.lic`):
   ```bash
   docker logs jaot_prod_celery_hexaly 2>&1 | grep "Platform Hexaly license loaded"
   ```

**Failure modes:**

- Worker exits immediately after restart: the new `.lic` is missing from the mount path, or has already expired. Check the path and file permissions, then verify the expiry date in the file.
- `RuntimeError: Platform Hexaly license expired`: the new `.lic` has a past `EXPIRES=` date. Obtain a renewed file from Hexaly support.

---

## 7. Backup Verification

### 7.1 Dry-Run Restore (Validate Without Restoring)

```bash
bash /opt/jaot/deploy/restore.sh --dry-run /opt/jaot/backups/daily/jaot_2026-03-25_0300.dump
```

This:
1. Checks the file exists and reports its size
2. Decrypts if needed (`.gpg` files)
3. Validates with `pg_restore --list` (reads the table of contents without restoring)
4. Prints the first 30 lines of the TOC
5. Does **not** stop services or modify the database

### 7.2 Verify Backup Integrity

```bash
# Read the whole archive, not just its table of contents: this is the check backup.sh runs.
# (`pg_restore --list` passes a dump that was truncated mid-write.)
docker exec -i jaot_prod_postgres pg_restore -f /dev/null < /opt/jaot/backups/daily/jaot_2026-03-25_0300.dump
echo $?  # 0 = valid, non-zero = corrupt

# Check file size (should be non-zero, typically several MB)
ls -lh /opt/jaot/backups/daily/
```

### 7.3 Backup Schedule and Retention

**Schedule:** Daily at 03:00 UTC (cron: `0 3 * * *`)

**Cron entry:**
```
0 3 * * * /opt/jaot/deploy/backup.sh >> /opt/jaot/backups/backup.log 2>&1
```

Install or reinstall the cron job:
```bash
/opt/jaot/deploy/backup.sh --install-cron
```

**Backup format:** `pg_dump` custom format (`-Fc`), compressed by default, supports parallel restore. `backup.sh` writes the dump as `.partial`, reads it back in full, and only then names it `.dump`; one that fails the check is kept as `.corrupt` and never restored or pruned by the scripts.

**Retention policy:**

| Tier | Location | Keep Count | Max Age | Promotion |
|------|----------|------------|---------|-----------|
| Daily | `/opt/jaot/backups/daily/` | 7 minimum | 7 days | Every backup |
| Weekly | `/opt/jaot/backups/weekly/` | 4 minimum | 28 days | Sundays |
| Monthly | `/opt/jaot/backups/monthly/` | 3 minimum | 90 days | 1st of month |

Backups are never deleted below the minimum keep count, even if they exceed the max age.

**Encryption:** If `/opt/jaot/.backup-key.gpg` exists, backups are encrypted with AES-256 (GPG symmetric). The unencrypted `.dump` file is deleted after encryption.

**Offsite sync:** If `STORAGEBOX_USER` is set in `.env.production`, backups are synced to the offsite storage target via rsync over SSH port 23 after each backup run.

**WAL archiving: OFF (since 2026-07-17, after the 2026-07-07 disk-full incident).** `archive_mode = off` in `deploy/config/postgresql.conf` — the cp-based archive failed silently for weeks, `pg_wal` grew to 46.9G and filled the disk, and without base backups a WAL archive never provided real PITR anyway. **There is NO point-in-time recovery: the recovery path is the tiered `pg_dump` backups above** (daily/weekly/monthly + the pre-migrate dump the deploy workflow takes). Any leftover files in `/var/lib/postgresql/wal_archive/` are historical residue, not a recovery source.

### 7.4 Validate Backup System Health

```bash
# Dry-run validation (checks Docker, postgres container, backup dirs, msmtp, offsite config)
/opt/jaot/deploy/backup.sh --dry-run

# Test email notifications
/opt/jaot/deploy/backup.sh --notify-test

# Check backup log for recent runs
tail -50 /opt/jaot/backups/backup.log

# Verify cron is installed
crontab -l | grep backup
```

Each successful run also writes `jaot_backup_last_success_timestamp_seconds` to `/opt/jaot/backups/metrics/jaot_backup.prom`, which node-exporter exposes. The `BackupTooOld` and `BackupMetricAbsent` alerts fire from it.

### 7.5 Manual Backup

```bash
# Run a full backup immediately (outside the cron schedule)
/opt/jaot/deploy/backup.sh

# The script uses flock to prevent concurrent runs -- if a backup is already
# running, the second invocation will exit with:
# "ERROR: Another backup is already running"
```

---

## 8. The JWT_SECRET and What It Encrypts

The `JWT_SECRET` in `/opt/jaot/.env.production` signs the sessions, and it is also what the database's secrets are encrypted with:

- the six of Admin > Settings > Secrets (`platform_settings`), and
- the Anthropic key each organization brings (`organizations.anthropic_api_key_encrypted`).

A database backup does not contain it. That is the point, and it has a consequence: **a backup alone does not bring those secrets back.** Keep a copy of `.env.production` somewhere that is not this server.

The `JWT_SECRET` an admin can type in the panel only signs sessions. It encrypts nothing.

### 8.1 If It Changes or Is Lost

Everything else in the database is intact. What changes:

| What | Effect | What to do |
|------|--------|------------|
| Sessions | Everybody is signed out | Nothing |
| The panel's secrets | Count as not set. Mail stops, and so does the AI assistant | Type them again in Admin > Settings > Secrets |
| A `JWT_SECRET` typed in the panel | Counts as not set. The one in `.env.production` signs | Type it again if you want a separate one |
| An organization's own Anthropic key | Counts as not set. Its calls go to the platform's key | Its owner types it again in the organization's settings |

A secret that is also in `.env.production` (`ANTHROPIC_API_KEY`, `SMTP_PASSWORD`...) is taken from there meanwhile.

The panel marks each one as "Can't be read". The API names them in its log every time it starts:

```bash
docker logs jaot_prod_api 2>&1 | grep "another JWT_SECRET"
docker exec jaot_prod_api python scripts/doctor.py
```

Nothing is erased. If the old `JWT_SECRET` turns up, put it back in `.env.production`, recreate the containers (`$COMPOSE up -d`), and they can be read again.

### 8.2 Changing It on Purpose

1. Have the mail password and the Anthropic key at hand. They cannot be read back from the panel.
2. Change `JWT_SECRET` in `.env.production` (`openssl rand -hex 32`).
3. `$COMPOSE up -d`. A `restart` does not read the file again.
4. Sign in, and type again each secret marked "Can't be read".

### 8.3 Check That the Database Holds No Secret in Plain Text

Every secret that is set has to say `t`. The values are not printed:

```bash
docker exec jaot_prod_postgres psql -U jaot -d jaot -c \
  "SELECT key, starts_with(value, 'enc:v1:') AS encrypted FROM platform_settings
   WHERE value <> '' AND key IN ('JWT_SECRET', 'ANTHROPIC_API_KEY', 'SMTP_PASSWORD',
     'DISCOURSE_SSO_SECRET', 'STORAGE_ACCESS_KEY', 'STORAGE_SECRET_KEY');"
```

Backups taken before the encryption still hold them until retention deletes them: 90 days for the monthly ones.

---

## Quick Reference: Emergency Commands

```bash
# On the server, once per shell
cd /opt/jaot
COMPOSE="docker compose -f deploy/docker-compose.prod.yml -f deploy/docker-compose.home.yml --env-file .env.production"

# Check all containers
$COMPOSE ps

# Restart everything
$COMPOSE down && $COMPOSE up -d

# Roll back: revert the commit on main and let the deploy workflow run (see 3.1)

# List backups
bash /opt/jaot/deploy/restore.sh --list

# Restore latest daily backup
bash /opt/jaot/deploy/restore.sh $(ls -1t /opt/jaot/backups/daily/*.dump* | head -1)

# Restore from offsite
bash /opt/jaot/deploy/restore.sh --from-offsite

# View live logs
$COMPOSE logs -f api celery_worker_default celery_worker_scip

# Open Grafana (from local machine, then visit http://localhost:3001)
ssh -L 3001:127.0.0.1:3001 <user>@<your-server>

# Firing alerts (Alertmanager has no published port)
docker exec jaot_prod_alertmanager amtool alert query --alertmanager.url=http://localhost:9093

# Free disk space
docker system prune -f --filter 'until=168h' && docker image prune -a -f
```
