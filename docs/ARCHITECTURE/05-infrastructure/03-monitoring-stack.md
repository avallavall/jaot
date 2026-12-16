# Monitoring Stack — Prometheus + Grafana + Alertmanager

> Prometheus scrapes 11 jobs and evaluates 48 alerts in 14 groups. Alertmanager sends every alert by email (Resend SMTP). Grafana listens on port 3001, bound to `127.0.0.1` on the server.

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
        AppMetrics["jaot-api /metrics 8001<br/>4 processes, added up"]
        WorkerMetrics["jaot-workers /metrics 8002<br/>each Celery worker"]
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
    WorkerMetrics --> Prometheus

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
| jaot-api | 6 | 5xx > 10 % and at least 5, P99 > 5 s and at least 3 slow requests, down 1 m, DB pool of one process > 90 % (crit), > 75 % (warn), a worker without metrics |
| jaot-infrastructure | 4 | OOM kill, disk < 15 %, mem < 10 %, CPU > 85 % |
| jaot-postgres | 4 | conn > 90 % (crit), > 80 % (warn), deadlocks |
| jaot-rabbitmq | 4 | backlog > 100, down, mem > 85 %, unacked > 50 |
| jaot-redis | 2 | down, mem > 85 % |
| jaot-celery | 6 | exporter down, fail > 10 %, queue depth > 50, **SolverQueueBacklogWarn > 50 / 5m**, **Critical > 200 / 2m**, DefaultQueueOOMRisk > 90 % |
| jaot-hexaly-platform-license | 1 | license expires in < 30 d |
| jaot-qdrant | 1 | down 1 m |
| jaot-llm | 6 | quota exhausted, auth failed, upstream error rate, unexpected errors, monthly budget nearly used / exceeded |
| jaot-security | 3 | more than 100 answers with a 401 or 300 with a 429 in 10 minutes, HTTP endpoint down |
| jaot-containers | 6 | TLS cert < 7 d, CeleryWorkerDown, container memory, one restart, restart loop, no container metrics |
| contact_form | 2 | delivery failing, spam surge > 5 % and at least 10 blocked |
| jaot-queue-routing | 1 | `jaot_default` > 50 for 30 m (no consumer) |
| jaot-backups | 2 | last backup older than 28 h, backup metric absent |

## Notes

- **cAdvisor and Docker 29:** Docker keeps images in containerd, and cAdvisor needs `/run/containerd/containerd.sock` to name the containers. Without the names no alert on a container can fire; `ContainerMetricsMissing` watches for that.
- **The rules have tests:** `monitoring/prometheus/tests/*.yml` run in CI (`promtool test rules`). A rule on a metric or a label that does not exist is valid and never fires, so `tests/contracts/test_alerts_match_the_metrics.py` compares every `jaot_*` and `http_*` selector with what the application exports, and `tests/deploy/` compares the worker lists with the compose file.
- **Several processes, one answer:** production runs 4 API processes and 1 or 2 per Celery worker. `PROMETHEUS_MULTIPROC_DIR` (a tmpfs) makes them share their numbers, and a scrape adds them up (`app/shared/core/metrics_exposition.py`). Counters survive a process that dies, and go back to zero with the container. The connection-pool gauges are one series per process, with the label `pid`.
- **Memory alerts leave out the file cache:** cAdvisor's working set includes files read lately, which the kernel gives back when it needs the room.
- **A scrape does not use the database:** each process publishes its pool and the AI budget on a timer, so a scrape does not wait for a connection.
- **A counter an alert watches starts at 0:** Prometheus does not see an increase in a series that appears with the value 1. `prometheus_metrics.py` creates the labels the alerts use when the process starts.
- **Scrape intervals:** 15 s default (API, workers, cAdvisor, celery), 30 s for node-exporter, postgres, redis, rabbitmq and qdrant, 5 m for the two blackbox jobs (TLS certificate and `GET /api/v2/health/status` of the public site).
- **Images pinned by sha256:** every monitoring image in `deploy/docker-compose.prod.yml` (Prometheus, Grafana, Alertmanager and all the exporters). Supply-chain defense.
- **celery-exporter labels:** the alert rules select `celery_queue_length{queue_name=~"solve_.*"}`; a comment in `alert_rules.yml` records that exporter 0.12.2 emits `queue_name`.
- **Grafana access:** port 3001 is bound to `127.0.0.1` on the server, so reach it with an SSH port forward: `ssh -L 3001:127.0.0.1:3001 <user>@<server>`.
- **Backups feed an alert:** `deploy/backup.sh` writes a success timestamp that node-exporter exposes (textfile collector); `jaot-backups` fires when it is too old or missing.
- **Retention:** 15 days (`storage.tsdb.retention.time=15d`).
