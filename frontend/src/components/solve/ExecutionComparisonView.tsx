"use client";

import { useState } from "react";
import type { ModelExecution, OptimizationResult, VariableType } from "@/lib/types";
import { OriginBadge } from "@/components/solve/OriginBadge";
import { extractVariables } from "@/lib/result-utils";
import { useLocale, useTranslations } from "next-intl";
import { useDateFormat } from "@/hooks/useDateFormat";
import { pageLocale } from "@/lib/page-locale";
import { solverDisplayName } from "@/lib/solver-display";
import { MULTI_OBJECTIVE_STATUS } from "@/lib/multi-objective-run";

interface ComparedVariable {
  name: string;
  type: VariableType;
  valueA: number | null;
  valueB: number | null;
  delta: number | null;
  changeType: "same" | "changed" | "added" | "removed";
}

interface ExecutionComparisonViewProps {
  executionA: ModelExecution;
  executionB: ModelExecution;
}

// ──────────────────────────────────────────────────────────────
// ──────────────────────────────────────────────────────────────

function formatValue(v: number | null): string {
  if (v === null) return "—";
  return v.toLocaleString(pageLocale(), { maximumFractionDigits: 4 });
}

function formatDelta(delta: number | null): string {
  if (delta === null) return "";
  const sign = delta >= 0 ? "+" : "";
  return `${sign}${delta.toLocaleString(pageLocale(), { maximumFractionDigits: 4 })}`;
}

function formatMs(ms: number): string {
  const sign = ms >= 0 ? "+" : "";
  return `${sign}${ms.toLocaleString(pageLocale())} ms`;
}

/**
 * The objective change from run A to run B, and the colour that says whether it
 * is better. No change is neither: "+0" came out red on a maximize model,
 * because only a positive change counted as an improvement.
 */
export function formatObjDelta(
  delta: number,
  sense: string | undefined,
  scale = 1,
): { text: string; color: string } {
  if (Math.abs(delta) <= 1e-9 * Math.max(1, Math.abs(scale))) {
    return { text: (0).toLocaleString(pageLocale()), color: "text-muted-foreground" };
  }
  const sign = delta >= 0 ? "+" : "";
  const text = `${sign}${delta.toLocaleString(pageLocale(), { maximumFractionDigits: 4 })}`;
  // For minimize: negative delta = improved (green). For maximize: positive delta = improved (green).
  const isImproved =
    sense === "maximize" ? delta > 0 : sense === "minimize" ? delta < 0 : null;
  const color =
    isImproved === null
      ? "text-foreground"
      : isImproved
        ? "text-green-600 dark:text-green-400"
        : "text-red-600 dark:text-red-400";
  return { text, color };
}

/**
 * The colour of a time difference from run A to run B. The same solve run twice
 * differs by some milliseconds, and those came out red as if B were worse. It
 * takes more than a second and more than 10 % of run A to be worth a colour.
 */
export function timeDeltaColor(delta: number, baseMs: number): string {
  if (Math.abs(delta) <= 1000 || Math.abs(delta) <= 0.1 * baseMs) return "text-muted-foreground";
  return delta > 0 ? "text-red-600 dark:text-red-400" : "text-green-600 dark:text-green-400";
}

function buildComparedVariables(
  execA: ModelExecution,
  execB: ModelExecution
): ComparedVariable[] {
  const varsA = extractVariables(execA.result_data as Record<string, unknown> | undefined);
  const varsB = extractVariables(execB.result_data as Record<string, unknown> | undefined);

  const mapA = new Map(varsA.map((v) => [v.name, v]));
  const mapB = new Map(varsB.map((v) => [v.name, v]));

  // Union of all variable names, sorted alphabetically
  const allNames = Array.from(new Set([...mapA.keys(), ...mapB.keys()])).sort();

  return allNames.map((name): ComparedVariable => {
    const varA = mapA.get(name);
    const varB = mapB.get(name);
    const valueA = varA != null ? Number(varA.value) : null;
    const valueB = varB != null ? Number(varB.value) : null;
    const type = ((varA ?? varB)!.type as VariableType) ?? "continuous";

    let delta: number | null = null;
    let changeType: ComparedVariable["changeType"];

    if (varA == null) {
      changeType = "added";
    } else if (varB == null) {
      changeType = "removed";
    } else {
      delta = valueB! - valueA!;
      changeType = Math.abs(delta) < 1e-10 ? "same" : "changed";
    }

    return { name, type, valueA, valueB, delta, changeType };
  });
}

function rowBgClass(changeType: ComparedVariable["changeType"]): string {
  switch (changeType) {
    case "changed":
      return "bg-yellow-50 dark:bg-yellow-950";
    case "added":
      return "bg-green-50 dark:bg-green-950";
    case "removed":
      return "bg-red-50 dark:bg-red-950";
    default:
      return "";
  }
}

function idPrefix(id: string): string {
  return id.slice(0, 8);
}

/**
 * What model a run executed, or null when the row does not say.
 *
 * An uploaded problem carries no project, so two of those are indistinguishable
 * here — which is why "cannot tell" is a third answer and not a synonym for
 * "different". Warning on a pair we cannot identify would train people to
 * ignore the warning.
 */
function modelKeyOf(e: ModelExecution): string | null {
  if (e.model_project_id) return e.model_project_id;
  if (e.organization_model_id) return e.organization_model_id;
  if (e.source_kind && e.source_id) return `${e.source_kind}:${e.source_id}`;
  return null;
}

function modelLabelOf(e: ModelExecution): string {
  return e.model_name || modelKeyOf(e) || idPrefix(e.id);
}

/**
 * Whether the two runs are demonstrably of different models.
 *
 * The page compares any two executions it is handed, and comparing runs of two
 * DIFFERENT models produced numbers that read as findings: a shipping cost
 * against an assignment objective came out as "Objective Delta +238", and all
 * 22,650 variables of the larger model were listed as "added".
 *
 * This is a warning and not a refusal on purpose. Comparing a model against a
 * fork of it is a real thing to want — the variable names still line up, so the
 * diff is exactly what the reader is after — and those are two different models
 * by every id on the row.
 */
export function comparisonMismatch(
  a: ModelExecution,
  b: ModelExecution,
  sharedVariables: number,
): { labelA: string; labelB: string; nothingInCommon: boolean } | null {
  const keyA = modelKeyOf(a);
  const keyB = modelKeyOf(b);
  if (!keyA || !keyB || keyA === keyB) return null;
  return {
    labelA: modelLabelOf(a),
    labelB: modelLabelOf(b),
    // No variable name in common is the case where nothing below survives: not
    // one row is a comparison, and the change count is just the total.
    nothingInCommon: sharedVariables === 0,
  };
}

// ──────────────────────────────────────────────────────────────
// ──────────────────────────────────────────────────────────────

interface RunFactsProps {
  label: string;
  execution: ModelExecution;
  objective: number | null | undefined;
}

/**
 * Which solver ran, what it concluded and the objective it reached. The page
 * compared two runs without saying any of the three, so a delta of 0 between
 * an optimal run and a timed-out one looked like agreement.
 */
function RunFacts({ label, execution, objective }: RunFactsProps) {
  const t = useTranslations("solve.comparison");
  const tVerdict = useTranslations("solverCompare.status");
  const locale = useLocale();
  const result = execution.result_data as { solver_used?: string | null } | undefined;
  const solver = result?.solver_used ?? execution.solver_name;
  const status = execution.solver_status;
  const statusText =
    status === MULTI_OBJECTIVE_STATUS
      ? t("paretoFront")
      : status
        ? tVerdict.has(status)
          ? tVerdict(status)
          : status
        : "—";
  return (
    <div data-testid="comparison-run-facts">
      <div className="text-xs text-muted-foreground mb-1">{label}</div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-sm">
        <dt className="text-muted-foreground">{t("solver")}</dt>
        <dd className="font-medium">{solver ? solverDisplayName(solver) : "—"}</dd>
        <dt className="text-muted-foreground">{t("status")}</dt>
        <dd className="font-medium">{statusText}</dd>
        <dt className="text-muted-foreground">{t("objective")}</dt>
        <dd className="font-medium tabular-nums">
          {objective != null
            ? objective.toLocaleString(locale, { maximumFractionDigits: 4 })
            : "—"}
        </dd>
      </dl>
    </div>
  );
}

export function ExecutionComparisonView({ executionA, executionB }: ExecutionComparisonViewProps) {
  const t = useTranslations("solve.comparison");
  const { day } = useDateFormat();
  const resultA = executionA.result_data as OptimizationResult | undefined;
  const resultB = executionB.result_data as OptimizationResult | undefined;

  const objA = executionA.objective_value ?? resultA?.objective_value;
  const objB = executionB.objective_value ?? resultB?.objective_value;
  const objDelta = objA != null && objB != null ? objB - objA : null;

  const objectiveSense =
    (executionA.input_data?.objective as { sense?: string } | undefined)?.sense ??
    (executionB.input_data?.objective as { sense?: string } | undefined)?.sense;

  // Default ON (owner ask 2026-07-16): the point of an A/B comparison is what
  // CHANGED — identical rows are noise on large models.
  const [changesOnly, setChangesOnly] = useState(true);

  const allCompared = buildComparedVariables(executionA, executionB);
  const changedCount = allCompared.filter((v) => v.changeType !== "same").length;
  const sharedVariables = allCompared.filter(
    (v) => v.changeType === "same" || v.changeType === "changed",
  ).length;
  const mismatch = comparisonMismatch(executionA, executionB, sharedVariables);
  const compared = changesOnly
    ? allCompared.filter((v) => v.changeType !== "same")
    : allCompared;

  const timeDelta =
    executionA.execution_time_ms != null && executionB.execution_time_ms != null
      ? executionB.execution_time_ms - executionA.execution_time_ms
      : null;

  const objDeltaFormatted =
    objDelta != null
      ? formatObjDelta(objDelta, objectiveSense, Math.max(Math.abs(objA ?? 0), Math.abs(objB ?? 0)))
      : null;

  return (
    <div className="space-y-6">
      {mismatch ? (
        <div
          data-testid="comparison-model-mismatch"
          className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-900/50 dark:bg-amber-950/30 dark:text-amber-200"
        >
          <p className="font-medium">
            {t("differentModels", { a: mismatch.labelA, b: mismatch.labelB })}
          </p>
          <p className="mt-1">
            {mismatch.nothingInCommon ? t("nothingInCommon") : t("differentModelsDetail")}
          </p>
        </div>
      ) : null}

      {/* ── Summary Header ── */}
      <div className="bg-card border border-border rounded-lg p-5">
        <h2 className="text-sm font-semibold text-muted-foreground uppercase tracking-wide mb-4">
          {t("summary")}
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-5 pb-5 border-b border-border">
          <RunFacts label={t("runA")} execution={executionA} objective={objA} />
          <RunFacts label={t("runB")} execution={executionB} objective={objB} />
        </div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div>
            <div className="text-xs text-muted-foreground mb-1">{t("originRunA")}</div>
            <OriginBadge
              origin={executionA.origin}
              sourceKind={executionA.source_kind ?? undefined}
              triggerName={executionA.input_data?.trigger_name as string | undefined}
            />
          </div>
          <div>
            <div className="text-xs text-muted-foreground mb-1">{t("originRunB")}</div>
            <OriginBadge
              origin={executionB.origin}
              sourceKind={executionB.source_kind ?? undefined}
              triggerName={executionB.input_data?.trigger_name as string | undefined}
            />
          </div>

          <div>
            <div className="text-xs text-muted-foreground mb-1">{t("objectiveDelta")}</div>
            {objDeltaFormatted ? (
              <div className={`text-lg font-bold ${objDeltaFormatted.color}`}>
                {objDeltaFormatted.text}
              </div>
            ) : (
              <div className="text-lg font-bold text-muted-foreground">—</div>
            )}
          </div>

          <div>
            <div className="text-xs text-muted-foreground mb-1">{t("variablesChanged")}</div>
            <div className={`text-lg font-bold ${changedCount > 0 ? "text-yellow-600 dark:text-yellow-400" : "text-muted-foreground"}`}>
              {changedCount}
            </div>
          </div>

          <div>
            <div className="text-xs text-muted-foreground mb-1">{t("timeDifference")}</div>
            {timeDelta != null ? (
              <div className={`text-lg font-bold ${timeDeltaColor(timeDelta, executionA.execution_time_ms ?? 0)}`}>
                {formatMs(timeDelta)}
              </div>
            ) : (
              <div className="text-lg font-bold text-muted-foreground">—</div>
            )}
          </div>
        </div>
      </div>

      {/* ── Split-Pane Comparison Table ── */}
      <div className="bg-card border border-border rounded-lg overflow-hidden">
        <div className="flex justify-end px-4 py-2 border-b border-border bg-muted/30">
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={changesOnly}
              onChange={(e) => setChangesOnly(e.target.checked)}
              className="accent-primary w-3.5 h-3.5"
              data-testid="comparison-changes-toggle"
            />
            <span className="text-xs text-muted-foreground whitespace-nowrap">
              {t("changesOnly", { shown: compared.length, total: allCompared.length })}
            </span>
          </label>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border bg-muted/40">
                <th className="text-left px-4 py-3 font-medium text-muted-foreground w-1/3">
                  {t("variableName")}
                </th>
                <th className="text-left px-4 py-3 font-medium text-muted-foreground">
                  {t("type")}
                </th>
                <th className="text-right px-4 py-3 font-medium text-muted-foreground">
                  <div>{t("runA")}</div>
                  <div className="text-xs font-normal text-muted-foreground/70">
                    {idPrefix(executionA.id)} · {day(executionA.created_at)}
                  </div>
                </th>
                <th className="text-right px-4 py-3 font-medium text-muted-foreground">
                  <div>{t("runB")}</div>
                  <div className="text-xs font-normal text-muted-foreground/70">
                    {idPrefix(executionB.id)} · {day(executionB.created_at)}
                  </div>
                </th>
                <th className="text-right px-4 py-3 font-medium text-muted-foreground">
                  {t("delta")}
                </th>
              </tr>
            </thead>
            <tbody>
              {compared.length === 0 ? (
                <tr>
                  <td
                    colSpan={5}
                    className="px-4 py-8 text-center text-muted-foreground text-sm"
                  >
                    {allCompared.length > 0 ? t("noChanges") : t("noVariables")}
                  </td>
                </tr>
              ) : (
                compared.map((row) => (
                  <tr
                    key={row.name}
                    className={`border-b border-border last:border-0 ${rowBgClass(row.changeType)}`}
                  >
                    <td className="px-4 py-2 font-mono text-xs font-medium">{row.name}</td>
                    <td className="px-4 py-2 text-muted-foreground capitalize">{row.type}</td>
                    <td className="px-4 py-2 text-right font-mono text-xs">
                      {formatValue(row.valueA)}
                    </td>
                    <td className="px-4 py-2 text-right font-mono text-xs">
                      {formatValue(row.valueB)}
                    </td>
                    <td className="px-4 py-2 text-right font-mono text-xs">
                      {row.delta != null && row.changeType === "changed" ? (
                        <span className="text-yellow-700 dark:text-yellow-300 font-semibold">
                          {formatDelta(row.delta)}
                        </span>
                      ) : row.changeType === "added" ? (
                        <span className="text-green-700 dark:text-green-300 text-xs">{t("added")}</span>
                      ) : row.changeType === "removed" ? (
                        <span className="text-red-700 dark:text-red-300 text-xs">{t("removed")}</span>
                      ) : (
                        <span className="text-muted-foreground">—</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* ── Legend ── */}
      <div className="flex flex-wrap gap-4 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5">
          <span className="inline-block w-3 h-3 rounded-sm bg-yellow-100 dark:bg-yellow-900 border border-yellow-300" />
          {t("legend.changed")}
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block w-3 h-3 rounded-sm bg-green-100 dark:bg-green-900 border border-green-300" />
          {t("legend.addedInB")}
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block w-3 h-3 rounded-sm bg-red-100 dark:bg-red-900 border border-red-300" />
          {t("legend.removedInA")}
        </span>
      </div>
    </div>
  );
}
