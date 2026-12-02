# Use Case: Core Solve Flow — Model Execution

> The flagship flow: user submits a problem, it rides the one async pipeline (ADR-007), Celery solves it, the solution is returned. Free — no credits (ADR-008); fair use = rate limits + quotas + caps.

## Diagram

```mermaid
sequenceDiagram
    participant User as User
    participant Frontend as Frontend (/solve, studio)
    participant API as POST /api/v2/solve[/async]
    participant PSS as PlatformSettingsService
    participant Writer as execution_writer
    participant DB as PostgreSQL
    participant RabbitMQ as Celery Queue
    participant Worker as Solver worker (celery_worker_scip, _highs, ...)
    participant Solver as SolverAdapter

    User->>Frontend: Enter problem JSON
    Frontend->>API: POST /solve {variables, constraints, objective, options}
    API->>PSS: solve_maintenance_gate dependency → get_bool("SOLVE_MAINTENANCE_MODE")
    alt SOLVE_MAINTENANCE_MODE == true
        API->>Frontend: 503 + Retry-After
    end
    API->>API: enforce_org_rate_limit(org) → 429 when over the request limits

    API->>PSS: enforce_tier_caps() → get_instance_limits(): max_variables, daily solve quota
    alt limit exceeded
        API->>Frontend: 403 "Limit exceeded"
    end

    API->>API: enqueue_async_solve(): auto-route solver (select_solver)
    API->>API: validate_problem() → check refs are valid (BEFORE any enqueue)
    API->>API: resolve_queue(solver)
    API->>Writer: insert_pending(execution_id, org_id, provenance, model_project_version_id?)
    Writer->>DB: CREATE ModelExecution(id='exe_...', status='pending', origin, source_kind/source_id)
    API->>RabbitMQ: solve_async.apply_async(queue=resolve_queue(solver), e.g. 'solve_scip')

    alt POST /solve (sync contract)
        API->>API: wait_for_task(budget 100s, threadpool)
        alt finished in budget
            API->>Frontend: 200 shaped OptimizationResult (historic contract)
        else still running
            API->>Frontend: 202 {task_id, execution_id} → poll
        end
    else POST /solve/async
        API->>Frontend: 202 {task_id, execution_id}
    end

    RabbitMQ->>Worker: Dequeue task
    Worker->>Worker: _assert_queue_match(solver_name) → reject if mismatch
    Worker->>Writer: mark_running_by_task(task_id)
    Worker->>Solver: SolverAdapter.solve(problem, on_progress?)
    Note over Worker,Solver: SCIP streams per-incumbent progress → ws:execution:{id} (Live Solve)

    alt Solve succeeds / time_limit / infeasible
        Solver-->>Worker: {status, objective_value, variables, gap?}
        Worker->>Writer: mark_completed_by_task(task_id, result)
        Writer->>DB: UPDATE ModelExecution SET status='completed', result_data, objective_value WHERE status IN ('pending','running')
    else Solver error (raised OR internal status='error')
        Worker->>Writer: mark_failed_by_task(task_id, error)
        Writer->>DB: UPDATE ModelExecution SET status='failed', error
    end

    Note over DB: execution_reaper (every 15 min) reconciles stale rows — terminal-wins, never overwrites a completed row

    Frontend->>Frontend: Poll GET /solve/async/{task_id} (+ WS live chart)
    API->>DB: SELECT * FROM ModelExecution WHERE org_id=? ...
    API->>Frontend: 200 {status, objective_value, variables, execution_time_ms}
    Frontend->>Frontend: Display solution chart
```

## Critical Points

### Pre-Solve Validation
1. **Maintenance mode**: the `solve_maintenance_gate` dependency reads `SOLVE_MAINTENANCE_MODE`; when it is on, every solve endpoint answers 503 with `Retry-After`
2. **`enforce_tier_caps()`**: checks the instance limits (`instance_max_variables`, `instance_max_daily_solves`; 0 means unlimited) and clamps the time limit. There is one set of limits per instance, not one per plan
3. **`validate_problem()`**: checks variable refs in objective/constraints — rejects BEFORE enqueue

### One async pipeline (ADR-007)
1. **Every entry point** (`/solve`, `/solve/async`, template, import, project, multi-objective,
   `execute_model`, triggers) enqueues the same `solve_async` pipeline; sync contracts are thin
   wrappers that wait with a budget and degrade to `202 + task_id`.
2. **Single writer**: `execution_writer` owns every ModelExecution state transition; the atomic
   `UPDATE … WHERE status IN ('pending','running')` makes the worker↔reaper race terminal-wins.
3. **Idempotency**: a duplicate `Idempotency-Key` attaches to the original run (same
   `execution_id`, exactly one row) instead of re-solving.

### Queue Routing per Solver
1. **`resolve_queue(solver_name)`**: maps "scip" → "solve_scip"
2. **Worker `_assert_queue_match()`**: rejects if a task arrives on the wrong queue
3. **Reason**: each solver has a worker sized for it, so a slow run on one solver does not hold up another (see [`../05-infrastructure/05-celery-queue-workers.md`](../05-infrastructure/05-celery-queue-workers.md))

### Timing
- Sync wrappers wait 100 s (`ASYNC_WAIT_TIMEOUT_SECONDS`), then degrade to 202 (the client polls; `request()` in the frontend
  resolves the 202 transparently via `awaitAsyncSolveResult`)
- Polling every 1.5-5 seconds typically; Live Solve chart via WebSocket `ws:execution:{id}`
- Solver timeout: via `options.time_limit_seconds` (clamped to the instance limit)

## Relevant Files

- `app/api/v2/solve.py` — entry points and sync wrappers
- `app/api/v2/solve_pipeline.py` — `enqueue_async_solve`, `enforce_tier_caps`, `wait_for_task`, result shapers
- `app/api/v2/deps/solve_maintenance_gate.py` — the maintenance gate
- `app/domains/solver/tasks/solve_tasks.py:solve_async` — the Celery worker task
- `app/domains/solver/execution_writer.py` — the single ModelExecution writer
- `app/tasks/execution_reaper.py` — stale-row reconciler (terminal-wins)
- `app/domains/solver/adapters/` — SolverAdapter impls (`scip.py`, `highs.py`, `cbc.py`, `glpk.py`, `jaos.py`, `hexaly.py`)
- `app/domains/solver/queue_routing.py:resolve_queue()` — queue selection
- `app/models/optimization_model.py:ModelExecution` — execution record
