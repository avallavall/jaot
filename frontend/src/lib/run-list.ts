/**
 * Filter, search and sort of a list of runs: the executions list and a
 * trigger's run history.
 *
 * Both lists showed runs newest first and nothing else. With five solvers
 * nobody could find "the JAOS runs", or the slowest run (QA, 2026-09-25). The
 * backend accepts exactly these values (`app/api/v2/_run_list.py`) and answers
 * 422 to anything else.
 */

/** The columns a list of runs sorts by. `execution_time_ms` is the duration. */
export type RunSortBy = "created_at" | "execution_time_ms" | "objective_value";
export type SortOrder = "asc" | "desc";

export interface RunSort {
  sortBy: RunSortBy;
  order: SortOrder;
}

/** Newest first: the order both lists always had. */
export const DEFAULT_RUN_SORT: RunSort = { sortBy: "created_at", order: "desc" };

/**
 * The sort after a click on a column header.
 *
 * The same column flips its direction. Another column starts descending:
 * newest, slowest or largest first, which is what someone clicking it looks for.
 */
export function nextRunSort(current: RunSort, column: RunSortBy): RunSort {
  if (current.sortBy === column) {
    return { sortBy: column, order: current.order === "desc" ? "asc" : "desc" };
  }
  return { sortBy: column, order: "desc" };
}

/** What the header of a sortable column tells assistive technology. */
export function ariaSort(current: RunSort, column: RunSortBy): "ascending" | "descending" | "none" {
  if (current.sortBy !== column) return "none";
  return current.order === "asc" ? "ascending" : "descending";
}

export interface RunListOptions {
  /** A solver key ("jaos"), or "" for every solver. */
  solver: string;
  /** Free text. Blank means no search. */
  search: string;
  sort: RunSort;
}

/**
 * The query parameters for these options. An empty filter or a blank search is
 * left out, so the request reads exactly like the unfiltered one.
 */
export function runListParams(options: RunListOptions): {
  solver?: string;
  q?: string;
  sort_by: RunSortBy;
  order: SortOrder;
} {
  const q = options.search.trim();
  return {
    ...(options.solver ? { solver: options.solver } : {}),
    ...(q ? { q } : {}),
    sort_by: options.sort.sortBy,
    order: options.sort.order,
  };
}

/** Whether any option narrows the list, so an empty page means "no match". */
export function isNarrowed(options: RunListOptions): boolean {
  return Boolean(options.solver) || options.search.trim() !== "";
}
