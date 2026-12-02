# Celery Flow — Producer → Broker → Worker → Result

> 3-layer asynchronous architecture: producer (FastAPI), RabbitMQ broker, workers specialized per solver.

## Sequence — One solve end-to-end

```mermaid
sequenceDiagram
    participant Client as Client
    participant API as FastAPI<br/>/solve/async
    participant Gate as solve_maintenance_gate
    participant Writer as execution_writer
    participant Resolve as resolve_queue()
    participant Broker as RabbitMQ
    participant Worker as Worker SCIP<br/>SOLVER_QUEUE=solve_scip
    participant Adapter as SCIPAdapter
    participant Redis as Redis<br/>result backend
    participant WS as WebSocket<br/>pub/sub

    Client->>API: POST /solve/async?solver_name=scip (problem)
    API->>Gate: Depends(solve_maintenance_gate)
    Gate-->>API: ok (flag=false)
    API->>Resolve: resolve_queue('scip')
    Resolve-->>API: 'solve_scip'
    API->>Writer: insert_pending(execution_id, org, provenance)
    Writer-->>API: ok
    API->>Broker: apply_async(queue='solve_scip')
    Broker-->>API: task_id
    API-->>Client: 202 Accepted {task_id, execution_id, ws_url, poll_url}

    Broker->>Worker: deliver solve_async
    Worker->>Worker: _assert_queue_match('scip') ✓
    Worker->>Writer: mark_running_by_task
    Worker->>Adapter: solve(problem)
    Adapter->>Adapter: build SCIP model + pyscipopt
    Adapter-->>Worker: OptimizationResult
    Worker->>Writer: mark_completed_by_task
    Worker->>Redis: store result (TTL 7d)
    Worker->>WS: publish ws:execution:{id}

    Client->>API: GET /solve/async/{task_id}
    API->>Redis: get result
    API-->>Client: 200 {status, objective, solution}
```

## Infrastructure topology

```mermaid
flowchart LR
    subgraph FastAPICluster["FastAPI (producer)"]
        Endpoint["POST /solve"]
        SolveOrch["enqueue_async_solve<br/>(solve_pipeline.py)"]
        CeleryProducer["celery_app"]
    end

    subgraph RabbitMQBroker["RabbitMQ"]
        Exchange["default exchange"]
        Q1["solve_scip"]
        Q2["solve_highs"]
        Q3["jaot_default"]
        Q4["solve_cbc · solve_glpk · solve_jaos<br/>solve_hexaly · solve_compare"]
    end

    subgraph WorkerPool["Workers (separate containers)"]
        W1["celery_worker_scip"]
        W2["celery_worker_highs"]
        W3["celery_worker_default"]
        W4["one worker per queue:<br/>cbc · glpk · jaos · hexaly · compare"]
    end

    subgraph Storage["Backends"]
        Redis["Redis<br/>result + rate limit + pub/sub"]
        PostgreSQL["PostgreSQL<br/>execution logs + model history"]
    end

    Endpoint --> SolveOrch
    SolveOrch -->|apply_async queue=solve_scip| CeleryProducer
    CeleryProducer --> Exchange

    Exchange --> Q1
    Exchange --> Q2
    Exchange --> Q3
    Exchange --> Q4

    Q1 --> W1
    Q2 --> W2
    Q3 --> W3
    Q4 --> W4

    W1 --> Redis
    W2 --> Redis
    W3 --> Redis
    W4 --> Redis
    W1 --> PostgreSQL
    W2 --> PostgreSQL
    W3 --> PostgreSQL
    W4 --> PostgreSQL
    Redis -.->|WS events| Endpoint
```

Memory and CPU limits, concurrency and pool sizes per worker are in
[`05-celery-queue-workers.md`](../05-infrastructure/05-celery-queue-workers.md). The Hexaly worker
only runs under the `hexaly` compose profile.

## Maintenance mode (SOLVE_MAINTENANCE_MODE)

```mermaid
flowchart TB
    Endpoint["POST /solve"]
    Gate["solve_maintenance_gate<br/>Depends()"]
    PSS["PSS.get_bool<br/>SOLVE_MAINTENANCE_MODE"]
    Reject["HTTP 503<br/>Retry-After: 600"]
    Proceed["continue pipeline"]

    Endpoint --> Gate
    Gate --> PSS
    PSS -->|true| Reject
    PSS -->|false| Proceed
    Reject --> Client["Client + exponential backoff"]
```

## Celery configuration (`app/shared/core/celery_app.py`)

- **Broker:** RabbitMQ (AMQP) — `CELERY_BROKER_URL`
- **Result backend:** Redis with 7-day TTL
- **Acks:** `task_acks_late=True` (ack after completion)
- **Requeue:** `task_reject_on_worker_lost=True` (retries if the worker dies)
- **Static routes:** none — `task_routes` is empty. Everything either takes the default queue (`task_default_queue = "jaot_default"`) or is routed by the producer
- **Dynamic routes:** the solve tasks → `resolve_queue(solver_name)` in the producer; comparisons → `solve_compare`
- **Beat:** three static entries, all on `jaot_default` — `hexaly_platform_license_expiry_sweep` (daily), `reap_stale_executions` and `requeue_unqueued_contact_messages` (every 15 minutes). Trigger cron schedules are rows in the beat tables, added at runtime
- **Events:** `worker_send_task_events=True` + `task_send_sent_event=True` → celery-exporter to Prometheus

## Notes

- **`_assert_queue_match`:** first statement inside the outer `try` in `solve_async`, `solve_multi_objective_async` and `solve_model_async` (`solve_tasks.py`). Reads `os.getenv("SOLVER_QUEUE")` — env var injected by `docker-compose.prod.yml`. Raises `SolverQueueMismatchError` on mismatch, with a non-leaking message.
- **WebSocket:** Redis relays `ws:execution:{execution_id}` events for real-time updates to the client.
- **Result TTL:** the Celery result expires after 7 days. The `ModelExecution` row keeps the outcome, and `GET /models/executions/{execution_id}` reads it from the database.
- **Transactionality:** `execution_writer` owns every ModelExecution state change; a `SolverError` marks the row failed (atomic `UPDATE … WHERE status IN ('pending','running')` — terminal-wins vs the reaper).
- **Queue after the commit, never before.** A service that flushes and leaves the commit to its caller must not `delay()` at the call site: the worker owns a different connection, so it can look for a row that is not visible yet, find nothing and drop the work. `queue_after_commit` (`app/shared/db/after_commit.py`) moves the `delay()` onto SQLAlchemy's `after_commit` and cancels it on `after_rollback`. Four call sites use it. One caveat it was written for: anything that commits the Session's *connection* directly — `PeriodicTaskChanged.update_from_session` does, unless you pass `commit=False` — makes `after_commit` never fire and the queued job disappear.
- **The reaper sweeps three tables.** `reap_stale_executions` settles abandoned `ModelExecution` rows against the Celery result backend. A `pending` row whose solver queue still holds messages is left alone, because it may be waiting its turn behind a long solve. `reap_stale_trigger_runs` does the same for `TriggerRun`, because `cron_fire_task` refuses to fire while any run of that trigger looks unfinished — so one abandoned run stops that schedule for good, and every later tick records an ordinary-looking `skipped_overlap`. A `TriggerRun` stores no task id, so that sweep asks the broker which runs a worker is holding rather than judging by age alone. `reap_stale_comparisons` closes a `SolverComparison` whose columns are all settled and whose time budget is spent.
- **No countdown longer than 30 minutes.** A worker holds a delayed message unacknowledged until it is due. RabbitMQ closes a channel that holds one past `consumer_timeout` (30 minutes by default), and the Celery worker then shuts down. Work that is due days later goes out from a beat sweep instead (the onboarding emails did, until ADR-010 removed them).
- **Removing a beat entry takes a migration.** Beat keeps its schedule in `celery_periodictask`, so deleting an entry from `beat_schedule` leaves the row enabled: Beat keeps sending the task and the worker logs "Received unregistered task" each time. Delete the row in the migration that goes with the change, as `20260924_drop_billing_beat` and `20261129_drop_onboarding_emails` do.
