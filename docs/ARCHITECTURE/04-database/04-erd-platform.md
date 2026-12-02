# ERD Platform — Admin, Observability, Settings

> Infrastructure entities: PlatformSetting, PlatformSettingAudit, AuditLog, AnalyticsEvent, Notification.

> **Note (ADR-008):** `UsageRecord` (credit-based usage aggregation) was removed with the
> credit system; the migration `20260924_drop_billing_tables` dropped its table.

## Diagram

```mermaid
erDiagram
    ORGANIZATION ||--o{ AUDIT_LOG : "workspace_audits"
    ORGANIZATION ||--o{ NOTIFICATION : "receives_notifications"
    ORGANIZATION ||--o{ ANALYTICS_EVENT : "generates_events"

    USER ||--o{ AUDIT_LOG : "actor_in_audit"
    USER ||--o{ NOTIFICATION : "receives_notification"
    USER ||--o{ NOTIFICATION_PREFERENCE : "configures_prefs"
    USER ||--o{ ANALYTICS_EVENT : "triggers_events"

    WORKSPACE ||--o{ AUDIT_LOG : "audited_in_workspace"

    PLATFORM_SETTING ||--o{ PLATFORM_SETTING_AUDIT : "history (by key, no FK)"

    ORGANIZATION {
        string id PK
        string name
    }

    USER {
        string id PK
        string email
        string organization_id FK
    }

    WORKSPACE {
        string id PK
        string organization_id FK
        string name
    }

    AUDIT_LOG {
        string id PK "aud_*"
        string organization_id FK
        string workspace_id "nullable, no FK"
        string actor_id "user id, no FK"
        string actor_name
        string action
        string target_type "nullable"
        string target_id "nullable"
        json before_state "nullable"
        json after_state "nullable"
        datetime created_at "indexed"
    }

    NOTIFICATION {
        string id PK "ntf_*"
        string organization_id FK
        string user_id FK
        string type "execution_completed|new_review|..."
        string title
        string message
        string link "nullable"
        string channel "in_app|email|both"
        bool is_read
        datetime created_at
    }

    NOTIFICATION_PREFERENCE {
        string id PK "npf_*"
        string user_id FK
        string event_type
        string channel
        bool enabled
    }

    ANALYTICS_EVENT {
        string id PK "ae_*"
        string user_id "no FK"
        string org_id "no FK"
        string event_type "user.signup|solver.solve|marketplace.publish|..."
        string country_code "nullable"
        json metadata "JSON payload"
        datetime created_at "indexed"
    }

    PLATFORM_SETTING {
        string key PK "SOLVE_MAINTENANCE_MODE|instance_max_daily_solves|..."
        string value "text"
        string description "nullable"
        datetime updated_at
        string updated_by "nullable"
    }

    PLATFORM_SETTING_AUDIT {
        int id PK "autoincrement"
        string setting_key "no FK"
        string old_value "nullable"
        string new_value "nullable"
        string changed_by
        string category "nullable"
        datetime changed_at
    }
```

## Critical points

- **PlatformSetting**: global singletons (not org-scoped). E.g.: `SOLVE_MAINTENANCE_MODE=true` takes all solves offline.
- **PlatformSettingAudit**: change history of the settings. It refers to a setting by `setting_key`, without a foreign key.
- **AuditLog**: org-scoped, with an optional `workspace_id`. Records per-user actions (see `AuditAction`).
- **Notification + NotificationPreference**: user-scoped. A preference is one row per (`user_id`, `event_type`, `channel`). Types are listed in `NotificationType` (`execution_completed`, `execution_failed`, `new_review`, `model_activated`, `system`, ...).
- **AnalyticsEvent**: carries `user_id` and `org_id` as plain ids, plus an optional `country_code`. For admin reports.

## Relevant files

- `app/models/platform_setting.py:PlatformSetting`
- `app/models/platform_setting_audit.py:PlatformSettingAudit`
- `app/models/audit_log.py:AuditLog, AuditAction`
- `app/models/notification.py:Notification, NotificationType, NotificationChannel`
- `app/models/notification_preference.py:NotificationPreference`
- `app/models/analytics_event.py:AnalyticsEvent`
- `app/services/platform_settings_service.py:PlatformSettingsService` — read cache + write audit
- `app/services/audit_service.py:log_action()` — wrapper for AuditLog creation
- `app/api/v2/routes/admin/` — admin endpoints for settings/audit
