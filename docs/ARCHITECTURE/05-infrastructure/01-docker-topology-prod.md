# Docker Topology — Production

> Production service topology: a self-hosted server behind a Cloudflare tunnel, run with `deploy/docker-compose.prod.yml` plus the `deploy/docker-compose.home.yml` override. Three Docker networks: frontend, backend, monitoring. Each solver has its own Celery worker.

## Diagram

```mermaid
graph TB
    Internet["Internet"]
    CFEdge["Cloudflare edge<br/>TLS"]

    subgraph Server["Production host"]
        subgraph Frontend_Net["frontend network"]
            Cloudflared["cloudflared<br/>outbound tunnel<br/>128M / 0.5 CPU"]
            Caddy["Caddy (reverse proxy)<br/>plain HTTP :80 + rate limit<br/>256M / 1.0 CPU"]
            Frontend["Frontend Next.js<br/>3000<br/>1G / 2.0 CPU"]
        end

        subgraph Backend_Net["backend network"]
            API["API FastAPI + Uvicorn<br/>8001 internal<br/>5G / 6.0 CPU<br/>4 workers"]

            CeleryDefault["celery_worker_default<br/>-Q jaot_default<br/>512M / 0.5 CPU<br/>concurrency=2"]
            CeleryScip["celery_worker_scip<br/>-Q solve_scip<br/>5G / 4.0 CPU<br/>concurrency=2"]
            CeleryHighs["celery_worker_highs<br/>-Q solve_highs<br/>1.5G / 2.0 CPU<br/>concurrency=1"]
            CeleryCbc["celery_worker_cbc<br/>-Q solve_cbc<br/>1.5G / 2.0 CPU<br/>concurrency=1"]
            CeleryGlpk["celery_worker_glpk<br/>-Q solve_glpk<br/>1.5G / 1.0 CPU<br/>concurrency=1"]
            CeleryJaos["celery_worker_jaos<br/>-Q solve_jaos<br/>1.5G / 1.0 CPU<br/>concurrency=1"]
            CeleryCompare["celery_worker_compare<br/>-Q solve_compare<br/>3G / 2.0 CPU<br/>concurrency=1"]
            CeleryHexaly["celery_worker_hexaly<br/>-Q solve_hexaly<br/>2G / 1.0 CPU<br/>profile: hexaly"]
            CeleryBeat["celery_beat<br/>DatabaseScheduler<br/>128M / 0.5 CPU"]

            PostgreSQL["PostgreSQL 18<br/>5432 internal<br/>2.5G / 2.0 CPU<br/>vol: postgres_data + wal_archive"]
            Redis["Redis 7<br/>6379 internal<br/>384M<br/>vol: redis_data"]
            RabbitMQ["RabbitMQ 3<br/>5672 internal / 15672 (127.0.0.1)<br/>512M / 1.0 CPU<br/>vol: rabbitmq_data"]
            Qdrant["Qdrant (RAG)<br/>6333 internal<br/>384M / 1.0 CPU<br/>vol: qdrant_data"]
        end

        subgraph Monitoring_Net["monitoring network"]
            Prometheus["Prometheus<br/>9090 (127.0.0.1)<br/>512M / 0.5 CPU<br/>vol: prometheus_data"]
            Grafana["Grafana<br/>3001 (127.0.0.1)<br/>256M / 0.5 CPU"]
            Alertmanager["Alertmanager<br/>9093 internal<br/>64M"]

            NodeExp["node-exporter 9100<br/>64M"]
            Cadvisor["cAdvisor 8080<br/>128M"]
            PgExp["postgres-exporter 9187"]
            RedisExp["redis-exporter 9121"]
            CeleryExp["celery-exporter 9808<br/>sha256 pinned"]
            BlackboxExp["blackbox-exporter 9115"]
        end
    end

    Internet -->|HTTPS 443| CFEdge
    CFEdge -->|tunnel| Cloudflared
    Cloudflared -->|HTTP caddy:80| Caddy

    Caddy --> Frontend
    Caddy --> API

    API --> PostgreSQL
    API --> Redis
    API --> RabbitMQ
    API --> Qdrant

    CeleryDefault -->|consume jaot_default| RabbitMQ
    CeleryScip -->|consume solve_scip| RabbitMQ
    CeleryHighs -->|consume solve_highs| RabbitMQ
    CeleryCbc -->|consume solve_cbc| RabbitMQ
    CeleryGlpk -->|consume solve_glpk| RabbitMQ
    CeleryJaos -->|consume solve_jaos| RabbitMQ
    CeleryCompare -->|consume solve_compare| RabbitMQ
    CeleryHexaly -->|consume solve_hexaly| RabbitMQ
    CeleryBeat -->|schedule| RabbitMQ

    CeleryDefault --> PostgreSQL
    CeleryScip --> PostgreSQL
    CeleryHighs --> PostgreSQL
    CeleryCbc --> PostgreSQL
    CeleryGlpk --> PostgreSQL
    CeleryJaos --> PostgreSQL
    CeleryCompare --> PostgreSQL
    CeleryHexaly --> PostgreSQL

    CeleryDefault --> Redis
    CeleryScip --> Redis
    CeleryHighs --> Redis
    CeleryCbc --> Redis
    CeleryGlpk --> Redis
    CeleryJaos --> Redis
    CeleryCompare --> Redis
    CeleryHexaly --> Redis

    Prometheus --> NodeExp
    Prometheus --> Cadvisor
    Prometheus --> PgExp
    Prometheus --> RedisExp
    Prometheus --> CeleryExp
    Prometheus --> BlackboxExp

    Prometheus -->|scrape /metrics| API
    Prometheus -->|scrape 15692| RabbitMQ
    Prometheus -->|scrape| Qdrant

    Prometheus --> Alertmanager
    Grafana -->|query PromQL| Prometheus
    CeleryExp -->|consume| RabbitMQ
```

## Notes

- **How traffic arrives:** TLS ends at the Cloudflare edge. The `cloudflared` container (`deploy/docker-compose.home.yml`) keeps an outbound tunnel open and reaches Caddy at `caddy:80` over the `frontend` network. Caddy runs `deploy/config/Caddyfile.home`: plain HTTP, `auto_https off`, the visitor address taken from `CF-Connecting-IP`. `deploy/config/Caddyfile` (Let's Encrypt) is the variant for a host that faces the internet directly.
- **Images are built on the server**, not pulled: the deploy runs `docker compose ... build` there (see [`../04-database/06-migrations-flow.md`](../04-database/06-migrations-flow.md)).
- **3 Docker networks**: `frontend` (cloudflared, Caddy, Frontend, API, Blackbox), `backend` (API, workers, PostgreSQL, Redis, RabbitMQ, Qdrant), `monitoring` (Prometheus, Grafana, Alertmanager, exporters). Some containers sit on two: the API (`frontend` + `backend`), Caddy and Blackbox (`frontend` + `monitoring`), Prometheus, RabbitMQ and the postgres / redis / celery exporters (`backend` + `monitoring`).
- **Container names** are `jaot_prod_<service>` (for example `jaot_prod_api`, `jaot_prod_celery_scip`, `jaot_prod_beat`); the tunnel is `jaot_home_cloudflared`.
- **One-shot service:** `migrate` (`profiles: ["migrate"]`) runs `alembic upgrade head` during a deploy.
- **Total memory commitment (workers):** SCIP 5G + compare 3G + HiGHS 1.5G + CBC 1.5G + GLPK 1.5G + JAOS 1.5G + default 512M = 14.5G, plus Hexaly 2G when its profile is on. These are limits, not reservations: the solver workers sit near zero until a solve arrives, and only one comparison ever runs at a time.
- **Volumes** (all prefixed `jaot_`): `postgres_data` (daily backup), `wal_archive`, `redis_data`, `rabbitmq_data`, `qdrant_data`, `caddy_data`, `caddy_config`, `prometheus_data`, `grafana_data`, `alertmanager_data`.
- **Security posture:** `cap_drop: ALL`, `read_only: true`, `tmpfs /tmp`, `security_opt: no-new-privileges:true` for all workers.
- **CBC and GLPK workers:** both launch a command-line program as a child process, so a solve there is two processes and the `pids` limit has to allow for it. Their `/tmp` tmpfs is where the model file is written — a model with tens of thousands of variables needs several MB of it.
- **JAOS worker:** the JAOS library runs inside the worker process through ctypes, as HiGHS does. There is no child process and no model file. It gets one CPU because JAOT leaves the JAOS tree batch at its default, so a MIP explores one node at a time.
- **Hexaly worker:** `celery_worker_hexaly` is profile-gated (`profiles: ["hexaly"]`, 2G memory limit); activated with `--profile hexaly` and a platform license mount at `/etc/jaot/hexaly.lic`.
