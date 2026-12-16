/**
 * The invite page, rendered.
 *
 * It had no render test at all: it unwraps `params` with React 19's `use()`, and
 * a plain `render()` leaves the Suspense fallback in the DOM for ever. Its
 * routing decision was covered where the helper lives (`lib/return-path.ts`) and
 * nothing asserted that this page calls it, or that a refusal prints one
 * sentence instead of two. `renderRoute` closes that.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderRoute, routeParams } from "@/test/route";
import { ApiError } from "@/lib/api";

const mockPush = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: vi.fn(),
    back: vi.fn(),
    forward: vi.fn(),
    refresh: vi.fn(),
    prefetch: vi.fn(),
  }),
  usePathname: () => "/join/tok_abc",
  useSearchParams: () => new URLSearchParams(),
}));

const mockAcceptInvite = vi.fn();
const mockPreviewInvite = vi.fn();
const INVITE = {
  workspace_id: "wks_1",
  workspace_name: "Blending",
  organization_name: "Pons",
  role: "editor",
  already_member: false,
};
vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    api: {
      acceptInvite: (...args: unknown[]) => mockAcceptInvite(...args),
      previewInvite: (...args: unknown[]) => mockPreviewInvite(...args),
    },
  };
});

const logout = vi.fn();
const auth = { isAuthenticated: true, isLoading: false, logout };
vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => auth,
}));

vi.mock("sonner", () => ({ toast: { info: vi.fn(), error: vi.fn(), success: vi.fn() } }));

import JoinPage from "../page";

const render = () => renderRoute(<JoinPage params={routeParams({ token: "tok_abc" })} />);

describe("JoinPage", () => {
  beforeEach(() => {
    mockPush.mockClear();
    mockAcceptInvite.mockReset();
    mockPreviewInvite.mockReset().mockResolvedValue(INVITE);
    logout.mockReset();
    auth.isAuthenticated = true;
    auth.isLoading = false;
  });

  // CONTRACT-TEST: opening the link joins nothing. It used to join at once.
  it("asks before it joins, and joins on the answer", async () => {
    mockAcceptInvite.mockResolvedValue({ role: "editor", already_member: false });
    await render();

    expect(await screen.findByText(/^auth\.join\.confirmTitle/)).toBeInTheDocument();
    expect(mockPreviewInvite).toHaveBeenCalledWith("tok_abc");
    expect(mockAcceptInvite).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("button", { name: "auth.join.joinButton" }));

    expect(mockAcceptInvite).toHaveBeenCalledWith("tok_abc");
    expect(await screen.findByText("auth.join.successTitle")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "auth.join.openWorkspace" })).toHaveAttribute(
      "href",
      "/workspace/workspaces/wks_1",
    );
  });

  it("lets a person say no", async () => {
    await render();

    expect(await screen.findByRole("link", { name: "auth.join.notNow" })).toHaveAttribute(
      "href",
      "/workspace/workspaces",
    );
    expect(mockAcceptInvite).not.toHaveBeenCalled();
  });

  it("tells a member they are one, and asks nothing", async () => {
    mockPreviewInvite.mockResolvedValue({ ...INVITE, already_member: true });
    await render();

    expect(await screen.findByText("auth.join.alreadyTitle")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "auth.join.joinButton" })).toBeNull();
    expect(mockAcceptInvite).not.toHaveBeenCalled();
  });

  it("prints why joining was refused after the question", async () => {
    mockAcceptInvite.mockRejectedValue(
      new ApiError(400, "Revoked", undefined, "invite.revoked"),
    );
    await render();
    await userEvent.click(await screen.findByRole("button", { name: "auth.join.joinButton" }));

    expect(await screen.findByTestId("join-error-message")).toHaveTextContent(
      "errors.codes.invite.revoked",
    );
  });

  // CONTRACT-TEST: an anonymous visitor comes back to the invite after signing in
  it("offers an anonymous visitor to sign in, and back to this invite", async () => {
    auth.isAuthenticated = false;
    await render();

    expect(mockAcceptInvite).not.toHaveBeenCalled();
    expect(screen.getByRole("link", { name: "auth.join.signIn" })).toHaveAttribute(
      "href",
      "/login?next=%2Fjoin%2Ftok_abc",
    );
  });

  // CONTRACT-TEST: an invited person with no account can create one that joins.
  // The page used to send everybody to /login, and signing up from there opened
  // an organization of their own, which the invite then refused.
  it("offers an anonymous visitor to create an account that carries the invite", async () => {
    auth.isAuthenticated = false;
    await render();

    expect(screen.getByRole("link", { name: "auth.join.createAccount" })).toHaveAttribute(
      "href",
      "/signup?invite=tok_abc",
    );
    expect(mockPush).not.toHaveBeenCalled();
  });

  it("tells an account of another organization how to join, and offers it", async () => {
    mockPreviewInvite.mockRejectedValue(
      new ApiError(403, "Other organization", undefined, "invite.other_organization"),
    );
    await render();

    const message = await screen.findByTestId("join-error-message");
    expect(message).toHaveTextContent("errors.codes.invite.other_organization");
    await userEvent.click(screen.getByRole("button", { name: "auth.join.signOutAndCreate" }));
    expect(logout).toHaveBeenCalledWith("/signup?invite=tok_abc");
  });

  it("waits while the session is still resolving", async () => {
    auth.isLoading = true;
    await render();

    expect(mockAcceptInvite).not.toHaveBeenCalled();
    expect(mockPush).not.toHaveBeenCalled();
  });

  // CONTRACT-TEST: a refused invite prints the server's reason, once
  it("prints the server's reason and not the generic one as well", async () => {
    mockPreviewInvite.mockRejectedValue(
      new ApiError(400, "Invite already used", undefined, "workspace.invite_used"),
    );
    await render();

    const message = await screen.findByTestId("join-error-message");
    expect(message).toHaveTextContent("errors.codes.workspace.invite_used");
    expect(screen.queryByText("auth.join.errorMessage")).not.toBeInTheDocument();
  });

  it("falls back to its own sentence when the refusal names no reason", async () => {
    mockPreviewInvite.mockRejectedValue(new Error("network down"));
    await render();

    const message = await screen.findByTestId("join-error-message");
    expect(message).toHaveTextContent("auth.join.acceptFailed");
  });
});
