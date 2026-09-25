"use client";

import { useLocale, useTranslations } from "next-intl";

import type { SolverBreakdown } from "@/lib/types";

/** A duration in milliseconds, as the analytics page prints it. */
export function formatMs(ms: number | null): string {
  if (ms == null) return "-";
  if (ms < 1000) return `${Math.round(ms)}ms`;
  return `${(ms / 1000).toFixed(2)}s`;
}

/** A 0-1 rate as a percentage with one decimal. */
export function formatPct(rate: number): string {
  return `${(rate * 100).toFixed(1)}%`;
}

/**
 * Below this many runs a success rate is shown as a plain ratio. A one-decimal
 * percentage over a handful of runs reads as statistics it is not.
 */
export const RATIO_BELOW_RUNS = 20;

interface SolverBreakdownTableProps {
  entries: SolverBreakdown[];
  /** `useCommonLabels().solverLabel`: brand name, "Auto" or "Not recorded". */
  solverLabel: (name: string | null | undefined) => string;
  noDataLabel: string;
}

/**
 * The solve analytics, one row per solver, most runs first.
 *
 * With five solvers the page's totals could not say which solver failed or
 * which one was slow, and JAOS was named nowhere on it (QA, 2026-09-25).
 */
export function SolverBreakdownTable({ entries, solverLabel, noDataLabel }: SolverBreakdownTableProps) {
  const t = useTranslations("solve.analytics");
  const locale = useLocale();

  return (
    <div className="bg-card border border-border rounded-lg p-4">
      <h3 className="font-semibold">{t("bySolver")}</h3>
      <p className="text-sm text-muted-foreground mb-4">{t("bySolverDescription")}</p>
      {entries.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="analytics-by-solver">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left p-2 text-muted-foreground font-medium">{t("solver")}</th>
                <th className="text-right p-2 text-muted-foreground font-medium">{t("runs")}</th>
                <th className="text-right p-2 text-muted-foreground font-medium">{t("completed")}</th>
                <th className="text-right p-2 text-muted-foreground font-medium">{t("failed")}</th>
                <th className="text-right p-2 text-muted-foreground font-medium">{t("successRate")}</th>
                <th className="text-right p-2 text-muted-foreground font-medium">{t("avgSolveTime")}</th>
                <th className="text-right p-2 text-muted-foreground font-medium">
                  {t("medianSolveTime")}
                </th>
              </tr>
            </thead>
            <tbody>
              {entries.map((entry) => (
                <tr
                  key={entry.solver ?? "none"}
                  className="border-b border-border/50"
                  data-testid="analytics-solver-row"
                >
                  <td className="p-2 font-medium">{solverLabel(entry.solver)}</td>
                  <td className="p-2 text-right tabular-nums">
                    {entry.executions.toLocaleString(locale)}
                  </td>
                  <td className="p-2 text-right tabular-nums">
                    {entry.completed.toLocaleString(locale)}
                  </td>
                  <td className="p-2 text-right tabular-nums">{entry.failed.toLocaleString(locale)}</td>
                  <td className="p-2 text-right tabular-nums">
                    {entry.executions < RATIO_BELOW_RUNS
                      ? `${entry.completed}/${entry.executions}`
                      : formatPct(entry.success_rate)}
                  </td>
                  <td className="p-2 text-right tabular-nums">{formatMs(entry.avg_solve_time_ms)}</td>
                  <td className="p-2 text-right tabular-nums">
                    {formatMs(entry.median_solve_time_ms)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="text-muted-foreground text-sm">{noDataLabel}</p>
      )}
    </div>
  );
}
