# ERD Marketplace — Listings + Reviews + Favorites

> Marketplace entities post-fusion (ADR-006 / P1.5): the marketplace is a **facet** of the
> studio's `ModelProject` — a 1:1 `ModelProjectListing` row. Favorites, view events and
> reviews all key on `model_project_id`.

> **Note (ADR-008):** the marketplace is **free and collaborative**. There are no prices,
> payouts or paid placements in the schema.

> **Note:** the pre-fusion tables `model_catalog` and `organization_models`, and the columns
> that pointed at them, were dropped by the migration `20260801_contract_release`.

## Diagram

```mermaid
erDiagram
    ORGANIZATION ||--o{ MODEL_PROJECT : "owns"
    ORGANIZATION ||--o{ VERIFICATION_REQUEST : "requests_badge"

    MODEL_PROJECT ||--|| MODEL_PROJECT_LISTING : "publishes_as (1:1 facet)"
    MODEL_PROJECT ||--o{ MODEL_PROJECT_VERSION : "commits"

    USER ||--o{ USER_FAVORITE : "favorites_models"
    USER ||--o{ RECENT_MODEL : "recently_opened"
    USER ||--o{ FORMULATION_RATING : "rates_formulations"
    USER ||--o{ MODEL_REVIEW : "reviews_models"

    MODEL_PROJECT ||--o{ USER_FAVORITE : "favorited_by"
    MODEL_PROJECT ||--o{ RECENT_MODEL : "opened_by"
    MODEL_PROJECT ||--o{ MODEL_VIEW_EVENT : "gets_viewed"
    MODEL_PROJECT ||--o{ MODEL_REVIEW : "receives_reviews"
    MODEL_REVIEW ||--o{ MODEL_REVIEW_REPORT : "reported_by"

    LLM_CONVERSATION ||--o{ FORMULATION_RATING : "triggers_feedback"

    ORGANIZATION {
        string id PK
        string name
        bool is_verified "author badge"
    }

    USER {
        string id PK
        string email
        string slug "public username"
        string name "shown as the display name"
        string bio "profile"
    }

    MODEL_PROJECT {
        string id PK "mp_* (or preserved legacy id)"
        string name
        string organization_id FK "author org"
        string source_type "builder|template|marketplace|import|..."
        string source_ref "origin listing/template id (forks)"
        string current_version_id "last commit"
    }

    MODEL_PROJECT_LISTING {
        string model_project_id PK, FK "1:1 with the project"
        string name "public name"
        string category "finance|logistics|..."
        string status "draft|published"
        bool is_public
        bool is_official "seeded from the template library"
        string pinned_version_id "the version the marketplace serves"
        string author_organization_id FK
        string generator_type "nullable — generator facet (officials)"
        json input_schema "nullable"
        int total_executions
        float avg_rating "auto-computed rollup"
    }

    MODEL_PROJECT_VERSION {
        string id PK "mpv_*"
        string model_project_id FK
        string organization_id FK
        int sequence "unique per project"
        json model_json
        string content_hash
        string commit_summary
    }

    USER_FAVORITE {
        string id PK
        string user_id FK
        string model_project_id FK
        datetime created_at
    }

    RECENT_MODEL {
        string id PK
        string user_id FK
        string model_project_id FK
        datetime last_accessed
        int access_count
    }

    MODEL_VIEW_EVENT {
        string id PK "mve_*"
        string model_project_id FK
        string event_type "impression|view"
        string viewer_organization_id "nullable (anonymous)"
        string viewer_country "nullable"
        datetime created_at
    }

    MODEL_REVIEW {
        string id PK
        string model_project_id FK
        string user_id FK
        string organization_id FK
        int rating "1-5"
        string title "nullable"
        string comment "nullable"
        bool is_visible
        bool is_reported
    }

    MODEL_REVIEW_REPORT {
        string id PK "rrp_*"
        string review_id FK
        string user_id FK
        string organization_id FK
        string reason "nullable"
    }

    FORMULATION_RATING {
        string id PK "frt_*"
        string conversation_id FK
        string user_id FK
        string organization_id FK
        string zone
        string rating
        string comment "nullable"
    }

    VERIFICATION_REQUEST {
        string id PK "vrf_*"
        string organization_id FK
        string requested_by FK
        string status
        datetime created_at
    }

    LLM_CONVERSATION {
        string id PK "conv_*"
        string organization_id FK
        string model_project_id "nullable — studio-scoped chats"
    }
```

## Critical points

- **ModelProjectListing**: the ONLY marketplace entity. PK == FK to `model_projects`
  (CASCADE). The project stays org-scoped and editable; the listing serves the **pinned
  committed version** publicly. Officials (the 102 template seeds) carry a *generator facet*
  (`generator_type` + `input_schema`); community listings are static snapshots.
- **Adoption, not sales**: "Use in studio" forks the listing into the adopter's org
  (`ModelProject.source_type='marketplace'`, `source_ref=listing id`). That fork row IS the
  adoption — there is no counter on the listing. Every screen counts these rows through
  `adoption_counts`, so the number cannot drift from its own definition.
- **Reviews**: keyed on `model_project_id`, one per user per model (unique index on
  `user_id` + `model_project_id`), gated anti-spam (reviewer's org must have a fork
  + a completed execution); `avg_rating` rolls up onto the listing.
- **Ratings** (formulation): tied to LLM conversations, not executions. Feedback on
  formulation quality.
- **Verification**: badge only for verified authors (anti-spam).

## Relevant files

- `app/models/model_project.py:ModelProject, ModelProjectVersion, ModelProjectListing`
- `app/models/favorite.py:UserFavorite, RecentModel` — user bookmarks and recently opened models
- `app/models/optimization_model.py:ModelReview, ModelReviewReport` — reviews and their reports
- `app/models/formulation_rating.py:FormulationRating` — LLM feedback
- `app/models/verification_request.py:VerificationRequest` — author verification
- `app/models/model_view_event.py:ModelViewEvent` — analytics
- `app/api/v2/routes/models/catalog.py` — public browse/detail/schema over listings
