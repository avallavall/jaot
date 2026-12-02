# Component Architecture

> React 19 Server Components by default. `"use client"` only where there is state, effects, or interaction. Radix UI + Tailwind CSS 4. Organized **by feature**, not by type.

## Hierarchy

```mermaid
graph TD
    Page["Page (server or client)<br/>src/app/[locale]/workspace/page.tsx"]
    Layout["Layout<br/>layout.tsx (sidebar + chrome)"]
    Feature["Feature Component<br/>BuilderCanvas, MemberTable..."]
    UI["UI Primitive<br/>Radix + Tailwind (Button, Card, Dialog)"]
    Data["Data fetch<br/>useEffect + api.ts"]

    Page --> Layout
    Layout --> Feature
    Feature --> UI
    Page --> Data

    style Page fill:#E1F5E1
    style Layout fill:#CFE2FF
    style Feature fill:#FFF3CD
    style UI fill:#F0F0F0
    style Data fill:#E7E7E7
```

## Component types

| Type | Description | Example |
|------|-------------|---------|
| Page | server by default (public pages); the pages behind sign-in are client components | `(public)/page.tsx` (server), `workspace/page.tsx` (client) |
| Layout | chrome; client where it mounts `<ProtectedRoute>` | `(public)/layout.tsx` (server), `workspace/layout.tsx` (client) |
| Server Component | stateless; renders on the server | static content blocks |
| Client Component | `"use client"` + hooks | forms, buttons, interactive widgets |
| UI Primitive | Radix + Tailwind, reusable | `Button`, `Card`, `Dialog` |
| Feature Component | composes primitives + domain logic | `BuilderCanvas`, `MemberTable` |

## `src/components/` structure

```
components/
├── ui/                (Radix primitives: button, card, dialog, select, tabs...)
├── account/           (AccountSecuritySection, AccountDataSection)
├── admin/             (VerificationQueue, AuthorLeaderboard, analytics/, platform/, settings/)
├── auth/              (ProtectedRoute, EmailVerificationBanner)
├── author/            (AnalyticsKPICards, VerificationRequest, NotificationPreferences)
├── builder/           (BuilderCanvas xyflow, PropertiesPanel, BuilderToolbar, nodes/, edges/)
├── contact/           (ContactForm)
├── docs/              (DocsSidebar, SearchModal, CodeBlock)
├── feedback/          (FormulationRating)
├── guidance/          (WelcomeWizard, SkillLevelSelector, EmptyState)
├── i18n/              (LanguageSwitcher, FallbackProvider)
├── landing/           (ProvenOptimalHero, CatalogIndex, the showcase sections)
├── layout/            (sidebar, Breadcrumbs, Footer, nav-items, PublicHeaderAuth)
├── legal/             (CookieConsent, SolverDisclaimer)
├── llm/               (ChatPanel, FormulationPanel, FileAttachmentChip)
├── marketplace/       (MarketplaceListingClient, ModelDetailClient, FeaturedCarousel)
├── motion/            (Reveal)
├── notifications/     (NotificationBell)
├── publish/           (RichTextEditor, LogoUpload, ScreenshotUpload)
├── seo/               (JsonLd)
├── settings/          (AnthropicKeySettings)
├── solve/             (SolverSelect, StructuredSolutionView, ParetoChart, compare/)
├── studio/            (WorkspaceShell, panels/, versioning/, store/, datasets/, assistant/)
├── theme/             (ThemeProvider, ThemeToggle)
├── triggers/          (TriggerForm, ScheduleForm, RunHistoryTable)
├── workspace/         (WorkspaceSwitchPrompt)
├── workspaces/        (MemberTable, InviteDialog)
└── MaintenanceBanner.tsx
```

The login and signup forms are not components: they live in `app/[locale]/login/page.tsx` and `app/[locale]/signup/page.tsx`.

## Design system

- **Tailwind CSS 4** — utility-first, dark mode via `next-themes`.
- **Radix UI** — accessible primitives (Dialog, Popover, Tooltip, Select).
- **Icons:** `lucide-react`.
- **Charts:** `recharts` (time series, pie, bar).
- **Rich editor:** Tiptap (markdown, tables, links) in the marketplace publish form (`publish/RichTextEditor`).
- **Flow editor:** `@xyflow/react` in `BuilderCanvas`.

## Conventions

- Props with a named interface, never `React.FC`.
- Server Component by default — `"use client"` only when necessary.
- Images → `next/image`, never `<img>`.
- Styles → Tailwind + `className`, no inline styles.
- Accessibility → Radix primitives (already ARIA-compliant).

## Debt

- **`admin/page.tsx`** mixes the stats dashboard with the maintenance toggle, which also exists under `admin/settings`.
