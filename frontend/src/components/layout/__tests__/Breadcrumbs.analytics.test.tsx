/**
 * The solve analytics page had two titles: "Solve Analytics" on the page and
 * "Feature Analytics" in its breadcrumb, because the crumb was chosen by the
 * last word of the path and the admin's feature page ends in the same word.
 * The crumb now takes the page's own title (QA, 2026-09-25).
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";

const pathname = { current: "/solve/analytics" };

vi.mock("next/navigation", () => ({
  usePathname: () => pathname.current,
}));

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({ activeWorkspaceId: null, activeWorkspaceName: null }),
}));

import { Breadcrumbs } from "../Breadcrumbs";

describe("the analytics breadcrumbs", () => {
  beforeEach(() => {
    pathname.current = "/solve/analytics";
  });

  it("name the solve analytics page by its own title", () => {
    render(<Breadcrumbs />);

    expect(screen.getByText("common.breadcrumbs.solveAnalytics")).toBeInTheDocument();
    expect(screen.queryByText("common.breadcrumbs.analytics")).toBeNull();
  });

  it("keep the admin feature analytics label for the admin page", () => {
    pathname.current = "/admin/marketplace/analytics";
    render(<Breadcrumbs />);

    expect(screen.getByText("common.breadcrumbs.analytics")).toBeInTheDocument();
    expect(screen.queryByText("common.breadcrumbs.solveAnalytics")).toBeNull();
  });
});
