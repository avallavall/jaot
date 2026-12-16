# Backend Layered Architecture

> Modular FastAPI with dependency injection, rate limiting, authentication, and asynchronous orchestration via Celery.

## Diagram

```mermaid
flowchart TB
    subgraph HTTPRequest["HTTP Request"]
        Client["Client (API Key + JWT)"]
    end

    subgraph FastAPIMW["FastAPI Middleware (outer → inner)"]
        CORS["CORSMiddleware"]
        ReqID["RequestIdMiddleware"]
        BodyLimit["BodyLimitMiddleware"]
        Security["SecurityHeadersMiddleware"]
        Admission["AdmissionMiddleware<br/>one slot per DB connection"]
        Maintenance["MaintenanceMiddleware"]
        Auth["ASGIAuthMiddleware"]
        GZip["GZipMiddleware"]
    end

    subgraph DepsLayer["Dependency Injection (app/api/deps.py)"]
        CurrentUser["get_current_user"]
        DBSession["get_db"]
        RateLimiter["enforce_org_rate_limit"]
        OrgContext["get_current_organization"]
        WorkspaceRole["require_workspace_role"]
    end

    subgraph RoutersLayer["API Route Handlers (app/api/v2/)"]
        Solve["POST /solve"]
        Models["POST /models/{id}/execute"]
        Admin["PUT /admin/settings/values"]
        Login["POST /auth/login/email"]
    end

    subgraph ServiceLayer["Business Logic (app/services/ + app/domains/solver/ + the shared solve pipeline)"]
        SolveEnqueue["enqueue_async_solve<br/>(app/api/v2/solve_pipeline.py)<br/>+ execution_writer"]
        SolverService["SolverService"]
        SettingsService["PlatformSettingsService"]
        Analytics["AnalyticsService"]
    end

    subgraph AdapterLayer["Domain Adapters (app/domains/solver/adapters/)"]
        Protocol["SolverAdapter Protocol"]
        SCIP["SCIPAdapter"]
        Highs["HiGHSAdapter"]
        More["CBCAdapter · GLPKAdapter<br/>JAOSAdapter · HexalyAdapter"]
    end

    subgraph ProducerPath["Celery Producer Path"]
        Producer["apply_async(queue=...)"]
        RabbitMQ["RabbitMQ Broker"]
        Workers["Celery workers<br/>(separate containers)"]
    end

    subgraph PersistenceLayer["Persistence Layer"]
        SQLAlchemy["SQLAlchemy 2.0 ORM (app/models/)"]
        PostgreSQL["PostgreSQL Database"]
    end

    subgraph RedisLayer["Cache & Rate-Limiting"]
        Redis["Redis (rate limiter, Celery results, WebSocket pub/sub)"]
    end

    Client --> CORS
    CORS --> ReqID
    ReqID --> BodyLimit
    BodyLimit --> Security
    Security --> Admission
    Admission --> Maintenance
    Maintenance --> Auth
    Auth --> GZip

    GZip --> CurrentUser
    GZip --> DBSession
    GZip --> RateLimiter
    CurrentUser --> OrgContext
    OrgContext --> WorkspaceRole

    CurrentUser --> Solve
    DBSession --> Models
    RateLimiter --> Admin
    Solve --> SolveEnqueue
    Models --> SolverService
    Admin --> SettingsService
    Login --> Analytics

    SolverService --> Protocol
    Protocol --> SCIP
    Protocol --> Highs
    Protocol --> More

    SolveEnqueue --> Producer
    Producer --> RabbitMQ
    RabbitMQ --> Workers
    Workers -->|execution_writer| SQLAlchemy

    SolveEnqueue --> SQLAlchemy
    SettingsService --> SQLAlchemy
    Analytics --> SQLAlchemy

    SQLAlchemy --> PostgreSQL

    RateLimiter -.->|sliding window| Redis
    Workers -.->|results + progress events| Redis
```

## Notes

- **Middlewares:** Pure ASGI, never `BaseHTTPMiddleware`. Auth always enabled. `app/main.py` adds them innermost first (the last one added is the outermost), so CORS wraps everything.
- **Dependencies:** The 4 main ones injected in `app/api/deps.py` — `DBSession`, `CurrentUser`, `CurrentOrg`, `AdminUser`.
- **Rate-limiting:** one limiter, `check_rate_limit(key, per_minute, per_day, cost)` in `app/shared/core/rate_limiter.py`, called from three places. The auth middleware applies 60/min and 5000/day per client IP to public `/api/v2/` paths. Solve, comparison and file-import routes call `enforce_org_rate_limit(db, org)` (`app/api/deps.py`), which reads the instance limits from `PlatformSettingsService`. The auth, contact, LLM, DSL and trigger routes call the limiter directly with their own keys and limits. An authenticated route that calls none of these has no rate limit inside the application.
- **ORM:** Typed SQLAlchemy 2.0 — `Mapped[str]`, `mapped_column(...)` in `app/models/`.
- **Celery:** Producer in FastAPI (`enqueue_async_solve` picks `queue=...` via `resolve_queue()`), consumer in separate workers, one per solver queue.
- **Config:** Two tiers — `app/config.py` (immutable infra) + `PlatformSettingsService` (runtime-mutable business config).
