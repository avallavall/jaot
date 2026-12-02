# App Router Map

> Next.js 16 App Router. All routes live under `[locale]/`. Public / auth / dashboard / admin separation. The auth guard is a component wrapper (`<ProtectedRoute>`), not the request proxy (`src/proxy.ts`).

## Diagram

```mermaid
flowchart TB
    Root["[locale]/ · Root Layout<br/>NextIntlClientProvider → FallbackProvider"]

    Root --> Providers["providers.tsx<br/>ThemeProvider → AuthProvider → GuidanceProvider<br/>+ WelcomeWizard + TooltipSingletonProvider + MaintenanceBanner"]

    Providers --> Public["(public) · public routes"]
    Providers --> AuthRoutes["auth routes"]
    Providers --> Dashboard["protected routes"]
    Providers --> AdminRoutes["admin routes"]
    Providers --> Maintenance["maintenance/ (maintenance page)"]
    Providers --> UserProfile["user/[userId] · user profile (no guard)"]
    Providers --> OrgLegacy["org/[orgId] · redirects to /marketplace/authors/[orgId]"]

    Public --> PublicHome["/ · landing"]
    Public --> PublicDocs["/docs"]
    Public --> PublicLicenses["/licenses"]
    Public --> PublicContact["/contact"]
    Public --> PublicLegal["/privacy · /terms"]
    Public --> PublicMarketplace["/marketplace"]
    PublicMarketplace --> PublicModel["/marketplace/[modelId]"]
    PublicMarketplace --> PublicAuthors["/marketplace/authors/[orgId]"]

    AuthRoutes --> Login["login"]
    AuthRoutes --> Signup["signup"]
    AuthRoutes --> Forgot["forgot-password"]
    AuthRoutes --> Reset["reset-password"]
    AuthRoutes --> Verify["verify-email"]
    AuthRoutes --> Join["join/[token] (invite)"]

    Dashboard --> Workspace["workspace/* · dashboard, profile, settings, API keys, team, audit"]
    Dashboard --> Builder["builder/* · model builder"]
    Dashboard --> Solve["solve/* · solver UI"]
    Dashboard --> Triggers["triggers/* · automation"]
    Dashboard --> Studio["studio/* · Model, Analyze & Solve"]

    AdminRoutes --> AdminDash["admin/* · stats, organizations, users, models, executions, settings"]

    style Public fill:#E1F5E1
    style AuthRoutes fill:#FFF3CD
    style Dashboard fill:#CFE2FF
    style AdminRoutes fill:#F8D7DA
    style Maintenance fill:#F5C2C7
```

## Protection by type

| Type | Guard | File |
|------|---------|---------|
| Public | none | `frontend/src/app/[locale]/(public)/...` |
| Auth (sign-in) | redirect if already authenticated | logic in `login/page.tsx` / `signup/page.tsx` |
| Dashboard | `<ProtectedRoute>` → `useAuth().isAuthenticated` | the `layout.tsx` of `workspace`, `builder`, `solve`, `studio` and `triggers` |
| Admin | `<ProtectedRoute requireAdmin>` → `useAuth().user.is_admin` | `admin/layout.tsx` |
| Maintenance | the proxy rewrites every page to `/maintenance` while `GET /api/v2/health` reports `maintenance: true` (cached 15 s); `/admin`, `/login` and requests carrying a session cookie pass | `src/proxy.ts`, `src/lib/maintenance.ts` |

## Notes

- **The proxy does not check auth.** `src/proxy.ts` (what Next.js 16 calls the former `middleware.ts`) only runs the next-intl locale routing and the maintenance rewrite. The guard lives in components. Simple, but it means server components cannot know whether the user is authenticated before rendering.
- **A page load does not always ask the API for a session.** With no session hint in the browser, `AuthProvider` skips `/auth/me`; `<ProtectedRoute>` then calls `ensureSession()` before it sends anybody to `/login` (see [`02-state-management.md`](./02-state-management.md)).
- **Legacy redirects:** `org/[orgId]` and `marketplace/sellers/[orgId]` redirect to `marketplace/authors/[orgId]`. `[...rest]` is the catch-all that returns the localized 404.
- **Route groups `(public)`** help visual organization without affecting the URL.
- **Shared shell:** each protected section has its own `layout.tsx`, and all of them mount the same `Sidebar` + `Breadcrumbs`. The `builder` canvas and `studio/[modelId]` pages are full-screen, without the sidebar.
- **Maintenance overlay:** `api.ts` dispatches `jaot:maintenance` when any request answers 503 with body `status=maintenance`; `MaintenanceBanner` listens and covers the page.
