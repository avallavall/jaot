/**
 * The notice that "Auto" ran another solver than the one it prefers, in the
 * reader's language and with the server's sentence as the last resort.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";

import en from "../../../../messages/en.json";
import es from "../../../../messages/es.json";

vi.mock("next-intl", () => ({
  useTranslations: () => {
    const messages: Record<string, string> = es.solve.routing;
    return Object.assign(
      (key: string, values: Record<string, string>) =>
        messages[key].replace("{solver}", values.solver),
      { has: (key: string) => key in messages },
    );
  },
}));

import { RoutingWarning } from "../RoutingWarning";

describe("RoutingWarning", () => {
  it("says it in the reader's language and names the solver that ran", () => {
    render(
      <RoutingWarning
        reason="hexaly_unavailable_fallback"
        solver="scip"
        warning="Hexaly temporarily unavailable; solved with SCIP"
      />,
    );

    expect(screen.getByRole("status").textContent).toContain("lo ha resuelto SCIP");
  });

  it("shows the server's sentence for a reason it does not know", () => {
    render(<RoutingWarning reason="a_new_reason" solver="scip" warning="Something new" />);

    expect(screen.getByRole("status")).toHaveTextContent("Something new");
  });

  it("shows nothing when the server raised no warning", () => {
    const { container } = render(<RoutingWarning reason="lp_routed_to_highs" solver="highs" />);

    expect(container).toBeEmptyDOMElement();
  });

  // The keys are the slugs of app/domains/solver/services/auto_router.py.
  it("has a sentence for each reason that carries a warning", () => {
    expect(Object.keys(en.solve.routing).sort()).toEqual([
      "hexaly_unavailable_fallback",
      "preferred_solver_not_installed",
    ]);
  });
});
