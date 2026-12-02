# Internationalization (next-intl)

> 5 locales: `en`, `es`, `ca`, `fr`, `de`. All routes live under `[locale]/*`. Locale detected by URL → cookie → default `en`.

## Request → translation

```mermaid
flowchart LR
    Req["GET /es/workspace"]
    Req --> Routing["next-intl routing<br/>src/i18n/routing.ts"]
    Routing --> Detect["detects locale (URL → cookie)"]
    Detect --> Fallback["fallback: defaultLocale = en"]
    Fallback --> Load["src/i18n/request.ts<br/>loads messages/{locale}.json + en.json as baseline"]
    Load --> Provider["NextIntlClientProvider"]
    Provider --> Hook["useTranslations() / getTranslations()"]
    Hook --> Render["t('key') → text"]
```

## Server vs Client

```mermaid
graph TD
    Layout["[locale]/layout.tsx (server)"]
    Layout -->|setRequestLocale| Server["Server Components<br/>await getTranslations()"]
    Layout -->|NextIntlClientProvider| Client["Client Components<br/>'use client' + useTranslations()"]

    Server --> Meta["generateMetadata"]
    Server --> Render["server-side rendering"]

    Client --> Interactive["forms, buttons, etc."]
```

## Configuration (`src/i18n/routing.ts`)

```typescript
export const routing = defineRouting({
  locales: ["en", "es", "ca", "fr", "de"],
  defaultLocale: "en",
  localePrefix: "as-needed",    // /en/... omitted, others prefixed
  localeCookie: { name: "NEXT_LOCALE", maxAge: 60 * 60 * 24 * 365 },
});
```

## Message files

```
frontend/messages/
  en.json   (canonical source)
  es.json
  ca.json
  fr.json
  de.json
```

Keys nested by namespace:
```json
{
  "common": { "jaot": "JAOT", "optimizationAsAService": "..." },
  "admin": { "dashboard": { "title": "Admin Dashboard" } }
}
```

## Usage

```typescript
// Server component
const t = await getTranslations({ locale, namespace: "common" });
const title = t("jaot");

// Client component ("use client")
const t = useTranslations("admin.dashboard");
return <h1>{t("title")}</h1>;
```

## Conventions

- **No inline strings** in code — everything goes through a JSON key.
- **Validation:** `npm run check-i18n` (`scripts/check-i18n-keys.mjs`) verifies that every key used in the code exists in all 5 locales.
- **Plurals:** `intl-messageformat` (transitive dependency of next-intl).
- **LanguageSwitcher:** component in `src/components/i18n/LanguageSwitcher.tsx` does `router.replace` with the new locale.

## Debt

- **Cache busting:** if the JSON files change, the bundle includes them at build time. Without a redeploy, changes do not show up.

## Missing keys

A key missing in a locale does not break rendering: `getMessageFallback` in `src/i18n/request.ts` returns the English string, and `FallbackProvider` (`src/components/i18n/FallbackProvider.tsx`) picks up the marked text. A key missing in `en.json` too renders as `namespace.key`.
