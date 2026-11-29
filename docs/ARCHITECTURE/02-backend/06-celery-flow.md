# Celery Flow — Producer → Broker → Worker → Result

> 3-layer asynchronous architecture: producer (FastAPI), RabbitMQ broker, workers specialized per solver.

## Sequence — One solve end-to-end

```mermaid
sequenceDiagram
    participant Client as Client
    participant API as FastAPI<br/>/solve
    participant Gate as solve_maintenance_gate
    participant Writer as execution_writer
    participant Resolve as resolve_queue()
    participant Broker as RabbitMQ
    participant Worker as Worker SCIP<br/>SOLVER_QUEUE=solve_scip
    participant Adapter as SCIPAdapter
    participant Redis as Redis<br/>result backend
    participant WS as WebSocket<br/>pub/sub

    Client->>API: POST /solve (problem, solver='scip')
    API->>Gate: Depends(solve_maintenance_gate)
    Gate-->>API: ok (flag=false)
    API->>Writer: insert_pending(execution_id, org, provenance)
    Writer-->>API: ok
    API->>Resolve: resolve_queue('scip')
    Resolve-->>API: 'solve_scip'
    API->>Broker: apply_async(queue='solve_scip')
    Broker-->>API: task_id
    API-->>Client: 202 Accepted {execution_id, task_id}

    Broker->>Worker: deliver solve_async
    Worker->>Worker: _assert_queue_match('scip') ✓
    Worker->>Adapter: solve(problem)
    Adapter->>Adapter: build SCIP model + pyscipopt
    Adapter-->>Worker: OptimizationResult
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
        SolveOrch["SolveOrchestrator"]
        CeleryProducer["celery_app"]
    end

    subgraph RabbitMQBroker["RabbitMQ"]
        Exchange["default exchange"]
        Q1["solve_scip"]
        Q2["solve_highs"]
        Q3["default"]
    end

    subgraph WorkerPool["Workers (separate containers)"]
        W1["celery_worker_scip<br/>3G / 2.0 CPU"]
        W2["celery_worker_highs<br/>1G / 1.0 CPU"]
        W3["celery_worker_default<br/>256M / 0.25 CPU"]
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

    Q1 --> W1
    Q2 --> W2
    Q3 --> W3

    W1 --> Redis
    W2 --> Redis
    W3 --> Redis
    W1 --> PostgreSQL
    W3 --> PostgreSQL
    Redis -.->|WS events| Endpoint
```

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
- **Static routes:** none — `task_routes` is empty. Everything either takes the default queue or is routed by the producer
- **Dynamic routes:** `solve_async` → `resolve_queue(solver_name)` in the producer
- **Events:** `worker_send_task_events=True` + `task_send_sent_event=True` → celery-exporter to Prometheus

## Notes

- **`_assert_queue_match`:** first statement inside the outer `try` in `solve_async` and `solve_model_async` (`solve_tasks.py`). Reads `os.getenv("SOLVER_QUEUE")` — env var injected by `docker-compose.prod.yml`. Raises `SolverQueueMismatchError` on mismatch, with a non-leaking message.
- **WebSocket:** Redis relays `ws:execution:{execution_id}` events for real-time updates to the client.
- **Retry TTL:** results expire after 7 days → GET returns 404.
- **Transactionality:** `execution_writer` owns every ModelExecution state change; a `SolverError` marks the row failed (atomic `UPDATE … WHERE status IN ('pending','running')` — terminal-wins vs the reaper).
- **Queue after the commit, never before.** A service that flushes and leaves the commit to its caller must not `delay()` at the call site: the worker owns a different connection, so it can look for a row that is not visible yet, find nothing and drop the work. `queue_after_commit` (`app/shared/db/after_commit.py`) moves the `delay()` onto SQLAlchemy's `after_commit` and cancels it on `after_rollback`. Four call sites use it. One caveat it was written for: anything that commits the Session's *connection* directly — `PeriodicTaskChanged.update_from_session` does, unless you pass `commit=False` — makes `after_commit` never fire and the queued job disappear.
- **The reaper sweeps three tables.** `reap_stale_executions` settles abandoned `ModelExecution` rows against the Celery result backend. A `pending` row whose solver queue still holds messages is left alone, because it may be waiting its turn behind a long solve. `reap_stale_trigger_runs` does the same for `TriggerRun`, because `cron_fire_task` refuses to fire while any run of that trigger looks unfinished — so one abandoned run stops that schedule for good, and every later tick records an ordinary-looking `skipped_overlap`. A `TriggerRun` stores no task id, so that sweep asks the broker which runs a worker is holding rather than judging by age alone. `reap_stale_comparisons` closes a `SolverComparison` whose columns are all settled and whose time budget is spent.
- **No countdown longer than 30 minutes.** A worker holds a delayed message unacknowledged until it is due. RabbitMQ closes a channel that holds one past `consumer_timeout` (30 minutes by default), and the Celery worker then shuts down. Work that is due days later goes out from a beat sweep instead (the onboarding emails did, until ADR-010 removed them).
- **Removing a beat entry takes a migration.** Beat keeps its schedule in `celery_periodictask`, so deleting an entry from `beat_schedule` leaves the row enabled: Beat keeps sending the task and the worker logs "Received unregistered task" each time. Delete the row in the migration that goes with the change, as `20260924_drop_billing_beat` and `20261129_drop_onboarding_emails` do.
