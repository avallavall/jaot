/**
 * The verification page also confirms a new address asked for on My Profile
 * (UX plan 2026-09-25, item 1), and says which of the two happened.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";

const { verifyEmail } = vi.hoisted(() => ({ verifyEmail: vi.fn() }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("token=a.b.c"),
}));

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, api: { verifyEmail: (...a: unknown[]) => verifyEmail(...a) } };
});

import { VerifyEmailHandler } from "../VerifyEmailHandler";

describe("VerifyEmailHandler", () => {
  beforeEach(() => verifyEmail.mockReset());

  it("says the address was verified", async () => {
    verifyEmail.mockResolvedValue({ success: true, message: "" });
    render(<VerifyEmailHandler />);

    expect(await screen.findByText("auth.verifyEmail.defaultSuccess")).toBeInTheDocument();
  });

  it("says the account moved to the new address", async () => {
    verifyEmail.mockResolvedValue({
      success: true,
      message: "",
      email_changed: true,
      email: "new@example.com",
    });
    render(<VerifyEmailHandler />);

    expect(await screen.findByText("auth.verifyEmail.emailChanged")).toBeInTheDocument();
    expect(verifyEmail).toHaveBeenCalledWith("a.b.c");
  });
});
