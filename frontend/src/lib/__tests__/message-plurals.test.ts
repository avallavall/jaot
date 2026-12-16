/**
 * # CONTRACT-TEST: a message that counts agrees with its count, in every language.
 *
 * "1 days ago", "1 filters active", "(1 attempts)". The unit tests mock the
 * translator, so neither a missing plural nor a broken ICU pattern shows there.
 * These go through the real formatter with the real files.
 */
import { describe, expect, it, vi } from "vitest";
import { createTranslator } from "next-intl";
import ca from "../../../messages/ca.json";
import de from "../../../messages/de.json";
import en from "../../../messages/en.json";
import es from "../../../messages/es.json";
import fr from "../../../messages/fr.json";

// The shared test setup replaces next-intl with a translator that echoes keys.
vi.unmock("next-intl");

const LOCALES = { en, es, ca, fr, de } as const;

type Values = Record<string, string | number>;

/** Every message with a plural, and the values that make it say "one" and "many". */
const COUNTED: Record<string, [one: Values, many: Values]> = {
  "studio.datasetTableArity": [{ count: 1 }, { count: 2 }],
  "studio.matrix.winner": [
    { solver: "SCIP", metric: "x", wins: 1, total: 1 },
    { solver: "SCIP", metric: "x", wins: 2, total: 3 },
  ],
  "common.filters.filtersActive": [{ count: 1 }, { count: 2 }],
  "public.exactAnalysis.units": [{ count: 1 }, { count: 1200 }],
  "builder.list.daysAgo": [{ count: 1 }, { count: 2 }],
  "builder.list.importSuccess": [{ count: 1 }, { count: 2 }],
  "builder.toolbar.importSuccess": [{ count: 1 }, { count: 2 }],
  "builder.templates.solves": [{ count: 1 }, { count: 2 }],
  "builder.llm.formulation.subjectTo": [{ count: 1 }, { count: 2 }],
  "builder.llm.attachment.chars": [{ count: 1 }, { count: 4096 }],
  "builder.llm.attachment.estimatedTokens": [{ count: 1 }, { count: 4096 }],
  "admin.settings.settingsCount": [{ count: 1 }, { count: 2 }],
  "marketplace.hero.activations": [{ count: 1 }, { count: 2 }],
  "solve.execution.exactAnalysis.bindingSummary": [
    { binding: 1, total: 1 },
    { binding: 2, total: 3 },
  ],
  "solve.multiObjective.paretoComputed": [{ count: 1 }, { count: 2 }],
  "solve.multiObjective.importedVariables": [{ count: 1 }, { count: 2 }],
  "solve.multiObjective.importedConstraints": [{ count: 1 }, { count: 2 }],
  "solve.insights.codes.variables.at_bounds": [
    { count: 1, total: 1, share: 1 },
    { count: 2, total: 4, share: 0.5 },
  ],
  "solve.insights.codes.variables.zero_valued": [
    { count: 1, total: 1, share: 1 },
    { count: 2, total: 4, share: 0.5 },
  ],
  "solve.insights.codes.constraints.binding": [
    { count: 1, total: 1, share: 1 },
    { count: 2, total: 4, share: 0.5 },
  ],
  "triggers.runHistory.showing": [
    { start: 1, end: 1, total: 1 },
    { start: 1, end: 2, total: 2 },
  ],
  "triggers.runHistory.webhookAttempts": [{ count: 1 }, { count: 2 }],
  "author.analytics.geoCoverage": [
    { known: 1, total: 1 },
    { known: 2, total: 3 },
  ],
};

function format(locale: keyof typeof LOCALES, key: string, values: Values): string {
  const t = createTranslator({
    locale,
    messages: LOCALES[locale] as unknown as Record<string, never>,
    onError: (error) => {
      throw error;
    },
  }) as unknown as (key: string, values: Values) => string;
  return t(key, values);
}

const words = (text: string) => text.replace(/[\d.,%\s\u00a0\u202f]+/g, " ").trim();

describe.each(Object.keys(LOCALES) as (keyof typeof LOCALES)[])("counts in %s", (locale) => {
  it.each(Object.entries(COUNTED))("%s", (key, [one, many]) => {
    const singular = format(locale, key, one);
    const plural = format(locale, key, many);
    expect(singular).not.toMatch(/[{}#]/);
    expect(plural).not.toMatch(/[{}#]/);
    // German nouns such as "Zeichen" and "Knoten" do not change.
    if (locale !== "de") expect(words(singular)).not.toBe(words(plural));
  });
});

it("says it right in English and Spanish", () => {
  expect(format("en", "builder.list.daysAgo", { count: 1 })).toBe("1 day ago");
  expect(format("es", "builder.list.daysAgo", { count: 1 })).toBe("hace 1 día");
  expect(format("es", "solve.execution.exactAnalysis.bindingSummary", { binding: 1, total: 3 })).toBe(
    "1 de 3 restricciones es activa en esta solución (sin holgura).",
  );
});

describe.each(Object.keys(LOCALES) as (keyof typeof LOCALES)[])("team notifications in %s", (locale) => {
  const people = { actor: "Ana", member: "Max", workspace: "Blending", organization: "Pons" };
  it.each([
    "workspace_invited",
    "workspace_joined",
    "workspace_role_changed",
    "workspace_removed",
    "workspace_deleted",
    "ownership_received",
  ])("%s names who and what", (type) => {
    const text = format(locale, `common.notifications.types.${type}.message`, {
      ...people,
      role: "editor",
    });
    expect(text).not.toMatch(/[{}]/);
    expect(text).toContain(type === "ownership_received" ? "Pons" : "Blending");
    expect(text).not.toContain("editor,");
  });
});
