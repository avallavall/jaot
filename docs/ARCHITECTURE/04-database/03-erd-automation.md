# ERD Automation + AI — Triggers, LLM, Builder

> Automation entities: SolveTrigger, TriggerRun, TriggerSchedule, LLMConversation, ModelBuilderDocument, ModelVersion.

## Diagram

```mermaid
erDiagram
    ORGANIZATION ||--o{ SOLVE_TRIGGER : "owns_triggers"
    ORGANIZATION ||--o{ LLM_CONVERSATION : "has_conversations"
    ORGANIZATION ||--o{ MODEL_BUILDER_DOCUMENT : "owns_documents"

    WORKSPACE ||--o{ SOLVE_TRIGGER : "scopes_trigger"

    USER ||--o{ LLM_CONVERSATION : "starts_conversations"
    USER ||--o{ SOLVE_TRIGGER : "creates_trigger"

    SOLVE_TRIGGER ||--o{ TRIGGER_RUN : "fires_runs"
    SOLVE_TRIGGER ||--o| TRIGGER_SCHEDULE : "has_cron (1:1)"

    MODEL_BUILDER_DOCUMENT ||--o{ MODEL_VERSION : "snapshots"
    MODEL_BUILDER_DOCUMENT ||--o{ SOLVE_TRIGGER : "attached_to (builder)"
    MODEL_PROJECT ||--o{ SOLVE_TRIGGER : "attached_to (studio)"

    LLM_CONVERSATION ||--o{ LLM_MESSAGE : "contains_messages"
    LLM_CONVERSATION ||--o{ CONVERSATION_ATTACHMENT : "has_attachments"

    ORGANIZATION {
        string id PK
        string name
    }

    WORKSPACE {
        string id PK
        string organization_id FK
        string name
    }

    USER {
        string id PK
        string email
        string organization_id FK
    }

    MODEL_PROJECT {
        string id PK "mp_*"
        string organization_id FK
        string name
    }

    MODEL_BUILDER_DOCUMENT {
        string id PK "bld_*"
        string organization_id FK
        string created_by FK "to user; nullable"
        string name
        json canvas_json "UI visual tree"
        json model_json "serialized model"
        datetime created_at
    }

    MODEL_VERSION {
        string id PK "ver_*"
        string document_id FK
        string organization_id FK
        json canvas_json "snapshot at version time"
        json model_json "snapshot at version time"
        int sequence "auto-incrementing"
        bool is_named "user gave it a name"
        string version_name "nullable"
    }

    SOLVE_TRIGGER {
        string id PK "trg_*"
        string organization_id FK
        string document_id FK "nullable, builder document"
        string version_id FK "nullable, RESTRICT: version pinned"
        string model_project_id FK "nullable, studio project"
        string model_project_version_id FK "nullable, RESTRICT: version pinned"
        string workspace_id FK "nullable"
        string created_by FK "to user; nullable"
        string name
        string description "nullable"
        string trigger_secret "stored as a hash"
        string solver_name "nullable"
        string webhook_url
        string webhook_secret "nullable"
        json override_schema "input field mapping"
        bool is_enabled
        int total_runs "counter"
    }

    TRIGGER_RUN {
        string id PK "trun_*"
        string trigger_id FK
        string organization_id FK
        string execution_id "id of the ModelExecution, no FK"
        string source "default manual"
        string status "pending|running|completed|failed"
        bool webhook_delivered "nullable"
        datetime created_at
        datetime completed_at "nullable"
    }

    TRIGGER_SCHEDULE {
        string id PK "tsch_*"
        string trigger_id FK "unique"
        string organization_id FK
        string cron_expression "0 9 * * MON"
        string timezone "default UTC"
        bool is_enabled
        int consecutive_failures
        datetime last_run_at "nullable"
        datetime next_run_at "nullable"
        int beat_task_id "nullable, the Celery Beat PeriodicTask row"
    }

    LLM_CONVERSATION {
        string id PK "conv_*"
        string organization_id FK
        string user_id FK
        string model_id "nullable, no FK"
        string model_project_id "nullable, no FK"
        datetime expires_at "TTL: 24h default"
        datetime created_at
    }

    LLM_MESSAGE {
        string id PK "msg_*"
        string conversation_id FK
        string role
        string content
        int input_tokens "nullable"
        int output_tokens "nullable"
        decimal cost_eur "nullable"
        datetime created_at
    }

    CONVERSATION_ATTACHMENT {
        string id PK "att_*"
        string conversation_id FK
        string filename
        string mime_type
        string extracted_text
        datetime created_at
    }
```

## Critical points

- **ModelBuilderDocument + ModelVersion** (table `model_version_snapshots`): what the retired visual builder stored. The rows stay and nothing creates new ones.
- **A trigger points at one model**: a studio project (`model_project_id` + `model_project_version_id`). One made while the visual builder existed points at a builder document (`document_id` + `version_id`) and still fires.
- **SolveTrigger.version_id / model_project_version_id**: FKs with RESTRICT. A version cannot be deleted while a trigger pins it.
- **TriggerSchedule**: 1:1 with SolveTrigger (`trigger_id` is unique). Celery Beat keeps its own schedule tables (`sqlalchemy-celery-beat`); `beat_task_id` links the schedule to its `PeriodicTask` row.
- **LLMConversation**: org-scoped + user-scoped. Expires after 24h by default (`LLM_CONVERSATION_TTL_HOURS` in PSS).
- **LLMRetainedSpend** (`llm_retained_spend`, not in the diagram): keeps the cost and tokens of deleted conversations so the monthly AI budget still counts them.
- **ConversationAttachment**: text extracted from an uploaded file by `document_extraction.py` and passed to the assistant as context. It is not indexed in RAG.

## Relevant files

- `app/models/builder_document.py:ModelBuilderDocument`
- `app/models/model_version.py:ModelVersion`
- `app/models/trigger.py:SolveTrigger, TriggerRun, TriggerSchedule`
- `app/models/llm_conversation.py:LLMConversation, LLMMessage, LLMRetainedSpend`
- `app/models/conversation_attachment.py:ConversationAttachment`
- `app/api/v2/triggers.py` — CRUD + /fire endpoint
- `app/api/v2/schedules.py`, `app/services/schedule_service.py` — cron schedules
- `app/api/v2/llm.py` — conversation management + streaming
- `app/services/llm/formulation_service.py` — RAG + Claude
