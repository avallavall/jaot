/**
 * Filter, search and sort of a list of runs (QA, 2026-09-25: with five solvers
 * nobody could find "the JAOS runs"). The backend answers 422 to any value
 * outside its lists, so these helpers must only ever produce those values.
 */
import { describe, it, expect } from "vitest";

import {
  DEFAULT_RUN_SORT,
  ariaSort,
  isNarrowed,
  nextRunSort,
  runListParams,
} from "../run-list";

describe("nextRunSort", () => {
  it("flips the direction of the column already sorted", () => {
    expect(nextRunSort(DEFAULT_RUN_SORT, "created_at")).toEqual({
      sortBy: "created_at",
      order: "asc",
    });
    expect(nextRunSort({ sortBy: "created_at", order: "asc" }, "created_at").order).toBe("desc");
  });

  it("starts another column with the largest first", () => {
    expect(nextRunSort({ sortBy: "created_at", order: "asc" }, "execution_time_ms")).toEqual({
      sortBy: "execution_time_ms",
      order: "desc",
    });
  });
});

describe("ariaSort", () => {
  it("says the direction of the sorted column only", () => {
    const sort = { sortBy: "objective_value" as const, order: "asc" as const };
    expect(ariaSort(sort, "objective_value")).toBe("ascending");
    expect(ariaSort({ ...sort, order: "desc" }, "objective_value")).toBe("descending");
    expect(ariaSort(sort, "created_at")).toBe("none");
  });
});

describe("runListParams", () => {
  it("leaves out an empty filter and a blank search", () => {
    expect(runListParams({ solver: "", search: "   ", sort: DEFAULT_RUN_SORT })).toEqual({
      sort_by: "created_at",
      order: "desc",
    });
  });

  it("sends the solver, the trimmed search and the sort", () => {
    expect(
      runListParams({
        solver: "jaos",
        search: "  fleet ",
        sort: { sortBy: "objective_value", order: "asc" },
      }),
    ).toEqual({ solver: "jaos", q: "fleet", sort_by: "objective_value", order: "asc" });
  });
});

describe("isNarrowed", () => {
  it("is true for a solver or a search, and not for a sort", () => {
    expect(isNarrowed({ solver: "", search: "", sort: DEFAULT_RUN_SORT })).toBe(false);
    expect(
      isNarrowed({ solver: "", search: "", sort: { sortBy: "objective_value", order: "asc" } }),
    ).toBe(false);
    expect(isNarrowed({ solver: "cbc", search: "", sort: DEFAULT_RUN_SORT })).toBe(true);
    expect(isNarrowed({ solver: "", search: " x ", sort: DEFAULT_RUN_SORT })).toBe(true);
  });
});
