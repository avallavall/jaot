/**
 * The executions list names each run's solver, filters by solver, searches and
 * sorts (QA, 2026-09-25: with five solvers nobody could find "the JAOS runs").
 * next-intl is mocked suite-wide to echo `namespace.key`.
 */
import React from "react";
import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";

const { mockList } = vi.hoisted(() => ({ mockList: vi.fn() }));

vi.mock("@/lib/api", () => ({ api: { getAllExecutions: mockList } }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/i18n/navigation", () => ({
  Link: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),
  useRouter: () => ({ push: vi.fn() }),
}));

import ExecutionsPage from "../page";

const row = (id: string, solver_name: string | null) => ({
  id,
  status: "completed",
  solver_status: "optimal",
  solver_name,
  objective_value: 1,
  execution_time_ms: 10,
  created_at: "2026-09-25T10:00:00Z",
  origin: "api",
});

/** The params of the most recent list request. */
function lastParams(): Record<string, unknown> {
  return mockList.mock.calls[mockList.mock.calls.length - 1][0];
}

describe("Executions list — solver, search and sort", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockList.mockResolvedValue({
      items: [row("exe_a", "jaos"), row("exe_b", "highs"), row("exe_c", null)],
      total: 3,
    });
  });

  it("names each run's solver by its brand", async () => {
    render(<ExecutionsPage />);
    const cells = await screen.findAllByTestId("execution-solver");
    expect(cells.map((cell) => cell.textContent)).toEqual([
      "JAOS",
      "HiGHS",
      "common.solverNotRecorded",
    ]);
  });

  it("asks for the newest first by default, with no filter", async () => {
    render(<ExecutionsPage />);
    await screen.findAllByTestId("execution-solver");
    expect(lastParams()).toMatchObject({ sort_by: "created_at", order: "desc", page: 1 });
    expect(lastParams()).not.toHaveProperty("solver");
    expect(lastParams()).not.toHaveProperty("q");
  });

  it("filters by the solver picked, JAOS included", async () => {
    render(<ExecutionsPage />);
    await screen.findAllByTestId("execution-solver");

    const filter = screen.getByTestId("solver-filter");
    expect(within(filter).getByRole("option", { name: "JAOS" })).toBeInTheDocument();
    fireEvent.change(filter, { target: { value: "jaos" } });

    await waitFor(() => expect(lastParams()).toMatchObject({ solver: "jaos", page: 1 }));
  });

  it("names every filter for screen readers", async () => {
    // The status and origin filters had no accessible name; only the solver
    // one did (browser test in production, 2026-12-01).
    render(<ExecutionsPage />);
    await screen.findAllByTestId("execution-solver");

    for (const header of ["status", "origin", "solver"]) {
      expect(
        screen.getByRole("combobox", { name: `solve.executions.tableHeaders.${header}` }),
      ).toBeInTheDocument();
    }
  });

  it("searches once the typing pauses", async () => {
    render(<ExecutionsPage />);
    await screen.findAllByTestId("execution-solver");

    fireEvent.change(screen.getByTestId("executions-search"), { target: { value: "fleet" } });

    await waitFor(() => expect(lastParams()).toMatchObject({ q: "fleet", page: 1 }));
  });

  it("sorts by a column header, and flips on a second click", async () => {
    render(<ExecutionsPage />);
    await screen.findAllByTestId("execution-solver");

    fireEvent.click(screen.getByTestId("sort-execution_time_ms"));
    await waitFor(() =>
      expect(lastParams()).toMatchObject({ sort_by: "execution_time_ms", order: "desc" }),
    );
    expect(screen.getByTestId("sort-execution_time_ms").closest("th")).toHaveAttribute(
      "aria-sort",
      "descending",
    );

    fireEvent.click(screen.getByTestId("sort-execution_time_ms"));
    await waitFor(() =>
      expect(lastParams()).toMatchObject({ sort_by: "execution_time_ms", order: "asc" }),
    );
  });

  it("goes back to the first page when the filter changes", async () => {
    mockList.mockResolvedValue({
      items: [row("exe_a", "jaos")],
      total: 45,
    });
    render(<ExecutionsPage />);
    await screen.findAllByTestId("execution-solver");

    fireEvent.click(screen.getByText("solve.executions.next"));
    await waitFor(() => expect(lastParams()).toMatchObject({ page: 2 }));

    fireEvent.change(screen.getByTestId("solver-filter"), { target: { value: "cbc" } });
    await waitFor(() => expect(lastParams()).toMatchObject({ solver: "cbc", page: 1 }));
  });

  it("says nothing matched, and clears the filters on request", async () => {
    render(<ExecutionsPage />);
    await screen.findAllByTestId("execution-solver");
    mockList.mockResolvedValue({ items: [], total: 0 });

    fireEvent.change(screen.getByTestId("solver-filter"), { target: { value: "glpk" } });

    const noMatch = await screen.findByTestId("executions-no-match");
    expect(noMatch).toHaveTextContent("solve.executions.noMatches");
    // Not the first-run empty state, which says there are no executions at all.
    expect(screen.queryByText("solve.executions.noExecutions")).toBeNull();

    fireEvent.click(within(noMatch).getByText("solve.executions.clearFilters"));
    await waitFor(() => expect(lastParams()).not.toHaveProperty("solver"));
  });
});
