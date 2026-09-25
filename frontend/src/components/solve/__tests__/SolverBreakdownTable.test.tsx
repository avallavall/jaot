/**
 * The solve analytics, one row per solver.
 *
 * With five solvers the page's totals could not say which solver failed or
 * which one was slow, and JAOS was named nowhere on it (QA, 2026-09-25).
 * next-intl is mocked suite-wide to echo `namespace.key`.
 */
import React from "react";
import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";

import { useCommonLabels } from "@/hooks/useCommonLabels";
import type { SolverBreakdown } from "@/lib/types";
import { SolverBreakdownTable } from "../SolverBreakdownTable";

function entry(overrides: Partial<SolverBreakdown>): SolverBreakdown {
  return {
    solver: "scip",
    executions: 2,
    completed: 1,
    failed: 1,
    success_rate: 0.5,
    avg_solve_time_ms: 250,
    median_solve_time_ms: 250,
    ...overrides,
  };
}

function Table({ entries }: { entries: SolverBreakdown[] }) {
  const { solverLabel } = useCommonLabels();
  return <SolverBreakdownTable entries={entries} solverLabel={solverLabel} noDataLabel="none" />;
}

function rowTexts(): string[] {
  return screen.getAllByTestId("analytics-solver-row").map((row) => row.textContent ?? "");
}

describe("SolverBreakdownTable", () => {
  it("names every solver by its brand, in the order the server sorted them", () => {
    render(
      <Table
        entries={[
          entry({ solver: "jaos", executions: 3 }),
          entry({ solver: "highs" }),
          entry({ solver: "auto", executions: 1 }),
          entry({ solver: null, executions: 1 }),
        ]}
      />,
    );

    const rows = rowTexts();
    expect(rows[0]).toContain("JAOS");
    expect(rows[1]).toContain("HiGHS");
    expect(rows[2]).toContain("solvers.auto.label");
    expect(rows[3]).toContain("common.solverNotRecorded");
    expect(rows.join(" ")).not.toContain("jaos");
  });

  it("shows a small sample as a ratio and a large one as a percentage", () => {
    render(
      <Table
        entries={[
          entry({ solver: "cbc", executions: 2, completed: 1, success_rate: 0.5 }),
          entry({ solver: "glpk", executions: 40, completed: 36, success_rate: 0.9 }),
        ]}
      />,
    );

    const [small, large] = rowTexts();
    expect(small).toContain("1/2");
    expect(small).not.toContain("50.0%");
    expect(large).toContain("90.0%");
  });

  it("prints the average and median solve time, and a dash when there is none", () => {
    render(
      <Table
        entries={[
          entry({ solver: "scip", avg_solve_time_ms: 1500, median_solve_time_ms: 800 }),
          entry({ solver: "highs", avg_solve_time_ms: null, median_solve_time_ms: null }),
        ]}
      />,
    );

    const [scip, highs] = rowTexts();
    expect(scip).toContain("1.50s");
    expect(scip).toContain("800ms");
    expect(highs).toContain("-");
  });

  it("says there is no data instead of drawing an empty table", () => {
    render(<Table entries={[]} />);
    expect(screen.queryByTestId("analytics-by-solver")).toBeNull();
    expect(screen.getByText("none")).toBeInTheDocument();
  });
});
