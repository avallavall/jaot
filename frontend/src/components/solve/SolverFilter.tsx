"use client";

import { SOLVER_DISPLAY_NAMES } from "@/lib/solver-display";

interface SolverFilterProps {
  /** A solver key, or "" for every solver. */
  value: string;
  onChange: (solver: string) => void;
  /** The option that clears the filter, e.g. "All solvers". */
  allLabel: string;
  /** What the control is, for assistive technology. */
  ariaLabel: string;
  className?: string;
}

/**
 * Narrows a list of runs to one solver. Every solver JAOT ships is offered by
 * its brand name, JAOS included.
 */
export function SolverFilter({ value, onChange, allLabel, ariaLabel, className }: SolverFilterProps) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      aria-label={ariaLabel}
      data-testid="solver-filter"
      className={className ?? "px-3 py-2 rounded-md border bg-background text-sm"}
    >
      <option value="">{allLabel}</option>
      {Object.entries(SOLVER_DISPLAY_NAMES).map(([key, brand]) => (
        <option key={key} value={key}>
          {brand}
        </option>
      ))}
    </select>
  );
}
