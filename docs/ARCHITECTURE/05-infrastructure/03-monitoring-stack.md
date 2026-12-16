# Monitoring Stack — Prometheus + Grafana + Alertmanager

> Prometheus scrapes 9 targets and evaluates 47 alert rules in 14 groups. Alertmanager sends every alert by email (Resend SMTP). Grafana listens on port 3001, bound to `127.0.0.1` on the server.

## Diagram

```mermaid
graph TB
    subgraph Collectors["Collectors / Exporters"]
        NodeExp["node-exporter 9100<br/>host metrics"]
        CAdvisor["cAdvisor 8080<br/>container metrics"]
        PgExp["postgres-exporter 9187"]
        RedisExp["redis-exporter 9121"]
        RabbitExp["rabbitmq mgmt 15692"]
        CeleryExp["celery-exporter 9808"]
        QdrantExp["qdrant /metrics 6333"]
        BlackboxExp["blackbox-exporter 9115<br/>TLS + HTTP probe of the public site"]
        AppMetrics["jaot-api /metrics 8001"]
    end

    subgraph TSDB["Time Series DB"]
        Prometheus["Prometheus<br/>retention 15 d<br/>vol prometheus_data"]
    end

    subgraph Alerts["Alert Rules (groups)"]
        API["jaot-api<br/>error rate, latency, down, DB pool"]
        Infra["jaot-infrastructure<br/>OOM, disk, mem, CPU"]
        PG["jaot-postgres<br/>conn pool, deadlocks"]
        Rabbit["jaot-rabbitmq<br/>backlog, unacked"]
        Redis["jaot-redis<br/>down, mem"]
        Celery["jaot-celery (6)<br/>Solver backlog warn/critical<br/>default OOM risk"]
        LLM["jaot-llm<br/>quota, auth, monthly budget"]
        Sec["jaot-security<br/>auth fail, rate-limit"]
        Containers["jaot-containers<br/>TLS cert, worker down, restart loop"]
        Other["jaot-qdrant, jaot-backups,<br/>jaot-queue-routing, contact_form,<br/>jaot-hexaly-platform-license"]
    end

    subgraph Dispatch["Routing"]
        Alertmanager["Alertmanager 9093"]
    end

    subgraph Viz["Visualization"]
        Grafana["Grafana 12.4<br/>3001 (127.0.0.1)"]
    end

    subgraph Notif["Notifications"]
        Email["Email (Resend)<br/>ALERT_EMAIL_RECIPIENT"]
    end

    NodeExp --> Prometheus
    CAdvisor --> Prometheus
    PgExp --> Prometheus
    RedisExp --> Prometheus
    RabbitExp --> Prometheus
    CeleryExp --> Prometheus
    QdrantExp --> Prometheus
    BlackboxExp --> Prometheus
    AppMetrics --> Prometheus

    Prometheus --> Alerts
    Alerts --> Alertmanager
    Alertmanager --> Email

    Prometheus --> Grafana
```

## Grafana Dashboards

| Dashboard | Main panels | Use |
|-----------|---------------------|-----|
| `jaot-overview.json` | Request Rate, Error Rate, Latency, Solve Throughput, Solve Duration, Active Solves, Scrape Target Up | stack health |
| `solver-workers.json` | Queue Depth / Solver, Throughput, P95 Duration, Failure Rate, Worker Memory | per-solver queues and workers |

## Alert rules (summary)

| Group | #rules | Key thresholds |
|-------|-------:|-----------------|
| jaot-api | 5 | 5xx > 10 %, P99 > 5 s, down 1 m, DB pool > 90 % (crit), > 75 % (warn) |
| jaot-infrastructure | 4 | OOM kill, disk < 15 %, mem < 10 %, CPU > 85 % |
| jaot-postgres | 4 | conn > 90 % (crit), > 80 % (warn), deadlocks |
| jaot-rabbitmq | 4 | backlog > 100, down, mem > 85 %, unacked > 50 |
| jaot-redis | 2 | down, mem > 85 % |
| jaot-celery | 6 | exporter down, fail > 10 %, queue depth > 50, **SolverQueueBacklogWarn > 50 / 5m**, **Critical > 200 / 2m**, DefaultQueueOOMRisk > 90 % |
| jaot-hexaly-platform-license | 1 | license expires in < 30 d |
| jaot-qdrant | 1 | down 1 m |
| jaot-llm | 6 | quota exhausted, auth failed, upstream error rate, unexpected errors, monthly budget nearly used / exceeded |
| jaot-security | 3 | 401 > 10/s, 429 > 20/s, HTTP endpoint down |
| jaot-containers | 6 | TLS cert < 7 d, CeleryWorkerDown, container memory, one restart, restart loop, no container metrics |
| contact_form | 2 | delivery failing, spam surge > 5 % |
| jaot-queue-routing | 1 | `jaot_default` > 50 for 30 m (no consumer) |
| jaot-backups | 2 | last backup older than 28 h, backup metric absent |

## Notes

- **cAdvisor and Docker 29:** Docker keeps images in containerd, and cAdvisor needs `/run/containerd/containerd.sock` to name the containers. Without the names no alert on a container can fire; `ContainerMetricsMissing` watches for that.
- **The rules have tests:** `monitoring/prometheus/tests/container_alerts_test.yml` runs in CI (`promtool test rules`), and `tests/deploy/test_container_alerts.py` compares the worker list with the compose file.
- **API counters are per process:** production runs 4 API processes and each answers `/metrics` with its own counters, so consecutive scrapes read different ones. A `rate()` or `increase()` over an API metric is therefore wrong. Open work: the multiprocess mode of `prometheus_client`.
- **Scrape intervals:** 15 s default (API, cAdvisor, celery), 30 s for node-exporter, postgres, redis, rabbitmq and qdrant, 5 m for the two blackbox jobs (TLS certificate and `GET /api/v2/health/status` of the public site).
- **Images pinned by sha256:** every monitoring image in `deploy/docker-compose.prod.yml` (Prometheus, Grafana, Alertmanager and all the exporters). Supply-chain defense.
- **celery-exporter labels:** the alert rules select `celery_queue_length{queue_name=~"solve_.*"}`; a comment in `alert_rules.yml` records that exporter 0.12.2 emits `queue_name`. The "Queue Depth per Solver" panel of `solver-workers.json` still queries the label `queue`.
- **Grafana access:** port 3001 is bound to `127.0.0.1` on the server, so reach it with an SSH port forward: `ssh -L 3001:127.0.0.1:3001 <user>@<server>`.
- **Backups feed an alert:** `deploy/backup.sh` writes a success timestamp that node-exporter exposes (textfile collector); `jaot-backups` fires when it is too old or missing.
- **Retention:** 15 days (`storage.tsdb.retention.time=15d`).
