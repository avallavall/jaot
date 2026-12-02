/**
 * My Profile changes the password and the email address while signed in
 * (UX plan 2026-09-25, item 1). The only way to a new password used to be
 * signing out and using "Forgot password".
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ApiError } from "@/lib/api";

const { changePassword, requestEmailChange } = vi.hoisted(() => ({
  changePassword: vi.fn(),
  requestEmailChange: vi.fn(),
}));

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    api: {
      changePassword: (...a: unknown[]) => changePassword(...a),
      requestEmailChange: (...a: unknown[]) => requestEmailChange(...a),
    },
  };
});

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({ user: { email: "ada@example.com", email_verified: true } }),
}));

import { AccountSecuritySection } from "../AccountSecuritySection";

const NS = "workspace.accountSecurity";

async function fillPassword(current: string, next: string, confirm = next) {
  const user = userEvent.setup();
  const forms = screen.getAllByRole("form");
  const passwordForm = forms[0];
  const [currentInput, newInput, confirmInput] = Array.from(
    passwordForm.querySelectorAll("input"),
  );
  await user.type(currentInput, current);
  await user.type(newInput, next);
  await user.type(confirmInput, confirm);
  await user.click(screen.getByRole("button", { name: `${NS}.changePassword` }));
}

describe("AccountSecuritySection: password", () => {
  beforeEach(() => {
    changePassword.mockReset();
    requestEmailChange.mockReset();
  });

  it("changes the password and says the other sessions ended", async () => {
    changePassword.mockResolvedValue({ success: true, message: "" });
    render(<AccountSecuritySection />);

    await fillPassword("Old-Password-2026", "New-Password-2026");

    expect(changePassword).toHaveBeenCalledWith("Old-Password-2026", "New-Password-2026");
    expect(await screen.findByRole("status")).toHaveTextContent(`${NS}.passwordChanged`);
  });

  it("shows why a wrong current password was refused", async () => {
    changePassword.mockRejectedValue(
      new ApiError(403, "wrong", "wrong", "auth.wrong_current_password"),
    );
    render(<AccountSecuritySection />);

    await fillPassword("Not-It-2026-x", "New-Password-2026");

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "errors.codes.auth.wrong_current_password",
    );
  });

  it.each([
    ["the two new passwords differ", "New-Password-2026", "Other-Password-2026", "passwordsNoMatch"],
    ["the new password is short", "Short-1", "Short-1", "passwordMinLength"],
    ["the new password is one kind of character", "onlylowercaseletters", "onlylowercaseletters", "passwordTooSimple"],
  ])("refuses before sending when %s", async (_label, next, confirm, key) => {
    render(<AccountSecuritySection />);

    await fillPassword("Old-Password-2026", next, confirm);

    expect(await screen.findByRole("alert")).toHaveTextContent(`${NS}.${key}`);
    expect(changePassword).not.toHaveBeenCalled();
  });
});

describe("AccountSecuritySection: email", () => {
  beforeEach(() => {
    changePassword.mockReset();
    requestEmailChange.mockReset();
  });

  async function askForNewEmail(email: string, password: string) {
    const user = userEvent.setup();
    const emailForm = screen.getAllByRole("form")[1];
    const [emailInput, passwordInput] = Array.from(emailForm.querySelectorAll("input"));
    await user.type(emailInput, email);
    await user.type(passwordInput, password);
    await user.click(screen.getByRole("button", { name: `${NS}.changeEmail` }));
  }

  it("shows the current address", () => {
    render(<AccountSecuritySection />);
    expect(screen.getByText(`${NS}.currentEmail`)).toBeInTheDocument();
  });

  it("says a link went to the new address and nothing changed yet", async () => {
    requestEmailChange.mockResolvedValue({ success: true, sent: true, message: "" });
    render(<AccountSecuritySection />);

    await askForNewEmail("new@example.com", "Old-Password-2026");

    expect(requestEmailChange).toHaveBeenCalledWith("new@example.com", "Old-Password-2026");
    expect(await screen.findByRole("status")).toHaveTextContent(`${NS}.emailLinkSent`);
  });

  it("says so when the mail server refused the email", async () => {
    requestEmailChange.mockResolvedValue({ success: true, sent: false, message: "" });
    render(<AccountSecuritySection />);

    await askForNewEmail("new@example.com", "Old-Password-2026");

    expect(await screen.findByRole("alert")).toHaveTextContent(`${NS}.emailNotSent`);
  });

  it("shows why a taken address was refused", async () => {
    requestEmailChange.mockRejectedValue(
      new ApiError(409, "taken", "taken", "auth.email_taken", { email: "new@example.com" }),
    );
    render(<AccountSecuritySection />);

    await askForNewEmail("new@example.com", "Old-Password-2026");

    expect(await screen.findByRole("alert")).toHaveTextContent("errors.codes.auth.email_taken");
  });
});
