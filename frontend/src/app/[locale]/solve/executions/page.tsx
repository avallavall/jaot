"use client";

import { useState, useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import { api, ExecutionSummary } from "@/lib/api";
import { translateApiError } from "@/lib/errors";
import { Database, Play, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useLocale, useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { useCommonLabels } from "@/hooks/useCommonLabels";
import { useDebounce } from "@/hooks/useDebounce";
import { OriginBadge } from "@/components/solve/OriginBadge";
import { SolverFilter } from "@/components/solve/SolverFilter";
import { SortableHeader } from "@/components/solve/SortableHeader";
import { ORIGIN_KEYS, executionOriginHref } from "@/lib/execution-origin";
import { EmptyState } from "@/components/guidance/EmptyState";
import { useDateFormat } from "@/hooks/useDateFormat";
import { MULTI_OBJECTIVE_STATUS } from "@/lib/multi-objective-run";
import { completedWithoutPlan } from "@/lib/execution-outcome";
import {
  DEFAULT_RUN_SORT,
  isNarrowed,
  nextRunSort,
  runListParams,
  type RunSort,
  type RunSortBy,
} from "@/lib/run-list";

// The filter goes to `?origin=`, which the backend matches against the origin
// column — so `model_project` is left out: it is a source_kind, and offering it
// here would be a filter that always returns nothing.
const ORIGIN_FILTER_KEYS = ORIGIN_KEYS.filter((key) => key !== "model_project");

// Every status the backend can store (app/models/optimization_model.py:ExecutionStatus).
// Kept whole so a status the table can paint is also a status the filter can reach —
// "cancelled" and "timeout" were both showing up in rows with no way to filter for them.
const STATUS_FILTER_KEYS = [
  "completed",
  "failed",
  "running",
  "pending",
  "cancelled",
  "timeout",
] as const;

export default function ExecutionsPage() {
  const locale = useLocale();
  const t = useTranslations("solve.executions");
  const tError = useTranslations("errors.codes");
  const { dayTime } = useDateFormat();
  const tOrigin = useTranslations("solve.origin");
  const { statusLabel, solverLabel } = useCommonLabels();
  const router = useRouter();
  const [executions, setExecutions] = useState<ExecutionSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [originFilter, setOriginFilter] = useState<string>("");
  // With five solvers nobody could find "the JAOS runs": no solver column, no
  // solver filter, no search and one fixed order (QA, 2026-09-25).
  const [solverFilter, setSolverFilter] = useState<string>("");
  const [search, setSearch] = useState("");
  // The request waits for the typing to pause instead of firing per key.
  const debouncedSearch = useDebounce(search, 300);
  const [sort, setSort] = useState<RunSort>(DEFAULT_RUN_SORT);
  const listOptions = { solver: solverFilter, search: debouncedSearch, sort };
  const narrowed = Boolean(statusFilter || originFilter) || isNarrowed(listOptions);
  // The comparison view is a finished screen that nothing linked to: the only way
  // in was typing two execution ids into a free-text box on the analytics page.
  // Pick two rows here instead (owner, 2026-08-02: surface it, do not delete it).
  const [selected, setSelected] = useState<string[]>([]);

  // The comparison view takes exactly two (`?a=&b=`), so selecting a third drops
  // the oldest pick rather than silently refusing the click.
  const toggleSelected = (id: string) =>
    setSelected((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id].slice(-2),
    );

  const pageSize = 20;

  // A new search starts again from the first page: page 4 of the old results
  // may not exist in the new ones. The page change then triggers the load.
  const lastSearch = useRef(debouncedSearch);
  // Only the newest request may fill the table. A slow answer to an older
  // search must not replace the answer to the current one.
  const latestRequest = useRef(0);

  useEffect(() => {
    if (lastSearch.current !== debouncedSearch) {
      lastSearch.current = debouncedSearch;
      if (page !== 1) {
        setPage(1);
        return;
      }
    }
    loadExecutions();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, statusFilter, originFilter, solverFilter, debouncedSearch, sort]);

  const changeSort = (column: RunSortBy) => {
    setSort((current) => nextRunSort(current, column));
    setPage(1);
  };

  const clearFilters = () => {
    setStatusFilter("");
    setOriginFilter("");
    setSolverFilter("");
    setSearch("");
    setPage(1);
  };

  const loadExecutions = async () => {
    setLoading(true);
    setError(null);
    const request = ++latestRequest.current;
    try {
      const result = await api.getAllExecutions({
        status: statusFilter || undefined,
        origin: originFilter || undefined,
        ...runListParams(listOptions),
        page,
        page_size: pageSize,
      });
      if (request !== latestRequest.current) return;
      setExecutions(result.items);
      setTotal(result.total);
    } catch (err) {
      if (request !== latestRequest.current) return;
      // The API's own words are English and sometimes not a sentence: a 401
      // printed the bare lower-case word "unauthorized" between the filter row
      // and the table, on a page in any of the five languages. Render the code
      // the refusal names, and the translated fallback when it names none.
      setError(translateApiError(err, tError, t("failedToLoad")));
    } finally {
      if (request === latestRequest.current) setLoading(false);
    }
  };

  const totalPages = Math.ceil(total / pageSize);

  const getStatusColor = (status: string) => {
    switch (status) {
      case "completed":
        return "bg-green-100 text-green-800";
      case "failed":
        return "bg-red-100 text-red-800";
      case "running":
        return "bg-blue-100 text-blue-800";
      case "pending":
        return "bg-yellow-100 text-yellow-800";
      case "neutral":
      default:
        return "bg-gray-100 text-gray-800";
    }
  };

  return (
    <div className="container mx-auto px-4 py-8">
      <div className="mb-8">
        <h1 className="text-3xl font-bold text-foreground mb-2">{t("title")}</h1>
        <p className="text-muted-foreground">
          {t("subtitle")}
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-4 mb-6">
        <div className="relative">
          <Search
            className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={t("searchPlaceholder")}
            aria-label={t("searchLabel")}
            maxLength={100}
            data-testid="executions-search"
            className="w-72 max-w-full rounded-md border bg-background py-2 pl-8 pr-3 text-sm"
          />
        </div>

        <select
          value={statusFilter}
          onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
          aria-label={t("tableHeaders.status")}
          className="px-3 py-2 rounded-md border bg-background text-sm"
        >
          <option value="">{t("allStatus")}</option>
          {STATUS_FILTER_KEYS.map((status) => (
            <option key={status} value={status}>
              {statusLabel(status)}
            </option>
          ))}
        </select>

        <select
          value={originFilter}
          onChange={(e) => { setOriginFilter(e.target.value); setPage(1); }}
          aria-label={t("tableHeaders.origin")}
          className="px-3 py-2 rounded-md border bg-background text-sm"
        >
          <option value="">{t("allOrigins")}</option>
          {ORIGIN_FILTER_KEYS.map((key) => (
            <option key={key} value={key}>
              {tOrigin(key)}
            </option>
          ))}
        </select>

        <SolverFilter
          value={solverFilter}
          onChange={(solver) => {
            setSolverFilter(solver);
            setPage(1);
          }}
          allLabel={t("allSolvers")}
          ariaLabel={t("tableHeaders.solver")}
        />

        <span className="text-sm text-muted-foreground">
          {t("totalExecutions", { count: total })}
        </span>
      </div>

      {error && (
        <div className="mb-6 p-4 bg-destructive/10 text-destructive rounded-lg">
          {error}
        </div>
      )}

      {loading && (
        <div className="flex justify-center py-12">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
        </div>
      )}

      {!loading && selected.length > 0 && (
        <div className="mb-3 flex items-center gap-3 rounded-md bg-muted/40 px-3 py-2 text-sm">
          <span className="text-muted-foreground">
            {t("selectedCount", { count: selected.length })}
          </span>
          <div className="ml-auto flex items-center gap-2">
            <Button variant="ghost" size="sm" onClick={() => setSelected([])}>
              {t("clearSelection")}
            </Button>
            <Button
              size="sm"
              disabled={selected.length !== 2}
              title={selected.length !== 2 ? t("selectTwoHint") : undefined}
              data-testid="executions-compare"
              onClick={() =>
                router.push(
                  `/solve/executions/compare?a=${selected[0]}&b=${selected[1]}`,
                )
              }
            >
              {t("compareSelected")}
            </Button>
          </div>
        </div>
      )}

      {!loading && (
        <div className="bg-card border rounded-lg overflow-hidden">
          <table className="w-full">
            <thead className="bg-muted/50">
              <tr>
                <th className="w-10 px-4 py-3" aria-label={t("selectToCompare")} />
                <th className="text-left px-4 py-3 text-sm font-medium">{t("tableHeaders.status")}</th>
                <th className="text-left px-4 py-3 text-sm font-medium">{t("tableHeaders.origin")}</th>
                <th className="text-left px-4 py-3 text-sm font-medium">{t("tableHeaders.model")}</th>
                <th className="text-left px-4 py-3 text-sm font-medium">{t("tableHeaders.solver")}</th>
                <SortableHeader
                  column="objective_value"
                  label={t("tableHeaders.result")}
                  sort={sort}
                  onSort={changeSort}
                  className="px-4 py-3 text-sm font-medium"
                />
                <SortableHeader
                  column="execution_time_ms"
                  label={t("tableHeaders.time")}
                  sort={sort}
                  onSort={changeSort}
                  align="right"
                  className="px-4 py-3 text-sm font-medium"
                />
                <SortableHeader
                  column="created_at"
                  label={t("tableHeaders.date")}
                  sort={sort}
                  onSort={changeSort}
                  align="right"
                  className="px-4 py-3 text-sm font-medium"
                />
                <th className="text-right px-4 py-3 text-sm font-medium">{t("tableHeaders.actions")}</th>
              </tr>
            </thead>
            <tbody>
              {executions.map((exec) => (
                <tr key={exec.id} className="border-t hover:bg-muted/30">
                  <td className="px-4 py-3">
                    <input
                      type="checkbox"
                      checked={selected.includes(exec.id)}
                      onChange={() => toggleSelected(exec.id)}
                      aria-label={t("selectRow", { id: exec.id })}
                      data-testid="execution-select"
                      className="h-4 w-4 accent-primary"
                    />
                  </td>
                  <td className="px-4 py-3">
                    {/* The job's state. "Completed" with no plan is not painted
                        as a success (see completedWithoutPlan). */}
                    <span
                      data-testid="execution-status-badge"
                      className={`px-2 py-1 rounded-full text-xs font-medium ${
                        completedWithoutPlan(exec)
                          ? getStatusColor("neutral")
                          : getStatusColor(exec.status)
                      }`}
                    >
                      {statusLabel(exec.status)}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <OriginBadge
                      origin={exec.origin}
                      sourceKind={exec.source_kind ?? undefined}
                      triggerName={exec.trigger_name ?? undefined}
                    />
                  </td>
                  <td className="px-4 py-3">
                    {(() => {
                      const href =
                        executionOriginHref(exec.origin, exec.source_id, exec.source_kind) ??
                        (exec.organization_model_id
                          ? `/solve/${exec.organization_model_id}`
                          : null);
                      // "External" was printed for every run with no saved model,
                      // Custom Solve included. That is all the row knows, so it
                      // says that; the origin badge beside it says where it came from.
                      // A multi-objective run says what kind of run it was.
                      const isFront = exec.solver_status === MULTI_OBJECTIVE_STATUS;
                      const label =
                        exec.model_name ??
                        (href
                          ? t("openSource")
                          : isFront
                            ? t("multiObjectiveRun")
                            : t("noSavedModel"));
                      const content = (
                        <>
                          <span className="text-sm">{label}</span>
                          {exec.model_author && (
                            <span className="text-xs text-muted-foreground">
                              {" · "}
                              {exec.model_author}
                            </span>
                          )}
                        </>
                      );
                      return href ? (
                        <Link href={href} className="text-primary hover:underline">
                          {content}
                        </Link>
                      ) : (
                        <span className="text-muted-foreground">{content}</span>
                      );
                    })()}
                    {/* §8/S1: which dataset (scenario) the run was compiled against. */}
                    {exec.dataset_name && (
                      <span
                        data-testid="execution-dataset-badge"
                        title={t("datasetBadge")}
                        className="ml-2 inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-xs text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200"
                      >
                        <Database className="h-3 w-3" />
                        {exec.dataset_name}
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-sm" data-testid="execution-solver">
                    {solverLabel(exec.solver_name)}
                  </td>
                  <td className="px-4 py-3 text-sm">
                    {exec.status === "completed" && exec.objective_value != null ? (
                      // In the page's language: a Spanish page printed "6412.00".
                      <span className="font-mono tabular-nums" data-testid="execution-objective">
                        {exec.objective_value.toLocaleString(locale, {
                          minimumFractionDigits: 2,
                          maximumFractionDigits: 2,
                        })}
                      </span>
                    ) : exec.status === "completed" &&
                      exec.solver_status === MULTI_OBJECTIVE_STATUS ? (
                      <span data-testid="execution-result-front">{t("paretoFront")}</span>
                    ) : exec.error_message ? (
                      <span className="text-destructive text-xs truncate max-w-[200px] block">
                        {exec.error_message}
                      </span>
                    ) : (
                      <span className="text-muted-foreground">-</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right text-sm text-muted-foreground">
                    {exec.execution_time_ms
                      ? t("milliseconds", { ms: exec.execution_time_ms.toLocaleString(locale) })
                      : "-"}
                  </td>
                  <td className="px-4 py-3 text-right text-sm text-muted-foreground">
                    {dayTime(exec.created_at)}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => router.push(`/solve/executions/${exec.id}`)}
                    >
                      {t("view")}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          {executions.length === 0 && narrowed && (
            // An empty result of a filter or a search is not "no executions yet".
            <div className="py-10 text-center" data-testid="executions-no-match">
              <p className="text-sm text-muted-foreground">{t("noMatches")}</p>
              <Button variant="outline" size="sm" className="mt-3" onClick={clearFilters}>
                {t("clearFilters")}
              </Button>
            </div>
          )}

          {executions.length === 0 && !narrowed && (
            <div className="py-6">
              <EmptyState
                icon={<Play className="h-12 w-12" />}
                title={t("noExecutions")}
                description={t("noExecutionsDescription")}
                expertDescription={t("noExecutionsExpert")}
                actionLabel={t("goToModels")}
                actionHref="/solve"
              />
            </div>
          )}
        </div>
      )}

      {totalPages > 1 && (
        <div className="flex justify-center gap-2 mt-6">
          <Button
            variant="outline"
            disabled={page === 1}
            onClick={() => setPage(page - 1)}
          >
            {t("previous")}
          </Button>
          <span className="px-4 py-2 text-sm">
            {t("pageOf", { page, totalPages })}
          </span>
          <Button
            variant="outline"
            disabled={page === totalPages}
            onClick={() => setPage(page + 1)}
          >
            {t("next")}
          </Button>
        </div>
      )}
    </div>
  );
}
