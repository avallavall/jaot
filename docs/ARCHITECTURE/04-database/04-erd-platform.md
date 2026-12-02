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

    ORGANIZATION : string id (pk)
    ORGANIZATION : string name

    USER : string id (pk)
    USER : string email
    USER : string organization_id (fk)

    WORKSPACE : string id (pk)
    WORKSPACE : string organization_id (fk)
    WORKSPACE : string name

    AUDIT_LOG : string id (pk) "aud_*"
    AUDIT_LOG : string organization_id (fk)
    AUDIT_LOG : string workspace_id "nullable, no FK"
    AUDIT_LOG : string actor_id "user id, no FK"
    AUDIT_LOG : string actor_name
    AUDIT_LOG : string action
    AUDIT_LOG : string target_type "nullable"
    AUDIT_LOG : string target_id "nullable"
    AUDIT_LOG : json before_state "nullable"
    AUDIT_LOG : json after_state "nullable"
    AUDIT_LOG : datetime created_at "indexed"

    NOTIFICATION : string id (pk) "ntf_*"
    NOTIFICATION : string organization_id (fk)
    NOTIFICATION : string user_id (fk)
    NOTIFICATION : string type "execution_completed|new_review|..."
    NOTIFICATION : string title
    NOTIFICATION : string message
    NOTIFICATION : string link "nullable"
    NOTIFICATION : string channel "in_app|email|both"
    NOTIFICATION : bool is_read
    NOTIFICATION : datetime created_at

    NOTIFICATION_PREFERENCE : string id (pk) "npf_*"
    NOTIFICATION_PREFERENCE : string user_id (fk)
    NOTIFICATION_PREFERENCE : string event_type
    NOTIFICATION_PREFERENCE : string channel
    NOTIFICATION_PREFERENCE : bool enabled

    ANALYTICS_EVENT : string id (pk) "ae_*"
    ANALYTICS_EVENT : string user_id "no FK"
    ANALYTICS_EVENT : string org_id "no FK"
    ANALYTICS_EVENT : string event_type "user.signup|solver.solve|marketplace.publish|..."
    ANALYTICS_EVENT : string country_code "nullable"
    ANALYTICS_EVENT : json metadata "JSON payload"
    ANALYTICS_EVENT : datetime created_at "indexed"

    PLATFORM_SETTING : string key (pk) "SOLVE_MAINTENANCE_MODE|instance_max_daily_solves|..."
    PLATFORM_SETTING : string value "text"
    PLATFORM_SETTING : string description "nullable"
    PLATFORM_SETTING : datetime updated_at
    PLATFORM_SETTING : string updated_by "nullable"

    PLATFORM_SETTING_AUDIT : int id (pk) "autoincrement"
    PLATFORM_SETTING_AUDIT : string setting_key "no FK"
    PLATFORM_SETTING_AUDIT : string old_value "nullable"
    PLATFORM_SETTING_AUDIT : string new_value "nullable"
    PLATFORM_SETTING_AUDIT : string changed_by
    PLATFORM_SETTING_AUDIT : string category "nullable"
    PLATFORM_SETTING_AUDIT : datetime changed_at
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
