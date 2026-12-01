import { describe, it, expect } from "vitest";
import { createTranslator } from "use-intl/core";

import ca from "../../../../../../messages/ca.json";
import de from "../../../../../../messages/de.json";
import en from "../../../../../../messages/en.json";
import es from "../../../../../../messages/es.json";
import fr from "../../../../../../messages/fr.json";

/**
 * A search that matched one run said "1 ejecuciones en total" (browser test in
 * production, 2026-12-01). The count is a plural now, rendered here with the
 * real messages.
 */
describe("the executions list's run count", () => {
  it.each([
    ["en", en, "1 execution in total", "68 executions in total"],
    ["es", es, "1 ejecución en total", "68 ejecuciones en total"],
    ["ca", ca, "1 execució en total", "68 execucions en total"],
    ["fr", fr, "1 exécution au total", "68 exécutions au total"],
    ["de", de, "1 Ausführung gesamt", "68 Ausführungen gesamt"],
  ])("agrees with the count in %s", (locale, messages, one, many) => {
    const t = createTranslator({ locale, messages, namespace: "solve.executions" });
    expect(t("totalExecutions", { count: 1 })).toBe(one);
    expect(t("totalExecutions", { count: 68 })).toBe(many);
  });
});
