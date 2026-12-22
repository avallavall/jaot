# Alembic Migrations Pipeline

> Incremental schema versioning. A DROP or RENAME is allowed when it is the right
> change (owner, 2026-08-02); what a rollback restores is the container image, not
> the schema, so an irreversible migration needs a backup taken before the deploy.
> The deploy takes one before every migration.

## CI/CD Flow

```mermaid
flowchart LR
    A["Developer changes a model<br/>app/models/optimization_model.py"] --> B["alembic revision --autogenerate<br/>-m 'add solver_name to executions'"]
    B --> C["Generates infra/alembic/versions/<br/>20260416_add_solver_name_to_model_executions.py"]
    C --> D["Review migration<br/>Is a DROP/RENAME reversible?"]
    D --> E{"Is the change safe?"}
    E -->|NO| F["Fix it, or note in the deploy plan<br/>that it is irreversible"]
    E -->|YES| G["Commit migration file"]
    G --> H["CI: pytest runs alembic upgrade head<br/>on the test database"]
    H --> I{"Upgrade OK?"}
    I -->|NO| J["CI fails, no deploy<br/>Fix migration"]
    I -->|YES| K["Test suite runs<br/>against new schema"]
    K --> L["Green CI on main"]
    L --> B1["Deploy: build all images<br/>(old containers keep serving)"]
    B1 --> B2["Deploy: backup.sh (pg_dump)<br/>a failed backup aborts the deploy"]
    B2 --> M["Deploy: migrate service<br/>alembic upgrade head on production DB"]
    M --> N["Schema updated"]
    N --> U["Deploy: up -d<br/>new containers start"]

    U --> O["Rollback strategy:<br/>the previous image, NOT the previous schema.<br/>Data comes back from the pre-migrate backup"]
```

## Current Migration Structure (94 total, single head)

```
infra/alembic/versions/
├── 20260219_1424_79b9cbab51f2_initial_schema.py
├── ... (2026-02 → 2026-07: builder, triggers, workspaces, LLM, settings, model projects, timestamptz, ...)
├── 20260712_p15_listings.py
├── 20260712_p15_backfill.py
├── ... (2026-07 → 2026-08: instance limits, contract release, solver comparisons, ...)
├── 20260801_contract_release.py        ← drops the pre-fusion marketplace tables
├── ... (2026-08 → 2026-09)
├── 20260924_drop_billing_tables.py     ← drops the 9 billing tables (ADR-008)
├── 20260925_workspace_removals.py
├── 20261111_llm_models_v5_5.py
├── 20261129_drop_onboarding_emails.py
├── 20261201_exec_solver_index.py
└── 20261202_email_change_nonce.py      ← Latest (head)
```

> Ask the tool rather than this list, which ages: `alembic -c infra/alembic.ini heads`
> must print exactly one head. Two means a branch that `upgrade head` will refuse.

> **Note (ADR-008):** the money/credit migrations early in the chain built tables and
> columns that `20260924_drop_billing_tables` later dropped. They stay in the chain
> untouched, so a fresh install creates and then drops them.

### Last 5 Migrations

1. **20261202_email_change_nonce.py**
   - Adds `users.email_change_nonce`, the random value the latest email-change link
     carries. Asking again writes a new one, so an older link stops working. One nullable
     column, reversible

2. **20261201_exec_solver_index.py**
   - Adds the index `ix_model_exec_org_solver_created` (`organization_id`, `solver_name`,
     `created_at`) on `model_executions` for the executions list filtered to one solver.
     Created `CONCURRENTLY`, so it takes no write lock

3. **20261129_drop_onboarding_emails.py**
   - Drops `users.onboarding_last_day` and deletes the `send-due-onboarding-emails` row
     from Celery Beat's schedule table (ADR-010). Irreversible for the data

4. **20261111_llm_models_v5_5.py**
   - Data only: moves `LLM_DEFAULT_MODEL` / `LLM_ADVANCED_MODEL` to Claude Sonnet 5.5 /
     Opus 5.5 and merges their prices, only where the old value is still in place

5. **20260925_workspace_removals.py**
   - Adds the `workspace_removals` table (an invite created before a removal is refused)
     and relabels the audit rows of a join as `member_join`

## Conventions + Rules

### Reversible by default

The additive-only rule was retired on 2026-08-02. A DROP or a RENAME is allowed when it
is the right change. What does not change is why the rule existed: **a rollback restores
the container image, not the schema.**

```python
# ✓ Reversible: downgrade() puts the schema back
def upgrade():
    op.drop_column('model_executions', 'solver_name')

def downgrade():
    op.add_column('model_executions', sa.Column('solver_name', sa.String()))

# ⚠ Irreversible: downgrade() restores the column but not the rows in it.
#   Take a database backup before deploying, and say so in the deploy plan.
def upgrade():
    op.drop_column('model_executions', 'solver_log')  # data is gone
```

Where a rename would break running code mid-deploy, the dual-write alias still works:
add the new column, have the app write both during the transition, drop the old one in a
later migration.

### ID Generation

```python
# Migrations NEVER generate IDs manually
def upgrade():
    op.add_column('users', sa.Column('id', sa.String(), nullable=False, primary_key=True))
    # Relies on app/shared/utils/id_generator.py:generate_id() in app code

# For backfill:
# 1. Migration: ADD COLUMN (nullable)
# 2. App code: backfill script using generate_id()
# 3. Follow-up migration: ALTER NOT NULL
```

### Migration Testing

```bash
# Local test:
alembic -c infra/alembic.ini downgrade -1  # Roll back the latest
alembic -c infra/alembic.ini upgrade head   # Reapply
pytest tests/migrations/ -v

# CI (.github/workflows/ci.yml, job test-backend):
# 1. A fresh postgres:18-alpine service with an empty jaot_test database, one per part
# 2. pytest: tests/conftest.py runs `alembic upgrade head` on it before the tests
# 3. tests/contracts/test_migrations_from_scratch.py applies the whole chain to an
#    empty scratch database and checks that no retired table comes back
```

## Production (`.github/workflows/deploy.yml`)

After a green CI on `main`, the deploy runs these steps in order:

1. Sync the checkout to `origin/main`.
2. **Build all images** (including `migrate`). The old containers keep serving the old
   code against the old schema; a build failure stops here, before the schema moves.
3. **Backup**: `bash deploy/backup.sh` takes a fresh `pg_dump`. A failed backup aborts
   the deploy: no snapshot, no migration.
4. **Migrate**: `docker compose --profile migrate run --rm --build migrate` runs
   `alembic upgrade head` in the one-shot `migrate` service.
5. `up -d --build` recreates the containers (the build is a cache hit), then Caddy is
   reloaded and old images are pruned.

Between steps 4 and 5 the old code runs against the new schema, for as long as the
recreate takes. A migration that drops something the old code maps breaks it for that
window.

## Pre-Commit Checklist

- [ ] Migration generated by `autogenerate` (not manual)
- [ ] A DROP/RENAME that loses data is noted in the deploy plan
- [ ] IDs are prefixed strings (generate_id)
- [ ] FK: ondelete="CASCADE" for org-scoped
- [ ] Indexes on (organization_id, created_at) for ranges
- [ ] Constraints named explicitly: `name='uq_X'`
- [ ] Timestamps: DEFAULT utcnow(), NOT NULL
- [ ] Migration tested on the test DB before merge

## Configuration Files

- `infra/alembic.ini` — Alembic config (DB connection string)
- `infra/alembic/env.py` — Script runner (autogenerate detection)
- `app/models/` — ORM definitions (source of truth)
