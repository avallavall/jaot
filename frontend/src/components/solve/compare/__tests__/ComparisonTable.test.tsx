/**
 * The comparison table is read as evidence, so these tests guard what a reader
 * would wrongly conclude if the rendering slipped: a missing row read as a zero,
 * two correct solvers read as one broken one, and timings read across machines.
 *
 * The suite's setup replaces next-intl with a stub that returns the key path, so
 * the assertions below name keys rather than English. Whether every key exists
 * in all five locales is `npm run check-i18n`'s job, not this file's.
 */
import { describe, expect, it } from "vitest";

import type { ComparisonDetail, ComparisonSolverResult } from "@/lib/types";

function row(overrides: Partial<ComparisonSolverResult>): ComparisonSolverResult {
  return {
    solver_name: "scip",
    execution_id: "exe_1",
    status: "completed",
    solver_status: "optimal",
    unsupported_reason: null,
    objective_value: 24,
    dual_bound: 24,
    gap: 0,
    iterations: 12,
    nodes: 1,
    wall_time_ms: 340,
    solver_time_seconds: 0.3,
    error_message: null,
    ...overrides,
  };
}

function comparison(overrides: Partial<ComparisonDetail> = {}): ComparisonDetail {
  return {
    id: "cmp_1",
    status: "completed",
    problem_name: "compare-me",
    batch_id: null,
    source_kind: null,
    source_id: null,
    uploaded_filename: null,
    model_project_id: null,
    model_project_version_id: null,
    dataset_id: null,
    dataset_name: null,
    settings: { time_limit_seconds: 60, gap_tolerance: 0.0001, threads: 1 },
    problem_class: "LP",
    variable_count: 2,
    constraint_count: 2,
    machine_note: "worker-7 (queue solve_compare, concurrency 1)",
    results: [row({}), row({ solver_name: "highs", wall_time_ms: 120 })],
    agreement: {
      compared_solvers: ["scip", "highs"],
      objectives_agree: true,
      solutions_identical: true,
      max_objective_delta: 0,
      alternative_optima: false,
    },
    error_message: null,
    created_at: "2026-08-14T10:00:00Z",
    started_at: "2026-08-14T10:00:01Z",
    completed_at: "2026-08-14T10:00:03Z",
    ...overrides,
  };
}

async function renderTable(detail: ComparisonDetail) {
  const { render } = await import("@testing-library/react");
  const { ComparisonTable } = await import("../ComparisonTable");

  const { container } = render(<ComparisonTable comparison={detail} />);
  const bodyRows = Array.from(container.querySelectorAll("tbody tr"));
  return {
    container,
    text: container.textContent ?? "",
    /** Rows in the order the table renders them, which is the order asked for. */
    rows: bodyRows.map((tr) => tr.textContent ?? ""),
  };
}

describe("overrunOf", () => {
  // Stopping precision differs per solver: hundredths over the limit is
  // keeping the terms, whole extra seconds of search is not. The first import
  // of the component pays for its whole dependency graph, hence the timeout.
  it("tells stopping imprecision apart from a real overrun", { timeout: 30_000 }, async () => {
    const { overrunOf } = await import("../ComparisonTable");
    const detail = comparison({
      settings: { time_limit_seconds: 10, gap_tolerance: 0.0001, threads: 1 },
    });

    expect(overrunOf(row({ solver_time_seconds: 10.004 }), detail)).toBeNull();
    expect(overrunOf(row({ solver_time_seconds: 11 }), detail)).toBeNull();
    expect(overrunOf(row({ solver_time_seconds: 14.158 }), detail)).toBeCloseTo(4.158);
    expect(overrunOf(row({ solver_time_seconds: null }), detail)).toBeNull();
  });
});

describe("ComparisonTable", () => {
  it("shows one row per solver, in the order they were asked for", async () => {
    const { rows } = await renderTable(comparison());
    expect(rows).toHaveLength(2);
    // Rows print the brand name, not the API key.
    expect(rows[0]).toContain("SCIP");
    expect(rows[1]).toContain("HiGHS");
  });

  // A solver that could not run must say so. A blank cell in a comparison is
  // read as zero, which is a wrong answer rather than a missing one.
  it("names the reason a solver could not run", async () => {
    const { rows } = await renderTable(
      comparison({
        results: [
          row({}),
          row({
            solver_name: "glpk",
            status: "failed",
            solver_status: "unsupported",
            unsupported_reason: "integer_variables",
            objective_value: null,
            gap: null,
            wall_time_ms: null,
            nodes: null,
            iterations: null,
          }),
        ],
        agreement: null,
      }),
    );

    expect(rows[1]).toContain("solverCompare.status.unsupported");
    expect(rows[1]).toContain("solverCompare.unsupportedReason.integer_variables");
    // And its empty measurements read as "no value", never as zero.
    expect(rows[1]).toContain("—");
    expect(rows[1]).not.toContain("0%");
  });

  // Same objective, different variables: both solvers are right. Without this
  // line a reader compares two solutions and concludes one is broken.
  it("explains alternative optima instead of leaving them to be guessed", async () => {
    const { text } = await renderTable(
      comparison({
        agreement: {
          compared_solvers: ["scip", "highs"],
          objectives_agree: true,
          solutions_identical: false,
          max_objective_delta: 0,
          alternative_optima: true,
        },
      }),
    );

    expect(text).toContain("solverCompare.agreement.alternativeOptima");
    expect(text).not.toContain("solverCompare.agreement.identical");
  });

  it("flags solvers that disagree about the objective", async () => {
    const { text } = await renderTable(
      comparison({
        agreement: {
          compared_solvers: ["scip", "highs"],
          objectives_agree: false,
          solutions_identical: false,
          max_objective_delta: 4.5,
          alternative_optima: false,
        },
      }),
    );

    expect(text).toContain("solverCompare.agreement.objectivesDiffer");
  });

  it("says nothing about agreement when only one solver finished", async () => {
    const { text } = await renderTable(
      comparison({
        agreement: {
          compared_solvers: ["scip"],
          objectives_agree: null,
          solutions_identical: null,
          max_objective_delta: null,
          alternative_optima: false,
        },
      }),
    );

    expect(text).not.toContain("solverCompare.agreement.");
  });

  // The seconds mean nothing without the terms and the machine that produced
  // them, so both ride above the table rather than in a tooltip.
  it("states the shared conditions, the machine and how far they carry", async () => {
    const { text } = await renderTable(comparison());
    expect(text).toContain("solverCompare.conditions.terms");
    expect(text).toContain("worker-7");
    expect(text).toContain("solverCompare.conditions.scope");
  });

  it("marks the quickest solver that actually answered", async () => {
    const { rows } = await renderTable(comparison());
    // highs at 120 ms against scip at 340 ms.
    expect(rows[1]).toContain("solverCompare.table.fastest");
    expect(rows[0]).not.toContain("solverCompare.table.fastest");
  });

  // "13 s" next to "0,1 s" is two numbers; "130×" is the answer the reader was
  // going to work out anyway.
  it("says how much slower each solver was than the quickest", async () => {
    const { rows } = await renderTable(
      comparison({
        results: [
          row({ wall_time_ms: 1000 }),
          row({ solver_name: "highs", wall_time_ms: 100 }),
        ],
      }),
    );
    expect(rows[0]).toContain("10×");
    // The quickest is not labelled "1×" — it is the baseline.
    expect(rows[1]).not.toContain("×");
  });

  it("names the problem and its size above the numbers", async () => {
    const { text } = await renderTable(comparison());
    expect(text).toContain("solverCompare.conditions.problem");
  });

  it("shows the best bound next to the objective", async () => {
    const { rows } = await renderTable(
      comparison({
        results: [
          row({ objective_value: 100, dual_bound: 120, gap: 0.2 }),
          row({ solver_name: "highs", objective_value: 100, dual_bound: null, gap: null }),
        ],
        agreement: null,
      }),
    );
    expect(rows[0]).toContain("120");
    // A solver that proved no bound shows nothing, not a zero.
    expect(rows[1]).toContain("—");
  });

  it("does not crown a fastest when only one solver answered", async () => {
    const { text } = await renderTable(
      comparison({
        results: [
          row({}),
          row({
            solver_name: "highs",
            status: "failed",
            solver_status: "unsupported",
            unsupported_reason: "not_available",
            wall_time_ms: null,
          }),
        ],
        agreement: null,
      }),
    );
    expect(text).not.toContain("solverCompare.table.fastest");
  });

  it("renders a queued row as pending rather than as a zero", async () => {
    const { rows } = await renderTable(
      comparison({
        status: "running",
        results: [
          row({}),
          row({
            solver_name: "highs",
            status: "pending",
            solver_status: null,
            objective_value: null,
            gap: null,
            wall_time_ms: null,
            nodes: null,
            iterations: null,
          }),
        ],
        agreement: null,
      }),
    );

    expect(rows[1]).toContain("solverCompare.status.pending");
    expect(rows[1]).toContain("—");
  });

  // The conditions notice promises identical terms. A solver that searched
  // seconds past the shared limit did not keep them, and saying nothing sells
  // its extra time as a fair loss.
  it("names a solver that searched well past the shared limit", async () => {
    const { text } = await renderTable(
      comparison({
        settings: { time_limit_seconds: 10, gap_tolerance: 0.0001, threads: 1 },
        results: [
          row({ solver_status: "time_limit", wall_time_ms: 10003, solver_time_seconds: 10.004 }),
          row({
            solver_name: "cbc",
            solver_status: "time_limit",
            wall_time_ms: 14158,
            solver_time_seconds: 14.158,
          }),
        ],
        agreement: null,
      }),
    );

    const mentions = text.split("solverCompare.overrun.notice").length - 1;
    expect(mentions).toBe(1);
  });

  // CONTRACT-TEST: the Search cell never exceeds the Time cell beside it
  // The notice above the table says the difference between the two is what the
  // solver spent building its model, so a Search larger than Time makes that
  // sentence read as a negative number of seconds. The real row: GLPK with
  // 3393 ms of wall time around a search it measured at 5.255 s.
  it("caps a search that came back longer than the run that contains it", async () => {
    const { rows, text } = await renderTable(
      comparison({
        results: [
          row({ solver_name: "scip", wall_time_ms: 11092, solver_time_seconds: 6.838 }),
          row({ solver_name: "glpk", wall_time_ms: 3393, solver_time_seconds: 5.25532341 }),
        ],
        agreement: null,
      }),
    );

    // The decimal separator follows whatever locale the test environment picks,
    // so match on the digits rather than on one spelling of the number.
    const glpk = rows.find((line) => line.includes("GLPK")) ?? "";
    expect(glpk).toMatch(/3[.,]39 s/);
    expect(glpk).not.toMatch(/5[.,]26 s/);
    // Capped, and said so: a corrected measurement that says nothing is worse
    // than a wrong one.
    expect(text).toContain("solverCompare.clockDisagreement.notice");
  });

  it("says nothing about the clocks when the search fits inside the run", async () => {
    const { text } = await renderTable(
      comparison({
        results: [
          row({ wall_time_ms: 1000, solver_time_seconds: 0.8 }),
          row({ solver_name: "highs", wall_time_ms: 500, solver_time_seconds: 0.4 }),
        ],
        agreement: null,
      }),
    );
    expect(text).not.toContain("solverCompare.clockDisagreement.");
  });

  it("says nothing about overruns when every solver kept the limit", async () => {
    const { text } = await renderTable(
      comparison({
        settings: { time_limit_seconds: 10, gap_tolerance: 0.0001, threads: 1 },
        results: [
          row({ solver_time_seconds: 10.004 }),
          row({ solver_name: "highs", solver_time_seconds: 9.9 }),
        ],
        agreement: null,
      }),
    );
    expect(text).not.toContain("solverCompare.overrun.");
  });

  it("shows the message of a solver that broke", async () => {
    const { rows } = await renderTable(
      comparison({
        results: [
          row({}),
          row({
            solver_name: "highs",
            status: "completed",
            solver_status: "error",
            objective_value: null,
            error_message: "HiGHS ran out of memory",
          }),
        ],
        agreement: null,
      }),
    );

    expect(rows[1]).toContain("solverCompare.status.error");
    expect(rows[1]).toContain("HiGHS ran out of memory");
  });

  // The table printed a refusal's English message in every locale, while the
  // execution page already said it from its code (QA, 2026-09-25).
  it("says a coded refusal in the reader's language, not the English message", async () => {
    const { rows } = await renderTable(
      comparison({
        results: [
          row({}),
          row({
            solver_name: "jaos",
            solver_status: "error",
            objective_value: null,
            error_message: "JAOS in JAOT takes linear models only",
            error_code: "solver.quadratic_in_objective",
            error_params: { solver: "JAOS", term: "x*x" },
          }),
        ],
        agreement: null,
      }),
    );

    expect(rows[1]).toContain("errors.codes.solver.quadratic_in_objective");
    expect(rows[1]).not.toContain("JAOS in JAOT takes linear models only");
  });

  it("says a coded refusal of an unsupported row with no reason code", async () => {
    const { rows } = await renderTable(
      comparison({
        results: [
          row({}),
          row({
            solver_name: "cbc",
            status: "completed",
            solver_status: "unsupported",
            unsupported_reason: null,
            objective_value: null,
            error_message: "CBC takes linear models only",
            error_code: "solver.linear_only",
            error_params: { solver: "CBC" },
          }),
        ],
        agreement: null,
      }),
    );

    expect(rows[1]).toContain("errors.codes.solver.linear_only");
    expect(rows[1]).not.toContain("CBC takes linear models only");
  });
});
