import { useMemo } from "react";
import { useTranslations } from "next-intl";

import { MULTI_OBJECTIVE_STATUS } from "@/lib/multi-objective-run";
import { solverDisplayName } from "@/lib/solver-display";

/**
 * Format a snake_case string as Title Case.
 * "mixed_integer" → "Mixed Integer"
 */
function titleCase(value: string): string {
  return value
    .split("_")
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");
}

/**
 * Shared translation helpers for enum-like values that appear across many pages:
 * categories, execution statuses, solver verdicts and solver names.
 *
 * Uses `common.*` namespace with a consistent title-case fallback
 * when a key is missing from the locale file.
 */
export function useCommonLabels() {
  const tc = useTranslations("common");
  // The comparer's words for a solver verdict, which the execution page uses too.
  const tVerdict = useTranslations("solverCompare.status");
  const tExecutions = useTranslations("solve.executions");
  const tAuto = useTranslations("solvers.auto");

  // Memoized so callers can list these in a useMemo dependency array and still get
  // the memo they asked for — a fresh object each render would re-derive every time.
  return useMemo(
    () => ({
      categoryLabel: (category: string): string =>
        tc.has(`categories.${category}`)
          ? tc(`categories.${category}`)
          : titleCase(category),

      statusLabel: (status: string): string =>
        tc.has(`executionStatus.${status}`)
          ? tc(`executionStatus.${status}`)
          : titleCase(status),

      /**
       * A solver's verdict ("optimal", "time_limit", "pareto_front") in words.
       * Charts printed the raw codes. A code with no words yet is title-cased.
       */
      verdictLabel: (code: string): string =>
        code === MULTI_OBJECTIVE_STATUS
          ? tExecutions("paretoFront")
          : tVerdict.has(code)
            ? tVerdict(code)
            : titleCase(code),

      /**
       * The name a table prints for the solver of a run: the brand name
       * ("HiGHS", "JAOS"), "Auto" for a run that never resolved one, and
       * "Not recorded" for a run that stored no solver at all.
       */
      solverLabel: (name: string | null | undefined): string =>
        !name
          ? tc("solverNotRecorded")
          : name === "auto"
            ? tAuto("label")
            : solverDisplayName(name),
    }),
    [tc, tVerdict, tExecutions, tAuto],
  );
}
