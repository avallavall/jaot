# ERD Core — Identity + Model + Execution

> Core platform entities: User, Organization, Workspace, APIKey, RefreshToken, ModelProject, ModelExecution. Multi-tenant org-scoped.

> **Note (ADR-008):** there are no billing entities. The migration
> `20260924_drop_billing_tables` dropped their 9 tables and 13 columns from the database.

## Diagram

```mermaid
erDiagram
    ORGANIZATION ||--o{ USER : "owns_users"
    ORGANIZATION ||--o{ APIKEY : "has_api_keys"
    ORGANIZATION ||--o{ WORKSPACE : "has_workspaces"
    ORGANIZATION ||--o{ MODEL_PROJECT : "owns_models"
    ORGANIZATION ||--o{ MODEL_EXECUTION : "executes_models"

    USER ||--o{ APIKEY : "owns_keys"
    USER ||--o{ REFRESHTOKEN : "auth_tokens"
    USER ||--o{ WORKSPACE_MEMBER : "workspace_roles"

    WORKSPACE ||--o{ WORKSPACE_MEMBER : "has_members"
    WORKSPACE ||--o{ WORKSPACE_INVITE : "has_invites"
    WORKSPACE ||--o{ WORKSPACE_REMOVAL : "removed_members"

    MODEL_PROJECT ||--o{ MODEL_EXECUTION : "runs (by id, no FK)"

    ORGANIZATION {
        string id PK "org_*"
        string name
        string plan "free|starter|pro|business (a label, limits are instance-wide)"
        string owner_user_id FK "nullable"
        bool is_active
    }

    USER {
        string id PK "usr_*"
        string email UK
        string name "the one name every page shows"
        string organization_id FK
        string password_hash "nullable for API-key-only"
        bool email_verified
        string email_change_nonce "nullable, the latest email-change link"
        string role "admin|member"
    }

    APIKEY {
        string id PK "key_*"
        string user_id FK
        string organization_id FK
        string key_hash "SHA-256"
        datetime expires_at "nullable"
    }

    REFRESHTOKEN {
        string id PK "rt_*"
        string user_id FK
        string jti UK
        datetime expires_at
        bool revoked
    }

    WORKSPACE {
        string id PK "wks_*"
        string organization_id FK
        string name
        string description "nullable"
        bool is_active
    }

    WORKSPACE_MEMBER {
        string id PK "wkm_*"
        string workspace_id FK
        string user_id FK
        string organization_id FK
        string role "admin|editor|solver|viewer"
    }

    WORKSPACE_INVITE {
        string id PK "inv_*"
        string workspace_id FK
        string organization_id FK
        string role
        string method
        string token_hash UK
        datetime expires_at
        bool is_revoked
    }

    WORKSPACE_REMOVAL {
        string id PK "wkr_*"
        string workspace_id FK
        string user_id FK
        string organization_id FK
        datetime removed_at "an invite created before it is refused"
    }

    MODEL_PROJECT {
        string id PK "mp_*"
        string organization_id FK
        string workspace_id FK "nullable"
        string name
        string status
    }

    MODEL_EXECUTION {
        string id PK "exe_*"
        string organization_id FK
        string executed_by_user_id FK "nullable"
        string model_project_id "nullable, no FK"
        string model_project_version_id "nullable, no FK"
        string organization_model_id "legacy opaque id, no FK"
        string comparison_id FK "nullable, a solver-comparison run"
        string status "pending|running|completed|failed|timeout|cancelled"
        string solver_name "nullable"
        string origin "default manual"
        float objective_value "result"
    }
```

## Notes

- `ModelProject` is the model entity (see [`02-erd-marketplace.md`](./02-erd-marketplace.md)). There is no
  `optimization_models` table: `app/models/optimization_model.py` holds `ModelExecution`,
  `ModelReview` and `ModelReviewReport`.
- `model_executions` has three composite indexes: `ix_model_exec_org_created`
  (`organization_id`, `created_at`), `ix_model_exec_status_created` (`status`, `created_at`)
  and `ix_model_exec_org_solver_created` (`organization_id`, `solver_name`, `created_at`),
  which serves the executions list filtered to one solver.
- `refresh_tokens` has no `organization_id`; it reaches the organization through the user.
