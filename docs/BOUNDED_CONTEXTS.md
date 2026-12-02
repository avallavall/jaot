# Bounded Contexts — Quick Reference

> Navigable index of the bounded contexts in JAOT (8 identified; BC3 Billing
> was removed entirely by ADR-008).
> This file is the authoritative day-to-day map of the bounded contexts.
> The modular-monolith decision behind them is recorded in ADR-001.

## Context-at-a-glance

| BC | Role | Coupling | Where it lives today | Extracted? |
|---|---|---|---|---|
| **BC1: Solver** | Core | 2/5 | `app/domains/solver/` | ✅ Phase 3 (2026-04-13) |
| **BC1b: JModel compiler** | Core | 1/5 | `app/domains/dsl/` | ✅ Extracted — pure: its import-linter contract lets it import `app.schemas` and nothing else |
| **BC2: Marketplace** | Core sub | 3/5 | `app/services/` (author_analytics, verification, storage, template_scorecard), `app/api/v2/routes/models/` (listings), `app/api/v2/author.py` | ❌ Planned |
| **BC3: Billing** | — | — | **Removed (ADR-008)** — the money layer and the credit system were deleted; fair use = rate limits + quotas | n/a |
| **BC4: Identity** | Generic | 2/5 | `app/services/auth/`, `app/services/gdpr_service.py`, User/Organization/APIKey/RefreshToken models | ❌ Planned |
| **BC5: AI Assistant** | Supporting | 2/5 | `app/services/llm/`, `app/services/rag/`, document_extraction | ❌ Planned |
| **BC6: Automation** | Supporting | 4/5 | `app/services/` (trigger, schedule, webhook, version), `app/tasks/` (trigger_tasks, webhook_tasks) | ❌ Planned |
| **BC7: Observability** | Generic | 1/5 | `app/services/` (analytics, audit, notification) | ❌ Easiest extraction — pure leaf |
| **BC8: Platform Admin** | Generic | 1/5 | `app/services/settings_registry.py`, `app/services/platform_settings_service.py` | Never extracted — every context reads it |

## When to work in which context

**Adding solver logic** → `app/domains/solver/` (adapters, services, routes, schemas, tasks all under this tree).

**Changing the JModel compiler** → `app/domains/dsl/` (`compiler.py`, `dat_parser.py`). Code that needs the compiler and the solver goes in `app/tasks/` or `app/api/`, because the two domains may not import each other.

**Adding marketplace / listing features** → `app/api/v2/routes/models/` (catalog/favorites/media over `ModelProjectListing`) + `app/services/author_analytics_service.py` / `template_scorecard`.

**Adding auth / signup / API keys / GDPR** → `app/services/auth/`, `app/services/gdpr_service.py`.

**Adding LLM / RAG / formulation assistant** → `app/services/llm/`, `app/services/rag/`.

**Adding triggers / schedules / webhooks** → `app/services/trigger_service.py`, `schedule_service.py`, `webhook_service.py`; async work in `app/tasks/trigger_tasks.py`, `webhook_tasks.py`.

**Adding analytics / audit logs / notifications** → `app/services/analytics_service.py`, `audit_service.py`, `notification_service.py`. Pure leaf — nothing else depends on it by design.

**Adding platform settings / feature flags** → `app/services/settings_registry.py` (defaults) + `PlatformSettingsService` (runtime). Never put business config in `app/config.py`.

## Cross-context call rules

Enforced by `lint-imports` (`pyproject.toml`). 7 KEPT contracts today.

**Allowed synchronous cross-context calls:**
- `trigger_tasks` → Solver (orchestrates solver runs)

**Everything else must be fire-and-forget:**
- Any context → `audit_service`, `analytics_service`, `notification_service` (leaf; no response contract)
- Any context → `PlatformSettingsService` (config read only)

The same rules as a picture:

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

**If you're about to add a direct import across contexts that isn't in the allowed list, stop.** Either use an existing async/event path, or extend the import-linter contract with justification. See `pyproject.toml` `[tool.importlinter]`.

## Extraction order

The planned sequence; only the first step is done. [`ROADMAP.md`](ROADMAP.md) names no further extraction today, so this is an order, not a schedule.

1. ✅ **Solver** (Phase 3, done) — first and hardest. 46 importers migrated via `sys.modules` shims, since removed. Blueprint for the rest. The JModel compiler (`app/domains/dsl/`) was extracted after it.
2. **Observability** — pure leaf. Lowest risk. Good next extraction.
3. **AI Assistant** — already independent (PSS-only outbound). Low risk.
4. **Identity** — high fan-in (32+ importers). Breaks the Organization god model.
5. ~~**Billing**~~ — removed entirely by ADR-008; nothing left to extract.
6. **Marketplace** — depends on Identity.
7. **Automation** — orchestrates the remaining domains. Last.
8. **Platform Admin** — never extracted. Every context reads it.

## Don't treat this as physical separation

This is a **modular monolith** (ADR-001). Contexts live in one Python package, one process, one database. The boundary is logical, enforced by:

- Directory layout (`app/domains/*/` when extracted)
- `import-linter` contracts
- Typed boundaries at the call sites (adapters, protocols)

Splitting into microservices is not planned and not desired; the boundary is logical only, enforced by the contracts above.
