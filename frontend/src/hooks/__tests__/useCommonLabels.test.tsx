/**
 * The words tables and charts print for a run's verdict and solver.
 *
 * The solve analytics chart printed raw verdict codes ("time_limit",
 * "pareto_front") and never named a solver by its brand (QA, 2026-09-25).
 * next-intl is mocked suite-wide to echo `namespace.key`, so the assertions
 * name the key a label comes from.
 */
import { describe, it, expect } from "vitest";
import { renderHook } from "@testing-library/react";

import { useCommonLabels } from "../useCommonLabels";

describe("verdictLabel", () => {
  it("says a solver verdict in the comparer's words", () => {
    const { result } = renderHook(() => useCommonLabels());
    expect(result.current.verdictLabel("time_limit")).toBe("solverCompare.status.time_limit");
    expect(result.current.verdictLabel("optimal")).toBe("solverCompare.status.optimal");
  });

  it("says a multi-objective run's verdict as a Pareto front", () => {
    const { result } = renderHook(() => useCommonLabels());
    expect(result.current.verdictLabel("pareto_front")).toBe("solve.executions.paretoFront");
  });
});

describe("solverLabel", () => {
  it("prints the brand name of a solver", () => {
    const { result } = renderHook(() => useCommonLabels());
    expect(result.current.solverLabel("jaos")).toBe("JAOS");
    expect(result.current.solverLabel("highs")).toBe("HiGHS");
  });

  it("says Auto for a run that never resolved its solver", () => {
    const { result } = renderHook(() => useCommonLabels());
    expect(result.current.solverLabel("auto")).toBe("solvers.auto.label");
  });

  it("says a run recorded no solver instead of printing nothing", () => {
    const { result } = renderHook(() => useCommonLabels());
    expect(result.current.solverLabel(null)).toBe("common.solverNotRecorded");
    expect(result.current.solverLabel(undefined)).toBe("common.solverNotRecorded");
    expect(result.current.solverLabel("")).toBe("common.solverNotRecorded");
  });
});
