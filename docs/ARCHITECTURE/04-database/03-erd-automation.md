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

    ORGANIZATION : string id (pk)
    ORGANIZATION : string name

    WORKSPACE : string id (pk)
    WORKSPACE : string organization_id (fk)
    WORKSPACE : string name

    USER : string id (pk)
    USER : string email
    USER : string organization_id (fk)

    MODEL_PROJECT : string id (pk) "mp_*"
    MODEL_PROJECT : string organization_id (fk)
    MODEL_PROJECT : string name

    MODEL_BUILDER_DOCUMENT : string id (pk) "bld_*"
    MODEL_BUILDER_DOCUMENT : string organization_id (fk)
    MODEL_BUILDER_DOCUMENT : string created_by (fk to User) "nullable"
    MODEL_BUILDER_DOCUMENT : string name
    MODEL_BUILDER_DOCUMENT : json canvas_json "UI visual tree"
    MODEL_BUILDER_DOCUMENT : json model_json "serialized model"
    MODEL_BUILDER_DOCUMENT : datetime created_at

    MODEL_VERSION : string id (pk) "ver_*"
    MODEL_VERSION : string document_id (fk)
    MODEL_VERSION : string organization_id (fk)
    MODEL_VERSION : json canvas_json "snapshot at version time"
    MODEL_VERSION : json model_json "snapshot at version time"
    MODEL_VERSION : int sequence "auto-incrementing"
    MODEL_VERSION : bool is_named "user gave it a name"
    MODEL_VERSION : string version_name "nullable"

    SOLVE_TRIGGER : string id (pk) "trg_*"
    SOLVE_TRIGGER : string organization_id (fk)
    SOLVE_TRIGGER : string document_id (fk) "nullable, builder document"
    SOLVE_TRIGGER : string version_id (fk) "nullable, RESTRICT: version pinned"
    SOLVE_TRIGGER : string model_project_id (fk) "nullable, studio project"
    SOLVE_TRIGGER : string model_project_version_id (fk) "nullable, RESTRICT: version pinned"
    SOLVE_TRIGGER : string workspace_id (fk) "nullable"
    SOLVE_TRIGGER : string created_by (fk to User) "nullable"
    SOLVE_TRIGGER : string name
    SOLVE_TRIGGER : string description "nullable"
    SOLVE_TRIGGER : string trigger_secret "stored as a hash"
    SOLVE_TRIGGER : string solver_name "nullable"
    SOLVE_TRIGGER : string webhook_url
    SOLVE_TRIGGER : string webhook_secret "nullable"
    SOLVE_TRIGGER : json override_schema "input field mapping"
    SOLVE_TRIGGER : bool is_enabled
    SOLVE_TRIGGER : int total_runs "counter"

    TRIGGER_RUN : string id (pk) "trun_*"
    TRIGGER_RUN : string trigger_id (fk)
    TRIGGER_RUN : string organization_id (fk)
    TRIGGER_RUN : string execution_id "id of the ModelExecution, no FK"
    TRIGGER_RUN : string source "default manual"
    TRIGGER_RUN : string status "pending|running|completed|failed"
    TRIGGER_RUN : bool webhook_delivered "nullable"
    TRIGGER_RUN : datetime created_at
    TRIGGER_RUN : datetime completed_at "nullable"

    TRIGGER_SCHEDULE : string id (pk) "tsch_*"
    TRIGGER_SCHEDULE : string trigger_id (fk) "unique"
    TRIGGER_SCHEDULE : string organization_id (fk)
    TRIGGER_SCHEDULE : string cron_expression "0 9 * * MON"
    TRIGGER_SCHEDULE : string timezone "default UTC"
    TRIGGER_SCHEDULE : bool is_enabled
    TRIGGER_SCHEDULE : int consecutive_failures
    TRIGGER_SCHEDULE : datetime last_run_at "nullable"
    TRIGGER_SCHEDULE : datetime next_run_at "nullable"
    TRIGGER_SCHEDULE : int beat_task_id "nullable, the Celery Beat PeriodicTask row"

    LLM_CONVERSATION : string id (pk) "conv_*"
    LLM_CONVERSATION : string organization_id (fk)
    LLM_CONVERSATION : string user_id (fk)
    LLM_CONVERSATION : string model_id "nullable, no FK"
    LLM_CONVERSATION : string model_project_id "nullable, no FK"
    LLM_CONVERSATION : datetime expires_at "TTL: 24h default"
    LLM_CONVERSATION : datetime created_at

    LLM_MESSAGE : string id (pk) "msg_*"
    LLM_MESSAGE : string conversation_id (fk)
    LLM_MESSAGE : string role
    LLM_MESSAGE : string content
    LLM_MESSAGE : int input_tokens "nullable"
    LLM_MESSAGE : int output_tokens "nullable"
    LLM_MESSAGE : decimal cost_eur "nullable"
    LLM_MESSAGE : datetime created_at

    CONVERSATION_ATTACHMENT : string id (pk) "att_*"
    CONVERSATION_ATTACHMENT : string conversation_id (fk)
    CONVERSATION_ATTACHMENT : string filename
    CONVERSATION_ATTACHMENT : string mime_type
    CONVERSATION_ATTACHMENT : string extracted_text
    CONVERSATION_ATTACHMENT : datetime created_at
```

## Critical points

- **ModelBuilderDocument + ModelVersion**: the document is mutable, versions (table `model_version_snapshots`) are immutable snapshots.
- **A trigger points at one model**: a builder document (`document_id` + `version_id`) or a studio project (`model_project_id` + `model_project_version_id`).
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
