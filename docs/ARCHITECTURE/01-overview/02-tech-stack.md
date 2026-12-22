# Tech Stack

> Technologies and versions by layer. Meant to give quick context on what everything is built with.

## Compact table

| Layer | Technology | Version | Role |
|------|------------|---------|-----|
| **Backend** | Python | 3.12 | runtime |
| | FastAPI | — | ASGI web API |
| | SQLAlchemy | 2.0 (Mapped) | ORM |
| | Alembic | — | migrations |
| | Pydantic | v2 | schema validation |
| | Celery | — | async tasks |
| | PySCIPOpt | — | SCIP solver |
| | HiGHS (highspy) | — | HiGHS solver |
| | CBC (`coinor-cbc`) | 2.10.12 | CBC solver, run as a separate program |
| | GLPK (`glpk-utils`) | 5.0 | GLPK solver, run as a separate program (GPLv3 — never linked) |
| | JAOS (`jaos`) | 0.7.2 | JAOS solver, a wheel from the JAOS GitHub Release (Apache-2.0) |
| | sentence-transformers | `BAAI/bge-small-en-v1.5` | embeddings for RAG (local CPU, 384 dims) |
| **Runtime infra** | PostgreSQL | 18 | database |
| | Redis | 7 | rate limiting + result backend + pub/sub |
| | RabbitMQ | 3 | Celery broker |
| | Qdrant | — | vector DB (RAG, 290 docs indexed) |
| | Caddy | 2 | reverse proxy. In production TLS ends at the Cloudflare edge and Caddy serves plain HTTP behind the tunnel |
| **Frontend** | Next.js | 16 | framework (App Router) |
| | React | 19 | UI |
| | TypeScript | 5.9 | typing |
| | Tailwind CSS | 4 | styling |
| | Radix UI | — | accessible primitives |
| | next-intl | — | i18n (5 locales: en, es, ca, fr, de) |
| | Zustand | — | local state (builder) |
| | @xyflow/react | — | visual flow editor |
| | Tiptap | — | rich-text editor |
| | recharts | — | charts |
| | lucide-react | — | icons |
| **AI** | Anthropic Claude | — | formulation assistant |
| **Email** | SMTP | — | transactional (`smtp.resend.com` is the default host) |
| **Deploy** | Docker + Docker Compose | — | container orchestration |
| | GitHub Actions | — | CI on GitHub's runners, deploy on a self-hosted runner |
| | Linux server | — | production host; the deploy builds the images on it |
| **Monitoring** | Prometheus | — | TSDB |
| | Grafana | 12.4 | dashboards |
| | Alertmanager | — | alert routing |
| | celery-exporter | 0.12.2 (sha256-pin) | queue metrics |
| | cAdvisor + node-exporter | — | container + host metrics |
| | blackbox-exporter | — | HTTP + TLS cert checks |
| **Quality** | ruff | — | backend lint + format |
| | bandit | — | static security scan |
| | pip-audit + npm audit | — | dependency CVE scan, daily and outside CI |
| | import-linter | — | 7 boundary contracts |
| | pytest | — | backend tests |
| | vitest | — | frontend unit tests |
| | Playwright | — | frontend E2E |

## Logical diagram

```mermaid
flowchart TB
    subgraph Client["Client"]
        Browser["Browser"]
    end

    subgraph Edge["Edge"]
        Caddy["Cloudflare tunnel + Caddy"]
    end

    subgraph Frontend["Frontend"]
        NextJS["Next.js 16<br/>React 19 + TS 5.9<br/>Tailwind 4 + Radix"]
    end

    subgraph Backend["Backend"]
        FastAPI["FastAPI<br/>Python 3.12"]
        Celery["Celery workers<br/>(default / scip / highs / cbc / glpk / jaos / compare)"]
    end

    subgraph Data["Data"]
        PG["PostgreSQL 18"]
        Redis["Redis 7"]
        RMQ["RabbitMQ 3"]
        Qdrant["Qdrant (RAG)"]
    end

    subgraph AI["AI"]
        Claude["Anthropic Claude"]
        Embeddings["sentence-transformers<br/>bge-small-en-v1.5"]
    end

    Browser --> Caddy
    Caddy --> NextJS
    Caddy --> FastAPI
    NextJS --> FastAPI
    FastAPI --> PG
    FastAPI --> Redis
    FastAPI --> RMQ
    FastAPI --> Qdrant
    FastAPI --> Claude
    FastAPI --> Embeddings
    RMQ --> Celery
    Celery --> PG
    Celery --> Redis
```

## Key rules

- **IDs:** always prefixed (`generate_id("org_")`), never raw UUIDs.
- **Datetime:** `utcnow()` from `app.shared.utils.datetime_helpers`, never `datetime.now()`.
- **Multi-tenancy:** every org-scoped query MUST filter by `organization_id`.
- **ORM:** idiomatic SQLAlchemy 2.0 — `Mapped[str]`, `mapped_column()`, not `Column()`.
- **Middleware:** pure ASGI, never `BaseHTTPMiddleware`.
- **CORS:** explicit, never wildcard.
- **Migrations:** a DROP or RENAME is allowed when it is the right change. A rollback restores the image, not the schema, so an irreversible one needs a backup first.
- **Auth:** always on. There is no bypass flag.
- **Commits:** Conventional Commits — `feat(scope):`, `fix(scope):`, `test(scope):`.
- **Backend line length:** 100 chars (ruff).
