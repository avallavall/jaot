# Design Patterns — Mini Diagrams

> Key patterns underpinning the layered architecture and the Solver domain.

## 1. Protocol-Based Adapter

> Structural contract (statically verified duck typing), no base class inheritance.

```mermaid
classDiagram
    class SolverAdapter {
        <<Protocol>>
        +capabilities
        +solve(problem) OptimizationResult
    }
    class SCIPAdapter
    class HiGHSAdapter
    SolverAdapter <|.. SCIPAdapter
    SolverAdapter <|.. HiGHSAdapter
```

**Location:** `app/domains/solver/adapters/base.py`.
**Decision:** Protocol over ABC (ADR-002). Third parties don't need to inherit; mypy catches violations statically. Six adapters implement it today — the full diagram is in [03-domain-solver-uml.md](03-domain-solver-uml.md).

---

## 2. Dependency Injection in FastAPI

> Auth, DB session, organization, workspace role and business flags centralized in a single layer.

```mermaid
flowchart TB
    Endpoint["Route handler"]

    subgraph FastAPIDI["FastAPI Depends()"]
        CurrentUser["Depends(get_current_user)"]
        DBSession["Depends(get_db)"]
        CurrentOrg["Depends(get_current_organization)"]
        MaintenanceGate["Depends(solve_maintenance_gate)"]
    end

    subgraph Custom["Custom deps"]
        WorkspaceRole["Depends(require_workspace_role(ADMIN))"]
    end

    Endpoint --> CurrentUser
    Endpoint --> DBSession
    Endpoint --> CurrentOrg
    Endpoint --> MaintenanceGate
    Endpoint --> WorkspaceRole

    CurrentUser -->|reads request.state.user, set by the auth middleware| User["User"]
    DBSession -->|"SessionLocal()"| Session["Session"]
    CurrentOrg -->|loads the organization of that user| Org["Organization"]
    MaintenanceGate -->|PSS.get_bool| Flag["SOLVE_MAINTENANCE_MODE"]
    WorkspaceRole -->|DB lookup + owner bypass| Member["WorkspaceMember"]
```

**Location:** `app/api/deps.py`, `app/api/v2/deps/solve_maintenance_gate.py`.
**Pattern:** `Annotated[Type, Depends(fn)]` for static typing + automatic FastAPI resolution. The aliases are `DBSession`, `CurrentUser`, `CurrentOrg`, `AdminUser` and the `Require*` workspace roles.
**Not a dependency:** the rate limit. A route calls `enforce_org_rate_limit(db, org)` in its body — see [01-layers.md](01-layers.md).

---

## 3. Two-Tier Config

> Immutable infrastructure + runtime-mutable business config.

```mermaid
flowchart LR
    subgraph Infra["Infra Tier (app/config.py)"]
        Env[".env vars<br/>DATABASE_URL, REDIS_URL, JWT_SECRET"]
        Config["Settings<br/>(pydantic BaseSettings)"]
        Env -->|parses| Config
    end

    subgraph Business["Business Tier (platform_settings DB)"]
        Registry["SETTINGS_REGISTRY<br/>(settings_registry.py)"]
        PlatformSetting["PlatformSetting ORM"]
        PSS["PlatformSettingsService<br/>(reads + writes)"]
        Registry -->|defaults| PSS
        PSS -->|query/set| PlatformSetting
    end

    Config -->|read| Infra
    PSS -->|read| Business
    PSS -.->|runtime-mutable| Runtime["Admin panel<br/>(email, LLM, feature flags)"]
```

**Location:** `app/config.py` (infra) + `app/services/settings_registry.py` + `app/services/platform_settings_service.py` (business).
**Rule:** never add plan/pricing/feature bools to `app/config.py`. All business config → `platform_settings` table.

---

## 4. Celery Task Routing via Producer

> Queue decided at publish time, not in static configuration.

```mermaid
flowchart LR
    Endpoint["POST /solve<br/>solver='scip'"]
    Resolve["resolve_queue('scip')"]
    ApplyAsync["apply_async(queue='solve_scip')"]
    RabbitMQ["RabbitMQ<br/>queue: solve_scip"]
    Worker["Worker<br/>SOLVER_QUEUE=solve_scip"]
    AssertQueue["_assert_queue_match"]
    Mismatch["SolverQueueMismatchError"]

    Endpoint --> Resolve
    Resolve -->|scip → solve_scip| ApplyAsync
    ApplyAsync -->|publish| RabbitMQ
    RabbitMQ -->|route| Worker
    Worker -->|first statement of the task| AssertQueue
    AssertQueue -->|mismatch| Mismatch
```

**Location:** `app/domains/solver/queue_routing.py` (`resolve_queue`) + `app/domains/solver/tasks/solve_tasks.py` (`_assert_queue_match`).
**Advantage:** scale workers independently per solver (spawn N workers with `SOLVER_QUEUE=solve_highs`) without touching producer logic.

---

## 5. Shim Architecture (removed)

The `app/core/` re-export shims are gone: every caller imports from `app/shared/core/` (D-01 in [TECH_DEBT.md](../TECH_DEBT.md)). The number is kept so that §6 onward keep theirs; code comments cite them.

---

## 6. A Refusal Names Itself

**Problem:** the API answers in English — that is the contract, and it is what a
log and a non-browser client read. A page in one of the other four languages
that prints `detail` shows English inside translated text, and the reader
cannot act on the one sentence that matters.

**Pattern:** the message stays as it is, and the refusal carries a **code** and
its **params** alongside. The screen renders the code's translation; when there
is no code, or no text for it in that language, it falls back to the English
message rather than to nothing.

```python
# app/shared/core/http_errors.py
raise CodedHTTPException(
    status_code=404,
    detail="Execution not found",      # unchanged, English, the contract
    code="execution.not_found",        # what a translated page renders
    params={},                         # values its sentence needs
)
```

```tsx
// the screen
const tError = useTranslations("errors.codes");
setError(translateApiError(err, tError, t("failedToLoad")));
```

**Where it already applies**

| Source | Carrier |
|---|---|
| HTTP refusals | `CodedHTTPException` (`code`, `params`) |
| JModel compile errors | `JModelError.code` → `DSLCompileError.code` |
| FastAPI's 422 body | read by `frontend/src/lib/validation-error.ts`, which names the field |
| File import | `FileImportError.code` → `_import_refused` |
| Upload refused for lack of room | `upload_capacity.upload_refusal` writes the whole body |

**Rules of the road**

- Never change `detail` to translate something. Add a code.
- The code namespace mirrors the message file: `errors.codes.<group>.<name>`.
- A code without its five translations is worse than no code, because the
  fallback then shows the key. `npm run check-i18n` catches a missing locale.
- Structured data goes in `params`, never inside the sentence: an operator
  reads `setting_key`, a person reads the sentence.

---

## 7. A Workspace Is a Wall

> The row's own `workspace_id` decides. The one in the request never does.

The `OptionalRequire*` dependencies read `workspace_id` from the query string,
and the caller writes the query string. So the role check answered a question
the caller had asked itself. A viewer refused
`PUT /projects/<id>/draft?workspace_id=<ws>` sent the same call without the
parameter and got 200.

Two rules come out of that, and both have produced defects:

1. **Load the row and read its own `workspace_id`.** A model is loaded with
   `project_for` (`app/api/v2/_access.py`), described below. A trigger is
   checked with `enforce_workspace_of` (`app/api/deps.py`). An identifier that
   arrives in the body is a value to check, never an authority.
2. **Anything reached through a child id asks the same question.** A scenario, a
   committed version, a run and a solver comparison are behind the wall of the
   model they belong to. Runs, comparisons and the rows of a matrix share
   `enforce_model_workspace`. A trigger and its cron schedule carry a
   `workspace_id` of their own, which `enforce_workspace_of` reads directly. A
   trigger takes it from its model when it is created, so it is never open to
   more people than the model.
   Filtering by `organization_id` alone is not enough: the list of scenarios
   refused a non-member while one scenario by its id handed back every value.
   `execution_or_404` (`app/api/v2/_access.py`) and `load_execution`
   (`app/domains/solver/routes/_helpers.py`) take the caller with **no default**
   for that reason — a default would let the next endpoint inherit the hole in
   silence.

An org-wide list cannot ask per row. `workspace_ids_open_to` returns the
workspaces the caller may read (`None` for the organization owner, who enters
all of them), and the list filters the walled rows out before paginating. Four
lists do this: the run history, the triggers, the comparisons and the models. A
list that names a row whose page answers 403 is its own defect.

**Reads are viewer work, changes are editor work, and anything that starts a
solve is solver work.** `_get_trigger_or_404` takes the minimum role for that
reason: deleting somebody else's nightly run is not a read.

A row filed in no workspace is organization-level and unaffected.

**A route says what it wants the model for, and nothing else.** `project_for`
turns that into the role it takes and into whether an archived model is
admitted. There is no default, so a new route has to choose:

| `ProjectUse` | For | Role | Archived model |
|--------------|-----|------|----------------|
| `READ` | open it, its versions, its datasets, its runs; explain it; compile against its data | `viewer` | admitted |
| `EDIT` | draft, commit, restore a version, datasets, publish, the images of the listing, create a trigger | `editor` | 409 |
| `SOLVE` | every solve, execute, preview, compare, matrix | `solver` | 409 |
| `MANAGE` | rename, restore, archive, delete | `editor` | admitted, the route decides |

The answers are always the same: 404 when the organization has no such model,
then 403 for the role, then 409 when it is archived. A version and a dataset come
from the project in hand (`version_of`, `dataset_of`), never from an id and an
organization.

**A private loader is where this hides.** Several modules kept a copy of the
query, right about the organization and silent about the workspace, and each hole
was found in a different copy.
`tests/contracts/test_projects_are_loaded_in_one_place.py` fails when a route
looks up a project, a version or a dataset by id outside `_access.py` and
`deps.py`.

**An id being hard to guess is not a wall.** Four routes reach a run by its
Celery task id, a UUID. The caller who started the solve is handed it, and the
wall has to hold on its own.

**Where the wall lives:** `app/api/deps.py` —
`check_workspace_role`, `enforce_workspace_of`, `enforce_model_workspace`,
`workspace_ids_open_to`. The check of the role sits there rather than in
`app/api/v2/_access.py` because the export and insights routes are inside the
solver domain, and the import contract lets a domain route import `app.api.deps`
and the solve pipeline, not that module. `_access.py` must not import
`model_project_service`, which brings the JModel compiler with it: the solve
pipeline uses `_access.py`, and the domains would stop being independent.

---

## 8. Queue After the Commit

> A background job is published when the transaction that justifies it commits, never at the call site.

```mermaid
flowchart LR
    Service["Service<br/>flush(), no commit"]
    Register["queue_after_commit(db, task, ...)"]
    Commit["caller: db.commit()"]
    Rollback["caller: db.rollback()"]
    Delay["task.delay(...)"]
    Nothing["nothing queued"]

    Service --> Register
    Register -->|after_commit| Commit --> Delay
    Register -->|after_rollback| Rollback --> Nothing
```

A service that flushes and leaves the commit to its caller cannot publish the job itself. The worker owns a different connection, so it can look for a row that is not visible yet, find nothing, and drop the work silently — and a caller that rolls back has queued a job for something that never happened. Both directions were live bugs: a trigger fired at the moment it was saved could vanish, and its run then sat on 'pending' forever, blocking its own cron schedule.

**Location:** `app/shared/db/after_commit.py`. Four call sites.
**Caveat:** anything that commits the Session's *connection* directly defeats it — `PeriodicTaskChanged.update_from_session` does exactly that unless you pass `commit=False`, and the queued job disappears with no error.

---

## 9. One TTL Probe, With Its Contention Answer Named

> An expensive reading cached in process memory, where every caller has to say what happens while somebody else is refreshing.

Four places cached a probe behind a TTL and a lock, each written from scratch. The skeleton was identical; they disagreed on one decision that is invisible from outside, so the fourth copy inherited whichever answer its author happened to read first.

| `on_contention` | The loser… | Use when |
|---|---|---|
| `wait` | blocks, then finds the cache filled | the refresh is short and bounded |
| `serve_stale` | returns the last value, however old | the refresh can block a long time (a session checkout on a saturated pool) and an old answer beats a slow one |
| `refresh_anyway` | runs its own refresh | blocking is what you cannot afford — a synchronous call inside an `async def` handler holds the event loop, and every route in that worker stops with it |

**Location:** `app/shared/utils/ttl_probe.py`. Callers: `/health` maintenance flag (`serve_stale`), the Hexaly worker probe (`wait`), the monthly LLM spend and the solve-maintenance gate (`refresh_anyway`).
**Refusals at construction:** an unknown `on_contention`, and `serve_stale` without a `cold_value` — returning `None` from a probe declared as returning `T` is how a caller reads "no budget" or "not in maintenance" as a fact.

---

## Summary Table

| Pattern | File | Purpose |
|--------|---------|-----------|
| Protocol Adapter | `app/domains/solver/adapters/base.py` | Flexible contract for solvers |
| FastAPI DI | `app/api/deps.py` | Centralized auth + DB + validation |
| Two-Tier Config | `app/config.py` + `settings_registry.py` | Immutable infra + mutable business config |
| Celery Queue Routing | `queue_routing.py` + `solve_tasks.py` | Dynamic queue per solver |
| Coded refusal | `app/shared/core/http_errors.py` + `errors.codes` messages | English on the wire, the reader's language on screen |
| Workspace wall | `app/api/v2/_access.py` (`project_for`), `app/api/deps.py` (`enforce_workspace_of`, `enforce_model_workspace`) | The row's own workspace decides, never the query string |
| Queue after commit | `app/shared/db/after_commit.py` | The job is published by the commit that justifies it |
| TTL probe | `app/shared/utils/ttl_probe.py` | One cache skeleton; each caller names what happens under contention |
