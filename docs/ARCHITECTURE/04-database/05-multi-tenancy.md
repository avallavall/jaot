# Multi-Tenancy Architecture — org_id Filtering

> Critical security: every org-scoped query MUST filter by `organization_id`. Missing filters = IDOR vulnerability.

## Security Flow

```mermaid
flowchart TD
    A["Client sends request<br/>Authorization: Bearer {token}"] --> B["AuthMiddleware validates JWT/APIKey<br/>Extracts user + organization_id"]
    B --> C["CurrentOrg dependency injected<br/>request.state.organization"]
    C --> D{"Is the entity org-scoped?"}

    D -->|YES: ModelExecution, Trigger, APIKey| E["ALWAYS:<br/>WHERE organization_id = ?.id<br/>AND entity_id = ?"]
    D -->|NO: User, Organization, PlatformSetting| F["org_id NOT included in WHERE<br/>uses user_id or setting_key"]

    E --> G["Org-bound result<br/>Return 200 + data"]
    F --> H["Result without org filtering<br/>Return 200 + data"]

    E --> I["Attacker attempts<br/>GET /api/v2/models/executions/exe_org2_123<br/>With an org1 token"]
    I --> J["Query: WHERE id=exe_org2_123<br/>AND organization_id=org1"]
    J --> K["No match in DB<br/>Return 404"]
    K --> L["IDOR prevented"]

    F --> M["A setting or a user row<br/>is looked up by its own key"]
```

## Org-Scoped Models (ALWAYS filter)

| Model | Mandatory filter | Risk |
|---|---|---|
| ModelExecution | `organization_id` | Exposes secrets, results |
| SolveTrigger / TriggerRun / TriggerSchedule | `organization_id` | Webhook hijacking |
| APIKey | `organization_id` | API impersonation |
| LLMConversation | `organization_id` | Exposes prompts, customer data |
| ModelBuilderDocument | `organization_id` | Exposes formulations, strategies |
| ModelProject / ModelProjectVersion | `organization_id` | Exposes models, version history |
| WorkspaceMember | `organization_id` + `workspace_id` | Role escalation |
| Workspace | `organization_id` | Data exfiltration |

## Non-Org-Scoped Models

| Model | Reason | Filter |
|---|---|---|
| User | Looked up by id or email; each user belongs to exactly one organization (`users.organization_id`) | `id` (PK) or `email` |
| Organization | Root entity | `id` (PK) |
| PlatformSetting | Global singleton | `key` (PK) |
| ModelProjectListing | Public marketplace facet (1:1 with an org-owned ModelProject) | `status='published'` + `is_public` |
| AnalyticsEvent | Aggregated analytics | `user_id` + `org_id` (both as filters) |

## Golden Rule: CurrentOrg Dependency

```python
from sqlalchemy import select

# CORRECT: controller receives CurrentOrg, uses SA 2.0 select()
# (the session is synchronous: no await)
@router.get("/executions/{execution_id}")
def get_execution(
    execution_id: str,
    org: CurrentOrg,  # Dependency-injected
    db: DBSession,
):
    # Always filtered — SA 2.0 style
    stmt = (
        select(ModelExecution)
        .where(
            ModelExecution.id == execution_id,
            ModelExecution.organization_id == org.id,  # ← REQUIRED
        )
    )
    execution = db.execute(stmt).scalar_one_or_none()
    if execution is None:
        raise HTTPException(status_code=404)  # also when it belongs to another org
    return execution

# WRONG: No org_id filter = IDOR
@router.get("/executions/{execution_id}")
def get_execution(execution_id: str, db: DBSession):
    stmt = select(ModelExecution).where(
        ModelExecution.id == execution_id
        # ← MISSING organization_id check = CRITICAL IDOR
    )
    return db.execute(stmt).scalar_one_or_none()
```

## Security Audit

### Checks:
1. `tests/test_tenant_isolation.py` → organization B gets a 404 (or an empty list) for organization A's data, with the same 404 text as a missing row
2. `lint-imports` (pre-commit + CI) → the import contracts in `pyproject.toml`, no cross-domain leaks
3. No linter detects a missing `organization_id` filter: a new org-scoped endpoint needs its own cross-tenant test

### Historical Violation Examples:
- **Phase 10**: ModelExecution without org_id filter → **CRITICAL**. Hotfix = revert + add filter.
- **Phase 42**: Workspace listing without org_id → **HIGH**. Enumeration attack.

## Solve Idempotency Specification

**Scenario**: a client retries `POST /solve` with the same `Idempotency-Key`.

```python
# Executed-once pattern (ADR-008: no ledger — the row IS the invariant):
1. (org_id, Idempotency-Key, canonical_body) binds to a stable execution_id
2. First call: insert_pending → enqueue solve_async → one ModelExecution row
3. Replay: attaches to the SAME execution_id (cached row), never re-solves
# CONTRACT-TEST: tests/api/test_solve_idempotency_plan05.py
```

## Implementation Files

- `app/api/deps.py:CurrentOrg` — dependency resolver
- `app/shared/core/auth_middleware.py` — JWT/APIKey extraction
- `app/api/v2/auth.py` — sign-up, sign-in and account endpoints
- `app/domains/solver/execution_writer.py` — single ModelExecution writer
