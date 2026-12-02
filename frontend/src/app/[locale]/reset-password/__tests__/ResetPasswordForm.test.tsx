/**
 * The reset-password page reads its link before it shows the form (UX plan
 * 2026-09-25, items 21 and 25).
 *
 * It showed the full form for a link cut short by an email program, and for no
 * link at all a visitor could type a new password twice before learning the
 * link was broken. It also opens the invitation an administrator's new user
 * gets, and words it as choosing a first password.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const { params, resetPassword } = vi.hoisted(() => ({
  params: { current: new URLSearchParams() },
  resetPassword: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useSearchParams: () => params.current,
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, api: { resetPassword: (...a: unknown[]) => resetPassword(...a) } };
});

import { ResetPasswordForm } from "../ResetPasswordForm";

function token(type: string, expSeconds: number): string {
  const encode = (value: unknown) =>
    btoa(JSON.stringify(value)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  return `${encode({ alg: "HS256" })}.${encode({ type, exp: expSeconds })}.c2ln`;
}

const LATER = Math.floor(Date.now() / 1000) + 3600;
const EARLIER = Math.floor(Date.now() / 1000) - 3600;

function openWith(query: string) {
  params.current = new URLSearchParams(query);
  return render(<ResetPasswordForm />);
}

describe("ResetPasswordForm", () => {
  beforeEach(() => {
    resetPassword.mockReset();
  });

  it.each([
    ["no token", ""],
    ["an empty token", "token="],
    ["a token cut short", `token=${token("reset", LATER).slice(0, 30)}`],
  ])("says the link is incomplete and offers only a new link, for %s", (_label, query) => {
    openWith(query);

    expect(screen.getByText("auth.resetPassword.incompleteTitle")).toBeInTheDocument();
    expect(screen.queryByLabelText("auth.resetPassword.passwordLabel")).toBeNull();
    const links = screen.getAllByRole("link");
    expect(links).toHaveLength(1);
    expect(links[0]).toHaveAttribute("href", "/forgot-password");
  });

  it("says an old reset link has expired", () => {
    openWith(`token=${token("reset", EARLIER)}`);

    expect(screen.getByText("auth.resetPassword.expiredTitle")).toBeInTheDocument();
    expect(screen.getByRole("link")).toHaveAttribute("href", "/forgot-password");
  });

  it("does not offer a reset link for an expired invitation", () => {
    openWith(`token=${token("invite", EARLIER)}`);

    expect(screen.getByText("auth.resetPassword.inviteExpiredTitle")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "auth.resetPassword.requestNewLink" })).toBeNull();
  });

  it("shows the form for a usable reset link", () => {
    openWith(`token=${token("reset", LATER)}`);

    expect(screen.getByLabelText("auth.resetPassword.passwordLabel")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "auth.resetPassword.submit" })).toBeInTheDocument();
  });

  it("words an invitation as choosing a first password", async () => {
    resetPassword.mockResolvedValue({ success: true, message: "" });
    const invite = token("invite", LATER);
    openWith(`token=${invite}`);
    const user = userEvent.setup();

    expect(screen.getByText("auth.resetPassword.inviteSubtitle")).toBeInTheDocument();
    await user.type(screen.getByLabelText("auth.resetPassword.passwordLabel"), "First-Password-2026");
    await user.type(screen.getByLabelText("auth.resetPassword.confirmLabel"), "First-Password-2026");
    await user.click(screen.getByRole("button", { name: "auth.resetPassword.inviteSubmit" }));

    expect(resetPassword).toHaveBeenCalledWith(invite, "First-Password-2026");
    expect(await screen.findByText("auth.resetPassword.inviteSuccess")).toBeInTheDocument();
  });

  it("refuses a password of one kind of character before sending it", async () => {
    openWith(`token=${token("reset", LATER)}`);
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("auth.resetPassword.passwordLabel"), "onlylowercaseletters");
    await user.type(screen.getByLabelText("auth.resetPassword.confirmLabel"), "onlylowercaseletters");
    await user.click(screen.getByRole("button", { name: "auth.resetPassword.submit" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "auth.resetPassword.passwordTooSimple",
    );
    expect(resetPassword).not.toHaveBeenCalled();
  });
});
