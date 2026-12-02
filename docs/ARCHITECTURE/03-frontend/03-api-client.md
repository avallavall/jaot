# API Client (`src/lib/api.ts`)

> Centralized HTTP client. Handles auth (Bearer + cookies), retry with exponential backoff for reads, automatic refresh on 401, session-expiry signalling, and 503 maintenance mode detection.

## Refresh flow

```mermaid
sequenceDiagram
    participant C as Component
    participant API as api.ts
    participant Back as Backend
    participant R as /auth/refresh

    C->>API: api.loginWithEmail(email, password)
    API->>Back: POST /api/v2/auth/login/email
    Back-->>API: 200 + session cookies
    API-->>C: {user, organization}

    Note over C,API: later, the access token expires

    C->>API: api.getWorkspace(id)
    API->>Back: GET /api/v2/workspaces/{id}
    Back-->>API: 401

    API->>R: POST /api/v2/auth/refresh (credentials: include)
    alt refresh accepted
        R-->>API: 200 + new cookies
        API->>Back: GET /api/v2/workspaces/{id} (retry once)
        Back-->>API: 200
        API-->>C: data
    else refresh refused
        R-->>API: 401
        API-->>C: dispatch jaot:session-expired + throw ApiError(401)
    end
```

## Request pipeline

```mermaid
flowchart LR
    Req["request(path, options)"]
    Req --> URL["buildUrl + query params"]
    URL --> Headers["headers = {Content-Type, ...localeHeader(), ...authHeaders()}"]
    Headers --> Fetch["fetch(url, credentials: include, cache: no-store)"]

    Fetch --> OK["res.ok?"]
    OK -->|yes, 204| Return204["return undefined"]
    OK -->|yes, data| JSON["return res.json()"]

    OK -->|no| Retry["read method and isRetryableStatus?"]
    Retry -->|yes &lt; max| Wait["sleep backoff"]
    Wait --> Fetch

    Retry -->|503 maintenance| Event["dispatch jaot:maintenance"]
    Event --> Throw["throw ApiError"]

    Retry -->|401 + !_retried| Refresh["refreshAccessToken()"]
    Refresh -->|ok| Retry2["request(path, _retried=true)"]
    Retry2 --> Fetch
    Refresh -->|failed| Expired["dispatch jaot:session-expired<br/>(not for a probeSession request)"]
    Expired --> ParseErr

    Retry -->|no| ParseErr["extract error body"]
    ParseErr --> Throw
```

## Key mechanisms

| Mechanism | Description |
|-----------|-------------|
| `authHeaders()` | adds `Authorization: Bearer <apiKey>` if a key exists in `localStorage` |
| `localeHeader()` | adds `X-JAOT-Locale` from the URL prefix, so text the backend generates comes back in the language of the page |
| `refreshAccessToken()` | POST `/api/v2/auth/refresh` with a singleton `refreshPromise` to avoid race conditions. If another tab rotated the token first and the refresh answers 401, a successful `GET /auth/me` still counts as a live session |
| 401 handling | auto-refresh + retry with `_retried` flag (no infinite loop). If the refresh fails, dispatches `jaot:session-expired` (`AuthProvider` listens) and throws |
| `probeSession` option | marks a request that only asks whether a session exists (`/auth/me` on page load): its 401 does not dispatch `jaot:session-expired` |
| 503 handling | parses body `status === "maintenance"` → dispatches `jaot:maintenance` → `MaintenanceBanner` reacts. Not retried |
| Exponential backoff | only `GET`, `HEAD` and `OPTIONS` retry by default: 3 attempts, waiting 1 s then 2 s, on a 5xx or a network error. A write retries only if the caller passes its own `retry` config |
| `resolveAsync` option | solve endpoints only: a `202` + task envelope is polled at `/api/v2/solve/async/{task_id}` until the result is ready (10 min cap) |
| `ApiError` class | status + message + detail, plus `code` and `params` that the UI translates |

## Tech debt

- **No timeout on `fetch`:** requests can hang indefinitely. An `AbortController` with a timeout should be used.
- **No deduplication:** two components with the same `useEffect` fire two identical requests. A candidate for SWR / React Query if this grows.

## Referenced files

- `frontend/src/lib/api.ts` — ~2600 lines (`request`, `authHeaders`, `refreshAccessToken`, `ApiError`, all typed endpoints).
- `frontend/src/lib/session-hint.ts` — the `jaot_session` hint cookie.
- `frontend/src/contexts/AuthContext.tsx` — `probeSession()` on mount, `ensureSession()`, the `jaot:session-expired` listener and `logout()`.
