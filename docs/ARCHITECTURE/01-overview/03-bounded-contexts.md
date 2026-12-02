# Bounded Contexts — Summary

> Quick overview of the contexts that make up JAOT (8 identified; BC3 Billing was removed entirely by ADR-008). The authoritative source is [`docs/BOUNDED_CONTEXTS.md`](../../BOUNDED_CONTEXTS.md); this file is a single-screen view meant for understanding at a glance.

## The contexts

| BC | Role | Coupling | Where it lives today | Extracted? |
|----|-----|--------------|----------------|-----------|
| **BC1 · Solver** | core | 2/5 | `app/domains/solver/` | **yes** — Phase 3 |
| **BC1b · JModel compiler** | core | — | `app/domains/dsl/` | **yes** — pure: its import contract lets it import `app.schemas` and nothing else |
| BC2 · Marketplace | sub-core | 3/5 | `app/services/` + `app/api/v2/routes/models/` | no — planned |
| BC3 · Billing | — | — | **Removed (ADR-008)** — money layer + credit system deleted; fair use = rate limits + quotas | n/a |
| BC4 · Identity | generic | 2/5 | `app/services/auth/`, `app/services/gdpr_service.py`, User/Org/APIKey/RefreshToken models | no — planned |
| BC5 · AI Assistant | supporting | 2/5 | `app/services/llm/`, `app/services/rag/`, `document_extraction` | no — planned |
| BC6 · Automation | supporting | 4/5 | `app/services/` (trigger, schedule, webhook), `app/tasks/` | no — planned |
| BC7 · Observability | generic | 1/5 | `app/services/` (analytics, audit, notification) | no — **easiest candidate** |
| BC8 · Platform Admin | generic | 1/5 | `app/services/settings_registry.py`, `app/services/platform_settings_service.py` | never extracted |

## Allowed synchronous dependencies diagram

```mermaid
flowchart LR
    subgraph Core["core / sub-core"]
        Solver["BC1 Solver"]
        Marketplace["BC2 Marketplace"]
    end

    subgraph Support["supporting / generic"]
        Identity["BC4 Identity"]
        AI["BC5 AI Assistant"]
        Automation["BC6 Automation"]
    end

    subgraph Leaves["leaves (fire-and-forget)"]
        Observability["BC7 Observability<br/>(analytics, audit, notification)"]
    end

    subgraph Singleton["infra singleton"]
        PlatformAdmin["BC8 Platform Admin<br/>(PlatformSettingsService)"]
    end

    Automation -->|trigger_tasks → solve| Solver

    Solver -.-> Observability
    Marketplace -.-> Observability
    Identity -.-> Observability
    AI -.-> Observability
    Automation -.-> Observability

    Solver -.->|PSS.get_*| PlatformAdmin
    Marketplace -.-> PlatformAdmin
    Identity -.-> PlatformAdmin
    AI -.-> PlatformAdmin
    Automation -.-> PlatformAdmin
```

**Legend:**
- Solid lines = allowed synchronous cross-context calls. `app/tasks/trigger_tasks.py` calls the solver domain directly; no import contract forbids `app.tasks` from importing a domain.
- Dashed lines = fire-and-forget (no response contract).

## When to work in each context

- **Solver logic** → `app/domains/solver/` (adapters, services, routes, schemas, tasks).
- **JModel compiler** → `app/domains/dsl/` (`compiler.py`, `dat_parser.py`). Code that needs the compiler and the solver goes in `app/tasks/` or `app/api/`, because the two domains may not import each other.
- **Marketplace / listings** → `app/api/v2/routes/models/` (over `ModelProjectListing`) + `app/services/author_analytics_service.py`, `template_scorecard`.
- **Auth / signup / API keys / GDPR** → `app/services/auth/`, `app/services/gdpr_service.py`.
- **LLM / RAG / formulation assistant** → `app/services/llm/`, `app/services/rag/`.
- **Triggers / schedules / webhooks** → `app/services/trigger_service.py`, `schedule_service.py`, `webhook_service.py`; async in `app/tasks/trigger_tasks.py`, `webhook_tasks.py`.
- **Analytics / audit / notifications** → `app/services/analytics_service.py`, `audit_service.py`, `notification_service.py`.
- **Platform settings / feature flags** → `app/services/settings_registry.py` + `PlatformSettingsService` (never `app/config.py`).

## Suggested extraction order

1. ✅ **Solver** (done, Phase 3). The JModel compiler (`app/domains/dsl/`) was extracted after it.
2. **Observability** — pure leaf, no inbound dependencies, low risk.
3. **AI Assistant** — only uses `PSS`, independent.
4. **Identity** — fan-in of 32+, high priority for security reasons.
5. ~~**Billing**~~ — removed entirely by ADR-008; nothing left to extract.
6. **Marketplace** — depends on Identity.
7. **Automation** — orchestrates the remaining domains, goes last.
8. **Platform Admin** — never extracted. It lives in `app/services/` today.
