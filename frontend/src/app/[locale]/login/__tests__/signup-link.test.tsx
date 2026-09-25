/**
 * The "No account? Sign up" line on the sign-in page follows the instance's
 * registration setting.
 *
 * With registration closed the link led to a form that said "Registration is
 * currently closed" (full-site browser test, 2026-09-25). The line is hidden
 * then. A failed status read keeps it, because the signup page checks again.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import React from "react";

const signupStatus = vi.fn();

vi.mock("@/lib/api", () => ({
  api: { signupStatus: () => signupStatus() },
  ApiError: class ApiError extends Error {
    status = 0;
  },
}));

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({
    login: vi.fn(),
    loginWithEmail: vi.fn(),
    isAuthenticated: false,
    isLoading: false,
    user: null,
  }),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  usePathname: () => "/login",
}));

vi.mock("@/i18n/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  Link: ({ children }: { children: React.ReactNode }) => <a>{children}</a>,
}));

import LoginPage from "../page";

describe("the sign-up line on the sign-in page", () => {
  beforeEach(() => {
    signupStatus.mockReset();
  });

  it("is hidden when registration is closed", async () => {
    signupStatus.mockResolvedValue({ enabled: false });
    render(<LoginPage />);

    await waitFor(() => {
      expect(screen.queryByText("auth.login.noAccount")).not.toBeInTheDocument();
    });
    expect(signupStatus).toHaveBeenCalledTimes(1);
  });

  it("is shown when registration is open", async () => {
    signupStatus.mockResolvedValue({ enabled: true });
    render(<LoginPage />);

    await waitFor(() => expect(signupStatus).toHaveBeenCalled());
    expect(screen.getByText("auth.login.noAccount")).toBeInTheDocument();
  });

  it("stays when the status cannot be read", async () => {
    signupStatus.mockRejectedValue(new Error("network down"));
    render(<LoginPage />);

    await waitFor(() => expect(signupStatus).toHaveBeenCalled());
    expect(screen.getByText("auth.login.noAccount")).toBeInTheDocument();
  });
});
