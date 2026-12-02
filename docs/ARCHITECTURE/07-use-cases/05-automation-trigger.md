# Use Case: Automation via Triggers — Schedule + Webhook

> Automation flow: cron or inbound HTTP trigger → launches an async solve of a pinned model version → notifies the result (in-app notification + outbound webhook).

## Diagram

```mermaid
sequenceDiagram
    participant User as User
    participant Frontend as Frontend (/triggers)
    participant API as API /api/v2/triggers
    participant DB as PostgreSQL
    participant CeleryBeat as Celery Beat (DatabaseScheduler)
    participant RabbitMQ as Celery Queues
    participant Worker as Solver worker
    participant Default as Default worker
    participant WebhookOut as Outbound Webhook

    note over User,API: --- SETUP TRIGGER ---
    User->>Frontend: "Create trigger for model version X"
    Frontend->>API: POST /triggers/ {name, webhook_url, override_schema, model_project_id + model_project_version_id (or document_id + version_id)}
    API->>DB: CREATE SolveTrigger(id='trg_...', pinned version, webhook_url, trigger_secret=SHA-256 hash)
    API->>Frontend: 201 {trigger, trigger_secret (plaintext, shown once)}

    opt Add a schedule
        Frontend->>API: POST /triggers/{id}/schedule {cron_expression, timezone}
        API->>DB: CREATE TriggerSchedule(id='tsch_...') + Beat PeriodicTask(cron_fire_task, args=[trigger_id])
        API->>Frontend: 201 schedule (next_run_at)
    end

    note over CeleryBeat,Default: --- SCHEDULE FIRING (CRON) ---
    CeleryBeat->>RabbitMQ: cron_fire_task(trigger_id) on jaot_default at each tick
    RabbitMQ->>Default: Dequeue cron_fire_task
    Default->>DB: Load trigger + schedule, update next_run_at
    alt disabled, owner deactivated, or the previous cron run is still pending/running
        Default->>DB: skip (an overlap is recorded as TriggerRun 'skipped_overlap')
    else
        Default->>Default: fire_trigger(trigger, overrides=None)
    end

    note over User,API: --- HTTP FIRE (INBOUND) ---
    User->>API: POST /triggers/{trigger_id}/fire {override_data} + Authorization: Bearer {trigger_secret}
    API->>API: rate limit per address, then compare SHA-256(secret) with the stored hash
    alt Secret missing or invalid
        API->>User: 401 "Unauthorized"
    end
    API->>API: rate limit per trigger (10/min, 500/day)
    API->>API: fire_trigger(trigger, override_data)

    note over API,WebhookOut: --- fire_trigger (cron, /fire and "Run now" share it) ---
    API->>API: check_fire(): overrides against override_schema, solver name known
    alt refused
        API->>DB: CREATE TriggerRun(status='validation_failed')
        API->>RabbitMQ: deliver_webhook_task (tells the owner)
    else accepted
        API->>DB: CREATE TriggerRun(id='trun_...', status='pending')
        API->>RabbitMQ: trigger_solve_task → queue of the model's solver (after commit)
        API->>User: 202 {run_id, status='pending'}
    end

    RabbitMQ->>Worker: Dequeue trigger_solve_task
    Worker->>DB: TriggerRun status='running'
    Worker->>Worker: Load the pinned version, apply overrides, instance caps + daily quota
    Worker->>Worker: Solve (SolverService)
    Worker->>DB: CREATE ModelExecution(origin='triggered', trigger_id) → completed / failed via execution_writer
    Worker->>DB: UPDATE TriggerRun(status, execution_id, result_data, completed_at)
    Worker->>DB: Notification to the trigger creator (execution completed / failed)
    Worker->>RabbitMQ: deliver_webhook_task(webhook_url, payload, webhook_secret)

    RabbitMQ->>Default: Dequeue deliver_webhook_task
    Default->>WebhookOut: POST {webhook_url} + X-Jaot-Event, X-Jaot-Signature
    alt Delivery fails
        Default->>Default: Retry up to 3 times (30 s, 60 s, 120 s)
        Default->>DB: After the last attempt: Notification "Webhook delivery failed"
    end

    User->>API: GET /triggers/{trigger_id}/runs/{run_id}
    API->>DB: SELECT trigger_runs WHERE id=run_id AND trigger_id=? AND organization_id=?
    API->>User: 200 {status, execution_id, result_data}
```

## Critical Points

### Schedule (Cron)
1. **Celery Beat** keeps its schedule in the database (`sqlalchemy-celery-beat`). Creating a `TriggerSchedule` also creates a `PeriodicTask` row; `beat_task_id` links the two
2. **Cron expression**: standard (0 9 * * MON = 9 AM Mondays), validated against a minimum interval
3. **Timezone**: one per schedule (`timezone`, default `UTC`)
4. **Overlap**: a tick is skipped while the previous cron run is still `pending` or `running`
5. **Auto-disable**: `consecutive_failures` counts failed runs; the schedule is disabled after 5 in a row

### HTTP Fire (/fire)
1. **Public endpoint**: does not require API key auth (separate trigger secret)
2. **Secret verification**: SHA-256 of `Authorization: Bearer {secret}` (or `trigger_secret` in the body) compared with the stored hash
3. **Rate limiting**: 30/min per address before the lookup, then 10/min and 500/day per trigger
4. **Override schema**: the caller's `override_data` is validated against the trigger's `override_schema` and merged into the pinned model
5. **"Run now"** (`POST /triggers/{id}/run`) fires the same pipeline as the signed-in user, without the secret

### Webhook Outbound
1. **Signing**: HMAC-SHA256(webhook_secret, payload) in the `X-Jaot-Signature` header (`sha256=...`), when the trigger has a `webhook_secret`
2. **Retry**: up to 3 retries with backoff (30 s, 60 s, 120 s)
3. **Timeout**: 10 s per attempt
4. **Destination**: the trigger's `webhook_url` (n8n, Zapier, custom endpoint)

### Fair use
- **Free**: trigger solves cost nothing (ADR-008) — same as manual solves
- **Limits**: the instance caps and the daily solve quota (`instance_max_daily_solves`) apply to triggered solves too
- **Routing**: a triggered solve runs on its solver's queue with Celery time limits, like any other solve

## Relevant Files

- `app/api/v2/triggers.py` — CRUD, `POST /triggers/{id}/fire`, `POST /triggers/{id}/run`, runs
- `app/api/v2/schedules.py`, `app/services/schedule_service.py` — cron schedules and their Beat rows
- `app/models/trigger.py:SolveTrigger, TriggerRun, TriggerSchedule`
- `app/tasks/cron_tasks.py:cron_fire_task` — what Beat calls at each tick
- `app/tasks/trigger_tasks.py:trigger_solve_task` — the triggered solve
- `app/tasks/webhook_tasks.py`, `app/services/webhook_service.py` — outbound webhook delivery and signing
- `app/services/trigger_service.py` — business logic (`check_fire`, `fire_trigger`, `solve_dispatch`)
- `app/shared/core/celery_app.py` — Celery config; Beat uses the database scheduler
