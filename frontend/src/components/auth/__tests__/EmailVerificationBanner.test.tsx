/**
 * The "verify your email" banner can send the email again (UX plan 2026-09-25,
 * item 2). A lost email used to leave the account unverified for good.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ApiError } from "@/lib/api";

const { resendVerification, updateUser, auth, toastSuccess } = vi.hoisted(() => ({
  resendVerification: vi.fn(),
  updateUser: vi.fn(),
  toastSuccess: vi.fn(),
  auth: {
    current: {
      isAuthenticated: true,
      user: { email: "ada@example.com", email_verified: false as boolean | undefined },
    },
  },
}));

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, api: { resendVerification: () => resendVerification() } };
});

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({ ...auth.current, updateUser }),
}));

vi.mock("sonner", () => ({ toast: { success: toastSuccess, error: vi.fn() } }));

import { EmailVerificationBanner } from "../EmailVerificationBanner";

describe("EmailVerificationBanner", () => {
  beforeEach(() => {
    auth.current = {
      isAuthenticated: true,
      user: { email: "ada@example.com", email_verified: false },
    };
    resendVerification.mockReset();
  });

  it("is not shown to a verified user", () => {
    auth.current.user.email_verified = true;
    const { container } = render(<EmailVerificationBanner />);
    expect(container).toBeEmptyDOMElement();
  });

  it("sends the email again and says where it went", async () => {
    resendVerification.mockResolvedValue({ success: true, sent: true, message: "" });
    render(<EmailVerificationBanner />);

    await userEvent.click(screen.getByRole("button", { name: "auth.emailBanner.resend" }));

    expect(resendVerification).toHaveBeenCalledTimes(1);
    expect(await screen.findByText("auth.emailBanner.sent")).toBeInTheDocument();
  });

  it("hides itself when the address turns out to be verified already", async () => {
    resendVerification.mockResolvedValue({
      success: true,
      sent: false,
      already_verified: true,
      message: "",
    });
    render(<EmailVerificationBanner />);

    await userEvent.click(screen.getByRole("button", { name: "auth.emailBanner.resend" }));

    expect(updateUser).toHaveBeenCalledWith({ email_verified: true });
    expect(toastSuccess).toHaveBeenCalledWith("auth.emailBanner.alreadyVerified");
  });

  it("says why a refused request was refused", async () => {
    resendVerification.mockRejectedValue(
      new ApiError(429, "Too many", undefined, "auth.too_many_emails", { minutes: 40 }),
    );
    render(<EmailVerificationBanner />);

    await userEvent.click(screen.getByRole("button", { name: "auth.emailBanner.resend" }));

    expect(await screen.findByText("errors.codes.auth.too_many_emails")).toBeInTheDocument();
  });

  it("says so when the mail server refused the email", async () => {
    resendVerification.mockResolvedValue({ success: true, sent: false, message: "" });
    render(<EmailVerificationBanner />);

    await userEvent.click(screen.getByRole("button", { name: "auth.emailBanner.resend" }));

    expect(await screen.findByText("auth.emailBanner.sendFailed")).toBeInTheDocument();
  });
});
