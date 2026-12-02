# Bounded Contexts — Current vs Target

> Modular monolith with 2 contexts extracted (`solver` and `dsl`, the JModel compiler). The rest still live in `app/services/`. Authoritative reference: [`docs/BOUNDED_CONTEXTS.md`](../../BOUNDED_CONTEXTS.md).

## Diagram

```mermaid
flowchart TB
    subgraph Current["CURRENT STATE"]
        Extracted["BC1: Solver EXTRACTED<br/>app/domains/solver/<br/>BC1b: JModel compiler EXTRACTED<br/>app/domains/dsl/"]
        Monolith["BC2–BC7 in Monolith<br/>app/services/<br/>• Marketplace<br/>• Identity<br/>• AI Assistant<br/>• Automation<br/>• Observability<br/>BC8: Platform Admin, also in app/services/<br/>(BC3 Billing REMOVED — ADR-008)"]
    end

    subgraph Future["TARGET"]
        Sol["BC1: Solver + JModel compiler"]
        Obs["BC7: Observability"]
        AI["BC5: AI Assistant"]
        Id["BC4: Identity"]
        Market["BC2: Marketplace"]
        Auto["BC6: Automation"]
        Admin["BC8: Platform Admin<br/>(never extracted)"]
    end

    subgraph Dependencies["Extraction Order"]
        Order["1. Solver (done)<br/>2. Observability (pure leaf)<br/>3. AI Assistant (PSS-only)<br/>4. Identity (fan-in 32+)<br/>5. Billing — removed (ADR-008)<br/>6. Marketplace (depends on Identity)<br/>7. Automation (orchestrates the rest)<br/>8. Platform Admin (singleton, do not extract)"]
    end

    Current -->|one context at a time| Future
    Dependencies --> Future

    style Extracted fill:#90EE90
    style Sol fill:#90EE90
    style Admin fill:#FFE4B5
```

## Notes

- **Solver (BC1):** Already extracted in Phase 3 (2026-04-13). Lives in `app/domains/solver/` with its own structure (adapters, routes, services, schemas, tasks).
- **JModel compiler (BC1b):** `app/domains/dsl/` (`compiler.py`, `dat_parser.py`). A pure library: contract 6 lets it import `app.schemas` and nothing else of the application.
- **The rest:** Still in `app/services/` as a monolith. [`docs/ROADMAP.md`](../../ROADMAP.md) names no further extraction today, so the order above is a sequence, not a schedule. The 7 `import-linter` contracts in `pyproject.toml` protect the two extracted domains — see [05-import-linter.md](05-import-linter.md).
- **Allowed synchronous paths:**
  - `trigger_tasks` → Solver (orchestrates solver runs)
- **Fire-and-forget:** Any context → `audit_service`, `analytics_service`, `notification_service` (leaves, no inbound dependencies).
- **Not microservices:** Modular monolith — one image, one process, one database. Logical boundaries via directories, `import-linter`, and typed `Protocol`s.
