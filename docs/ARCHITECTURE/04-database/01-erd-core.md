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

    ORGANIZATION : string id (pk) "org_*"
    ORGANIZATION : string name
    ORGANIZATION : string plan "free|starter|pro|business (a label, limits are instance-wide)"
    ORGANIZATION : string owner_user_id (fk) "nullable"
    ORGANIZATION : bool is_active

    USER : string id (pk) "usr_*"
    USER : string email (unique)
    USER : string name "the one name every page shows"
    USER : string organization_id (fk)
    USER : string password_hash "nullable for API-key-only"
    USER : bool email_verified
    USER : string email_change_nonce "nullable, the latest email-change link"
    USER : string role "admin|member"

    APIKEY : string id (pk) "key_*"
    APIKEY : string user_id (fk)
    APIKEY : string organization_id (fk)
    APIKEY : string key_hash "SHA-256"
    APIKEY : datetime expires_at "nullable"

    REFRESHTOKEN : string id (pk) "rt_*"
    REFRESHTOKEN : string user_id (fk)
    REFRESHTOKEN : string jti (unique)
    REFRESHTOKEN : datetime expires_at
    REFRESHTOKEN : bool revoked

    WORKSPACE : string id (pk) "wks_*"
    WORKSPACE : string organization_id (fk)
    WORKSPACE : string name
    WORKSPACE : string description "nullable"
    WORKSPACE : bool is_active

    WORKSPACE_MEMBER : string id (pk) "wkm_*"
    WORKSPACE_MEMBER : string workspace_id (fk)
    WORKSPACE_MEMBER : string user_id (fk)
    WORKSPACE_MEMBER : string organization_id (fk)
    WORKSPACE_MEMBER : string role "admin|editor|solver|viewer"

    WORKSPACE_INVITE : string id (pk) "inv_*"
    WORKSPACE_INVITE : string workspace_id (fk)
    WORKSPACE_INVITE : string organization_id (fk)
    WORKSPACE_INVITE : string role
    WORKSPACE_INVITE : string method
    WORKSPACE_INVITE : string token_hash (unique)
    WORKSPACE_INVITE : datetime expires_at
    WORKSPACE_INVITE : bool is_revoked

    WORKSPACE_REMOVAL : string id (pk) "wkr_*"
    WORKSPACE_REMOVAL : string workspace_id (fk)
    WORKSPACE_REMOVAL : string user_id (fk)
    WORKSPACE_REMOVAL : string organization_id (fk)
    WORKSPACE_REMOVAL : datetime removed_at "an invite created before it is refused"

    MODEL_PROJECT : string id (pk) "mp_*"
    MODEL_PROJECT : string organization_id (fk)
    MODEL_PROJECT : string workspace_id (fk) "nullable"
    MODEL_PROJECT : string name
    MODEL_PROJECT : string status

    MODEL_EXECUTION : string id (pk) "exe_*"
    MODEL_EXECUTION : string organization_id (fk)
    MODEL_EXECUTION : string executed_by_user_id (fk) "nullable"
    MODEL_EXECUTION : string model_project_id "nullable, no FK"
    MODEL_EXECUTION : string model_project_version_id "nullable, no FK"
    MODEL_EXECUTION : string organization_model_id "legacy opaque id, no FK"
    MODEL_EXECUTION : string comparison_id (fk) "nullable, a solver-comparison run"
    MODEL_EXECUTION : string status "pending|running|completed|failed|timeout|cancelled"
    MODEL_EXECUTION : string solver_name "nullable"
    MODEL_EXECUTION : string origin "default manual"
    MODEL_EXECUTION : float objective_value "result"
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
