import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import React from "react";

import type { ComparisonBatchDetail } from "@/lib/types";
import { MatrixTable } from "../MatrixTable";

/**
 * The matrix printed the API's solver keys in capitals ("HIGHS") where every
 * other page prints the brand name ("HiGHS"). The header row is also styled in
 * capitals, so the solver cells opt out of that style.
 */
describe("the solver matrix's column headers", () => {
  it("print the brand names, not the keys in capitals", () => {
    const batch = {
      batch_id: "cmb_1",
      status: "completed",
      solver_names: ["scip", "highs", "jaos"],
      rows: [],
    } as unknown as ComparisonBatchDetail;

    render(<MatrixTable batch={batch} metric="time" openRow={null} onOpenRow={() => {}} />);

    const headers = screen.getAllByRole("columnheader").map((th) => th.textContent);
    expect(headers).toEqual(["studio.matrix.colDataset", "SCIP", "HiGHS", "JAOS"]);
    const highs = screen.getByRole("columnheader", { name: "HiGHS" });
    expect(highs.className).toContain("normal-case");
  });
});

/**
 * A failed cell's tooltip printed the English `error_message` in every locale.
 * A refusal with a code is now said from `errors.codes`; the test stub for
 * next-intl returns the key path, so the key is what the title shows.
 */
describe("a failed cell of the solver matrix", () => {
  function batchWith(result: Record<string, unknown>): ComparisonBatchDetail {
    return {
      batch_id: "cmb_1",
      status: "completed",
      solver_names: ["cbc"],
      rows: [
        {
          comparison_id: "cmp_1",
          dataset_id: "ds_1",
          dataset_name: "north",
          status: "completed",
          problem_class: "MILP",
          variable_count: 2,
          constraint_count: 1,
          error_message: null,
          results: [
            {
              solver_name: "cbc",
              execution_id: "exe_1",
              status: "completed",
              solver_status: "error",
              unsupported_reason: null,
              objective_value: null,
              dual_bound: null,
              gap: null,
              iterations: null,
              nodes: null,
              wall_time_ms: 12,
              solver_time_seconds: null,
              ...result,
            },
          ],
        },
      ],
    } as unknown as ComparisonBatchDetail;
  }

  it("says a coded refusal in the reader's language", () => {
    render(
      <MatrixTable
        batch={batchWith({
          error_message: "CBC takes linear models only",
          error_code: "solver.linear_only",
          error_params: { solver: "CBC" },
        })}
        metric="time"
        openRow={null}
        onOpenRow={() => {}}
      />,
    );
    const cell = screen.getByTestId("studio-matrix-cell");
    expect(cell.getAttribute("title")).toBe("errors.codes.solver.linear_only");
  });

  it("keeps the English message of an error with no code", () => {
    render(
      <MatrixTable
        batch={batchWith({ error_message: "CBC crashed", error_code: null })}
        metric="time"
        openRow={null}
        onOpenRow={() => {}}
      />,
    );
    expect(screen.getByTestId("studio-matrix-cell").getAttribute("title")).toBe("CBC crashed");
  });
});
