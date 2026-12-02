# State Management

> React Context for global shared state (auth, guidance, theme) + Zustand for feature-local state (builder canvas, studio model project). The global providers live in `providers.tsx`.

## Provider stack

```mermaid
flowchart TB
    Layout["[locale]/layout.tsx<br/>NextIntlClientProvider"]
    Layout --> Fallback["FallbackProvider (translations)"]
    Fallback --> Providers["providers.tsx"]

    Providers --> Theme["ThemeProvider (next-themes)<br/>light / dark"]
    Theme --> Auth["AuthProvider<br/>user, org, workspace, plan limits"]
    Auth --> Guidance["GuidanceProvider<br/>onboarding state"]
    Guidance --> Wizard["WelcomeWizard (modal)"]
    Guidance --> Banner["MaintenanceBanner (503 listener)"]
    Guidance --> Tooltip["TooltipSingletonProvider → page"]
```

## Context UML

```mermaid
classDiagram
    class AuthContext {
        +user: User
        +organization: Organization
        +isAuthenticated: bool
        +isLoading: bool
        +planLimits: PlanLimits
        +activeWorkspaceId: string
        +activeWorkspaceName: string
        +workspaceRole: WorkspaceRole
        +isOwner: bool
        +sessionEnded: bool
        +signedOut: bool
        +sessionUnchecked: bool
        +ensureSession() Promise
        +updateUser(changes) void
        +login(apiKey) Promise
        +loginWithEmail(email, pass, rememberMe) Promise
        +logout(redirectTo) void
        +setActiveWorkspace(id) Promise
    }

    class GuidanceContext {
        +skillLevel: SkillLevel
        +wizardStep: int
        +wizardDismissed: bool
        +wizardCompleted: bool
        +isLoading: bool
        +setSkillLevel(level) Promise
        +advanceWizard(target) Promise
        +dismissWizard() Promise
        +restartWizard() Promise
    }

    class User {
        +id: string
        +name: string
        +email: string
        +is_admin: bool
        +is_org_owner: bool
        +email_verified: bool
    }

    class Organization {
        +id: string
        +name: string
    }

    AuthContext --> User
    AuthContext --> Organization
    AuthContext --> PlanLimits
```

## Consumption

| Context | Hook | Consumers |
|----------|------|--------------|
| AuthContext | `useAuth()` | `ProtectedRoute`, `login` / `signup` pages, `workspace/*`, sidebar, public header |
| GuidanceContext | `useGuidance()` | `WelcomeWizard`, `EmptyState`, `BuilderOnboarding`, sidebar, `workspace/my-profile` |
| Theme | `useTheme()` (next-themes) | `ThemeToggle` |
| Zustand builder | `useBuilderStore()` (`src/hooks/useBuilderStore.ts`, undo/redo with `zundo`) | `BuilderCanvas`, `BuilderToolbar`, `PropertiesPanel`, studio `BuildPanel` |
| Zustand model project | `useModelProjectStore()` (`src/components/studio/store/`) | the studio workspace (`studio/[modelId]`) |

Derived hooks:
- `usePermission()` / `useWorkspacePermission()` — roles and permissions.
- `useSolvers()` — solver list cache.
- `useWebSocket()` / `useSSE()` — streaming hooks (WebSocket and server-sent events).

## Session lifecycle

- **Session hint.** The session cookies are httpOnly, so a page cannot see them. The API sets a readable `jaot_session=1` cookie next to them (`src/lib/session-hint.ts`). On mount, `AuthProvider` asks `GET /auth/me` only when the browser may hold a session: the hint cookie, a stored API key, or cached user info (`jaot_user_info`, kept 7 days). Otherwise it makes no call and sets `sessionUnchecked = true`, so an anonymous visitor of a public page causes no failing requests.
- **`ensureSession()`.** A page that needs a session asks the API before deciding. `<ProtectedRoute>` calls it when `sessionUnchecked` is true, and only redirects to `/login` after the answer. This also finds a browser signed in before the hint existed.
- **Transient failures.** `/auth/me` is retried up to 3 times on a 429, a 5xx or a network error. Only a 401 or 403 clears the local state and the hint.
- **Expiry.** No polling. `api.ts` dispatches `jaot:session-expired` when a 401 survives the refresh (see [`03-api-client.md`](./03-api-client.md)); `AuthProvider` clears the state and sets `sessionEnded`. It does not navigate: `<ProtectedRoute>` owns the redirect, so public pages stay where they are.
- **Sign-out.** `logout()` calls `POST /auth/logout`, clears the hint and the local state, sets `signedOut` and goes to `/login` (or to `redirectTo`).

## Notes

- **Two credentials:** an email sign-in is cookie-only (httpOnly session cookies). An API-key sign-in also stores the key in `localStorage` (`jaot_api_key`) and sends it as a Bearer header.
- **Overlapping workspace context:** `activeWorkspaceId/Name/Role` live in `AuthContext`. A reasonable candidate for splitting into an independent `WorkspaceContext`.
