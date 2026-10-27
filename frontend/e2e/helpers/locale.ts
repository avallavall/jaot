/**
 * Locale helpers for E2E tests.
 *
 * next-intl uses `localePrefix: "as-needed"` so English (default) has no
 * prefix while every other locale gets `/{locale}` prepended.
 */

import fs from "fs";
import path from "path";
import type { Locator, Page } from "@playwright/test";

export const DEFAULT_LOCALE = "en";

const LOCALES = ["en", "es", "ca", "fr", "de"] as const;

/** "Language", "Idioma", "Langue", "Sprache": the label before the colon, per locale. */
const LANGUAGE_LABELS: string[] = [
  ...new Set(
    LOCALES.map((locale) => {
      const file = path.join(__dirname, "..", "..", "messages", `${locale}.json`);
      const messages = JSON.parse(fs.readFileSync(file, "utf-8")) as {
        common: { languageSwitcher: { label: string } };
      };
      return messages.common.languageSwitcher.label.split(":")[0].trim();
    }),
  ),
];

/**
 * The LanguageSwitcher button, by its accessible name ("Language: English",
 * "Idioma: Español"). The public header's phone menu is also a dropdown
 * trigger with an icon, so `[data-slot="dropdown-menu-trigger"]` matches both.
 */
export function languageSwitcher(page: Page): Locator {
  return page.getByRole("button", { name: new RegExp(`^(${LANGUAGE_LABELS.join("|")})\\b`) });
}

/**
 * Return the locale-prefixed path.
 *
 * - English / undefined locale: returns path unchanged.
 * - Other locales: prepends `/{locale}`.
 * - Edge cases: root `/` or empty string with a non-default locale returns `/{locale}`.
 */
export function localePath(path: string, locale?: string): string {
  if (!locale || locale === DEFAULT_LOCALE) {
    return path;
  }
  const normalized = path === "/" || path === "" ? "" : path;
  return `/${locale}${normalized}`;
}

/**
 * Return an unanchored RegExp matching the (optionally locale-prefixed) path.
 *
 * Useful for `expect(page).toHaveURL(localeURL("/login", "es"))`.
 */
export function localeURL(path: string, locale?: string): RegExp {
  const target = localePath(path, locale);
  const escaped = target.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return new RegExp(escaped);
}
