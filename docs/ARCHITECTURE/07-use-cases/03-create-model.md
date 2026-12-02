# Use Case: Create Optimization Model — Studio + AI Assistant

> Creation flow in the studio (`/studio/new`): every model is a `ModelProject` with a mutable draft and commit-grade versions (`ModelProjectVersion`). The AI assistant writes into the draft; a commit freezes it; publishing pins a committed version.

> **Note:** the older builder (`/builder`, `ModelBuilderDocument` + `ModelVersion`, routes
> under `/api/v2/builder`) still exists. It is described at the end.

## Diagram

```mermaid
sequenceDiagram
    participant User as User
    participant Frontend as Frontend (/studio)
    participant API as API /api/v2
    participant LLM as formulation_service (Claude)
    participant RAG as Qdrant (Vector DB)
    participant DB as PostgreSQL

    User->>Frontend: New model (/studio/new)
    Frontend->>API: POST /projects {name, description?, workspace_id?}
    API->>DB: CREATE ModelProject(id='mp_...', org_id, status='active')
    API->>DB: AuditLog(MODEL_EDIT)
    API->>Frontend: 201 project

    User->>Frontend: Edit in a Build lens (canvas, JModel source or assistant)
    Frontend->>API: PUT /projects/{id}/draft {model_json, canvas_json, dsl_source} + If-Match: lock version
    alt lock version is stale
        API->>Frontend: 409 Conflict
    else
        API->>DB: UPDATE draft_model_json, draft_canvas_json, draft_dsl_source
        API->>Frontend: 200 project
    end

    User->>Frontend: Ask the assistant
    Frontend->>API: POST /llm/conversations {model_project_id}
    API->>DB: CREATE LLMConversation(expires_at = now + LLM_CONVERSATION_TTL_HOURS), seeded with the draft
    API->>Frontend: 201 {conversation_id}

    Frontend->>API: POST /llm/conversations/{id}/messages {message}
    API->>API: is_llm_budget_exceeded() → 403 when the monthly budget is used up (skipped with an own API key)
    API->>API: moderate_message(message) → 422 when refused
    API->>DB: INSERT LLMMessage(role='user')

    note over API,RAG: RAG (best effort)
    API->>RAG: get_rag_context(message)
    RAG-->>API: similar documents for the system prompt

    API->>LLM: generate_formulation_resilient(messages, model)
    LLM-->>API: stream
    API->>Frontend: SSE events (status, formulation, done)
    API->>DB: INSERT LLMMessage(role='assistant', tokens, cost_eur)
    Frontend->>Frontend: Adopt the formulation into the draft → autosave (PUT /draft)

    User->>Frontend: Commit
    Frontend->>API: POST /projects/{id}/commit {summary, body?}
    API->>DB: SELECT project FOR UPDATE
    alt draft equals the current version
        API->>Frontend: 201 the current version (no new row)
    else
        API->>DB: CREATE ModelProjectVersion(sequence+1, content_hash, model_json, stats_json)
        API->>DB: UPDATE project.current_version_id
        API->>Frontend: 201 version
    end

    alt User publishes the model
        Frontend->>API: POST /projects/{id}/publish {name, category, ...}
        alt no committed version
            API->>Frontend: 400 projects.publish_needs_commit
        else
            API->>DB: UPSERT ModelProjectListing (1:1 facet) + pin current_version_id
            API->>Frontend: 200 {listing} → model visible in /marketplace
        end
    end
```

## Critical Points

### Project Lifecycle
1. **Draft**: `ModelProject` holds the mutable draft (`draft_model_json`, `draft_canvas_json`, `draft_dsl_source`) and a `draft_lock_version` for optimistic concurrency
2. **Version**: a commit creates an immutable `ModelProjectVersion`. Committing an unchanged draft is a no-op that returns the current version
3. **Published**: publishing upserts the project's `ModelProjectListing`
   facet and pins the current committed `ModelProjectVersion` — the marketplace serves
   that pinned snapshot while the author keeps editing the draft

### LLM RAG
- **Query embedding**: the message → vector via local `sentence-transformers` (`BAAI/bge-small-en-v1.5`, CPU, 384 dims)
- **Retrieval**: `get_rag_context()` searches Qdrant and formats the hits for the system prompt. It is best effort: when RAG is off or fails, the assistant answers without it
- **Streaming**: events returned via SSE, frontend renders in real time
- **Cost**: each assistant message stores its tokens and `cost_eur`; the monthly budget (`LLM_MONTHLY_BUDGET_EUR`) is checked before every message

### Validation
- **Real-time**: the canvas checks the model in the browser (`useModelValidation`: missing objective, unconnected nodes, ...)
- **Pre-solve**: `validate_problem()` runs when the model is solved (see [`02-solve-flow.md`](./02-solve-flow.md))
- **Pre-publish**: the project must have at least one committed version — publish pins it (400 without a commit)

### Auto-save
- The studio saves the draft 800 ms after the last change: `PUT /projects/{id}/draft`
- The save carries `If-Match` with the lock version; a stale one answers 409
- Saving never creates a version; only a commit does
- LLM conversation expires in 24h (configurable)

### The older builder
- `POST /builder/` creates a `ModelBuilderDocument` (`bld_...`); `PUT /builder/{id}` updates it
- `POST /builder/{id}/versions/` snapshots the canvas as an unnamed checkpoint (`ModelVersion`); `PATCH /builder/{id}/versions/{version_id}` gives it a name, and named versions are never pruned

## Relevant Files

- `app/api/v2/projects.py` — studio project CRUD, draft, commits, publish
- `app/services/model_project_service.py` — `update_draft`, `commit_version`, `publish_listing`
- `app/models/model_project.py:ModelProject, ModelProjectVersion, ModelProjectListing`
- `app/api/v2/llm.py:POST /llm/conversations/{id}/messages` — stream endpoint
- `app/services/llm/formulation_service.py:generate_formulation_resilient()`
- `app/services/llm/prompt_templates.py` — LLM prompts
- `app/services/rag/retriever.py:get_rag_context()`
- `frontend/src/components/studio/store/useAutosave.ts` — draft autosave
- `app/api/v2/builder.py`, `app/api/v2/versions.py` — the older builder documents and their versions
- `app/models/builder_document.py:ModelBuilderDocument`, `app/models/model_version.py:ModelVersion`
