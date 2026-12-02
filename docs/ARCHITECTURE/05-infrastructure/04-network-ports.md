# Network Ports — Exposure and Isolation

> Which service listens on which port, on which Docker network, and whether the port is published on the server. Production values (`deploy/docker-compose.prod.yml` + `deploy/docker-compose.home.yml`). The server is behind a Cloudflare tunnel: the internet reaches it only through `cloudflared`.

## Port table

| Service | Port | Network | Published on the server | Notes |
|----------|-------:|-----|---------|-------|
| cloudflared | — | frontend | no (outbound only) | the Cloudflare tunnel; forwards to `caddy:80` |
| Caddy HTTP | 80 | frontend, monitoring | `80` | plain HTTP; what the tunnel talks to |
| Caddy HTTPS | 443 | frontend, monitoring | `443` | unused behind the tunnel (`auto_https off`); TLS ends at Cloudflare |
| API FastAPI | 8001 | frontend, backend | no | Caddy proxies `/api/*`, `/.well-known/*`, `/mcp` |
| Frontend Next.js | 3000 | frontend | `3000` | Caddy proxies everything else |
| PostgreSQL | 5432 | backend | no | backups run `pg_dump` inside the container |
| Redis | 6379 | backend | no | rate limit + Celery result backend |
| RabbitMQ AMQP | 5672 | backend, monitoring | no | broker |
| RabbitMQ Management | 15672 | backend, monitoring | `127.0.0.1:15672` | admin UI |
| RabbitMQ metrics | 15692 | backend, monitoring | no | scraped by Prometheus |
| Qdrant HTTP | 6333 | backend | no | RAG vector DB |
| Prometheus | 9090 | monitoring, backend | `127.0.0.1:9090` | |
| Grafana | 3001 → 3000 | monitoring | `127.0.0.1:3001` | |
| Alertmanager | 9093 | monitoring | no | |
| node-exporter | 9100 | monitoring | no | scraped by Prometheus |
| cAdvisor | 8080 | monitoring | no | scraped |
| postgres-exporter | 9187 | backend, monitoring | no | scraped |
| redis-exporter | 9121 | backend, monitoring | no | scraped |
| celery-exporter | 9808 | backend, monitoring | no | scraped |
| blackbox-exporter | 9115 | monitoring, frontend | no | TLS + HTTP probes |

## Flow diagram

```mermaid
graph LR
    Internet["Internet<br/>jaot.io"]

    Internet -->|TLS 443| CF["Cloudflare edge"]
    CF -->|tunnel| Tunnel["cloudflared"]
    Tunnel -->|HTTP| Caddy80["Caddy 80"]

    Caddy80 --> API["API 8001"]
    Caddy80 --> Frontend["Frontend 3000"]

    API --> PG["PostgreSQL 5432"]
    API --> Redis["Redis 6379"]
    API --> RabbitMQ["RabbitMQ 5672"]
    API --> Qdrant["Qdrant 6333"]

    Prom["Prometheus 9090<br/>(127.0.0.1)"]
    Prom --> NodeExp["node-exporter 9100"]
    Prom --> CAdvisor["cAdvisor 8080"]
    Prom --> PgExp["postgres-exporter 9187"]
    Prom --> RedisExp["redis-exporter 9121"]
    Prom --> CeleryExp["celery-exporter 9808"]
    Prom --> BlackboxExp["blackbox-exporter 9115"]

    Graf["Grafana 3001<br/>(127.0.0.1)"]
    Graf --> Prom

    AM["Alertmanager 9093"]
    Prom --> AM
    AM --> Email["Email Resend"]
```

## Network security

| Aspect | Implementation | Residual risk |
|---------|----------------|-----------------|
| Internet exposure | Only through the Cloudflare tunnel, which ends at Caddy | depends on the tunnel and the Cloudflare account |
| Service isolation | 3 Docker networks | Docker socket mounted in cAdvisor |
| DB access | no published port, no replica | — |
| Admin panels | RabbitMQ / Prometheus / Grafana on `127.0.0.1` | need shell access to the server |
| `/metrics` | Caddy answers 403; Prometheus scrapes over the Docker network | — |

## SSH port-forward cheat-sheet

```bash
# Grafana
ssh -L 3001:127.0.0.1:3001 <user>@<server>

# RabbitMQ admin
ssh -L 15672:127.0.0.1:15672 <user>@<server>

# Prometheus
ssh -L 9090:127.0.0.1:9090 <user>@<server>
```

## Notes

- **TLS:** ends at the Cloudflare edge. Caddy runs `deploy/config/Caddyfile.home` (plain HTTP, real client address from `CF-Connecting-IP`). `deploy/config/Caddyfile` with Let's Encrypt is the variant for a host that faces the internet directly.
- **Rate limits at Caddy** (per client address, per minute): 10 on sign-in / sign-up / password-reset paths, 30 on `/api/v2/solve`, 20 on `/api/v2/llm/*`, 100 on the rest of `/api/*`.
- **Exporters without a published port:** metrics only reachable from the Docker networks.
- **Local development** binds every published port to `127.0.0.1` (see [`02-docker-topology-dev.md`](./02-docker-topology-dev.md)).
