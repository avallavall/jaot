"use client";

import { useTranslations } from "next-intl";

import { solverDisplayName } from "@/lib/solver-display";

interface RoutingWarningProps {
  /** `auto_route_reason` of the run. */
  reason?: string | null;
  solver?: string | null;
  /** The server's own sentence, in English, for a reason this build does not know. */
  warning?: string | null;
}

/**
 * Says that "Auto" could not use the solver it prefers and which one ran instead.
 * Renders nothing when the server raised no warning.
 */
export function RoutingWarning({ reason, solver, warning }: RoutingWarningProps) {
  const t = useTranslations("solve.routing");
  if (!warning) return null;
  return (
    <p
      role="status"
      data-testid="routing-warning"
      className="mt-1 text-amber-700 dark:text-amber-400"
    >
      {reason && solver && t.has(reason)
        ? t(reason, { solver: solverDisplayName(solver) })
        : warning}
    </p>
  );
}
