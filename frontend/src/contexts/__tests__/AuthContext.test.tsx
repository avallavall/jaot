import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, act } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React from "react";
import { AuthProvider, useAuth } from "../AuthContext";
import type { UserInfo } from "@/lib/types";

// A router spy that survives between calls. The shared setup (src/test/setup.tsx)
// builds a new mock router on every useRouter(), so it can never answer the
// question these tests ask: did anything navigate?
const { push } = vi.hoisted(() => ({ push: vi.fn() }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push,
    replace: vi.fn(),
    back: vi.fn(),
    forward: vi.fn(),
    refresh: vi.fn(),
    prefetch: vi.fn(),
  }),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  redirect: vi.fn(),
}));

// Mock the api module. ApiError is a real class here because AuthContext uses
// `instanceof` on it to tell "your session is gone" apart from "the request
// happened to fail".
vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {
    status: number;
    constructor(status: number, message = "failed") {
      super(message);
      this.name = "ApiError";
      this.status = status;
    }
  },
  api: {
    login: vi.fn(),
    getMe: vi.fn(),
    logout: vi.fn(),
    isAuthenticated: vi.fn(),
    clearApiKey: vi.fn(),
    getApiKey: vi.fn(),
    getWorkspace: vi.fn(),
    listMembers: vi.fn(),
    listWorkspaces: vi.fn(),
  },
}));

import { api, ApiError } from "@/lib/api";

const mockMe: UserInfo = {
  user_id: "u1",
  user_name: "Test User",
  user_email: "test@example.com",
  organization_id: "o1",
  organization_name: "Test Org",
  is_admin: false,
  can_build_plugins: false,
};

function TestConsumer() {
  const {
    user,
    isAuthenticated,
    isLoading,
    sessionEnded,
    sessionUnchecked,
    ensureSession,
    login,
    logout,
  } = useAuth();
  return (
    <div>
      <span data-testid="loading">{isLoading ? "loading" : "ready"}</span>
      <span data-testid="auth">{isAuthenticated ? "authed" : "anon"}</span>
      <span data-testid="user">{user?.name ?? "none"}</span>
      <span data-testid="session-ended">{sessionEnded ? "ended" : "intact"}</span>
      <span data-testid="unchecked">{sessionUnchecked ? "unchecked" : "checked"}</span>
      <button onClick={() => login("ok_test_key")}>Login</button>
      <button onClick={() => logout()}>Logout</button>
      <button onClick={() => void ensureSession()}>Ensure</button>
    </div>
  );
}

function setSessionHint() {
  document.cookie = "jaot_session=1; path=/";
}

function hasSessionHint(): boolean {
  return document.cookie.split(";").some((c) => c.trim().startsWith("jaot_session="));
}

/** Minimal consumer for testing isOwner derivation (HEX-07 / D-7.1-06). */
function IsOwnerConsumer() {
  const { isOwner, isLoading } = useAuth();
  return (
    <div>
      <span data-testid="loading">{isLoading ? "loading" : "ready"}</span>
      <span data-testid="is-owner">{isOwner ? "owner" : "not-owner"}</span>
    </div>
  );
}

describe("AuthContext", () => {
  beforeEach(() => {
    localStorage.clear();
    document.cookie = "jaot_session=; Max-Age=0; path=/";
    vi.clearAllMocks();
    vi.mocked(api.getApiKey).mockReturnValue(null);
  });

  it("starts unauthenticated when no key in localStorage", async () => {
    render(
      <AuthProvider>
        <TestConsumer />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId("loading").textContent).toBe("ready");
    });

    expect(screen.getByTestId("auth").textContent).toBe("anon");
    expect(screen.getByTestId("user").textContent).toBe("none");
  });

  it("login() calls api.login then api.getMe and sets user", async () => {
    vi.mocked(api.login).mockResolvedValue({
      success: true,
      user: { id: "u1", name: "Test User", email: "test@test.com", is_admin: false },
      organization: { id: "o1", name: "Org" },
      permissions: { can_build_plugins: false, can_publish: false, can_manage_keys: false },
    });
    vi.mocked(api.getMe).mockResolvedValue(mockMe);

    render(
      <AuthProvider>
        <TestConsumer />
      </AuthProvider>
    );

    await waitFor(() => expect(screen.getByTestId("loading").textContent).toBe("ready"));

    await act(async () => {
      await userEvent.click(screen.getByText("Login"));
    });

    await waitFor(() => {
      expect(screen.getByTestId("auth").textContent).toBe("authed");
      expect(screen.getByTestId("user").textContent).toBe("Test User");
    });

    expect(api.login).toHaveBeenCalledWith("ok_test_key");
  });

  it("logout() clears user and redirects", async () => {
    localStorage.setItem("jaot_api_key", "ok_live_test");
    vi.mocked(api.getApiKey).mockReturnValue("ok_live_test");
    vi.mocked(api.getMe).mockResolvedValue(mockMe);

    render(
      <AuthProvider>
        <TestConsumer />
      </AuthProvider>
    );

    await waitFor(() => expect(screen.getByTestId("auth").textContent).toBe("authed"));

    await act(async () => {
      await userEvent.click(screen.getByText("Logout"));
    });

    await waitFor(() => {
      expect(screen.getByTestId("auth").textContent).toBe("anon");
      expect(screen.getByTestId("user").textContent).toBe("none");
    });
  });

  it("auto-restores session from localStorage on mount", async () => {
    localStorage.setItem("jaot_api_key", "ok_persisted");
    vi.mocked(api.getApiKey).mockReturnValue("ok_persisted");
    vi.mocked(api.getMe).mockResolvedValue(mockMe);

    render(
      <AuthProvider>
        <TestConsumer />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId("auth").textContent).toBe("authed");
    });

    expect(api.getMe).toHaveBeenCalled();
  });

  // --- HEX-07 / D-7.1-06: isOwner derivation tests ---

  it("isOwner is false when /me returns is_admin=true, is_org_owner=false", async () => {
    localStorage.setItem("jaot_api_key", "ok_admin_non_owner");
    vi.mocked(api.getApiKey).mockReturnValue("ok_admin_non_owner");
    vi.mocked(api.getMe).mockResolvedValue({
      ...mockMe,
      is_admin: true,
      is_org_owner: false,
    });

    render(
      <AuthProvider>
        <IsOwnerConsumer />
      </AuthProvider>
    );

    await waitFor(() =>
      expect(screen.getByTestId("loading").textContent).toBe("ready"),
    );
    expect(screen.getByTestId("is-owner").textContent).toBe("not-owner");
  });

  it("isOwner is true when /me returns is_admin=true, is_org_owner=true", async () => {
    localStorage.setItem("jaot_api_key", "ok_owner");
    vi.mocked(api.getApiKey).mockReturnValue("ok_owner");
    vi.mocked(api.getMe).mockResolvedValue({
      ...mockMe,
      is_admin: true,
      is_org_owner: true,
    });

    render(
      <AuthProvider>
        <IsOwnerConsumer />
      </AuthProvider>
    );

    await waitFor(() =>
      expect(screen.getByTestId("loading").textContent).toBe("ready"),
    );
    expect(screen.getByTestId("is-owner").textContent).toBe("owner");
  });

  it("isOwner defaults to false when /me omits is_org_owner (old backend)", async () => {
    localStorage.setItem("jaot_api_key", "ok_old_backend");
    vi.mocked(api.getApiKey).mockReturnValue("ok_old_backend");
    // Simulate old backend that doesn't send is_org_owner by omitting the field
    // eslint-disable-next-line @typescript-eslint/no-unused-vars
    const { is_org_owner: _omit, ...meWithoutOrgOwner } = {
      ...mockMe,
      is_admin: true,
      is_org_owner: undefined as boolean | undefined,
    };
    vi.mocked(api.getMe).mockResolvedValue(meWithoutOrgOwner as UserInfo);

    render(
      <AuthProvider>
        <IsOwnerConsumer />
      </AuthProvider>
    );

    await waitFor(() =>
      expect(screen.getByTestId("loading").textContent).toBe("ready"),
    );
    // Safe fallback: missing is_org_owner → false, never silently grants access
    expect(screen.getByTestId("is-owner").textContent).toBe("not-owner");
  });

  // CONTRACT-TEST: only the server rejecting the credential ends the session.
  // Session validation used to funnel every failure into one catch that wiped
  // the stored key, so a 429 — which a user reaches just by navigating quickly,
  // since /auth/me runs on every page — logged them out mid-session.
  describe("session validation only ends on a real rejection", () => {
    it("recovers from a rate-limited /me instead of logging the user out", async () => {
      localStorage.setItem("jaot_api_key", "ok_throttled");
      vi.mocked(api.getApiKey).mockReturnValue("ok_throttled");
      vi.mocked(api.getMe)
        .mockRejectedValueOnce(new ApiError(429, "Too Many Requests"))
        .mockResolvedValueOnce({ ...mockMe, is_org_owner: true } as UserInfo);

      render(
        <AuthProvider>
          <TestConsumer />
        </AuthProvider>
      );

      await waitFor(
        () => expect(screen.getByTestId("loading").textContent).toBe("ready"),
        { timeout: 5000 },
      );
      expect(screen.getByTestId("auth").textContent).toBe("authed");
      expect(localStorage.getItem("jaot_api_key")).toBe("ok_throttled");
    });

    it("keeps the stored credential when /me keeps failing transiently", async () => {
      localStorage.setItem("jaot_api_key", "ok_server_down");
      vi.mocked(api.getApiKey).mockReturnValue("ok_server_down");
      vi.mocked(api.getMe).mockRejectedValue(new ApiError(503, "Service Unavailable"));

      render(
        <AuthProvider>
          <TestConsumer />
        </AuthProvider>
      );

      await waitFor(
        () => expect(screen.getByTestId("loading").textContent).toBe("ready"),
        { timeout: 5000 },
      );
      // Not signed in for this render, but the credential survives so the next
      // navigation can pick the session back up.
      expect(localStorage.getItem("jaot_api_key")).toBe("ok_server_down");
    });

    it("clears the credential when the server rejects it (401)", async () => {
      localStorage.setItem("jaot_api_key", "ok_revoked");
      vi.mocked(api.getApiKey).mockReturnValue("ok_revoked");
      vi.mocked(api.getMe).mockRejectedValue(new ApiError(401, "Unauthorized"));

      render(
        <AuthProvider>
          <TestConsumer />
        </AuthProvider>
      );

      await waitFor(() =>
        expect(screen.getByTestId("loading").textContent).toBe("ready"),
      );
      expect(screen.getByTestId("auth").textContent).toBe("anon");
      expect(localStorage.getItem("jaot_api_key")).toBeNull();
    });

    it("does not retry a rejected credential", async () => {
      localStorage.setItem("jaot_api_key", "ok_revoked_once");
      vi.mocked(api.getApiKey).mockReturnValue("ok_revoked_once");
      vi.mocked(api.getMe).mockRejectedValue(new ApiError(403, "Forbidden"));

      render(
        <AuthProvider>
          <TestConsumer />
        </AuthProvider>
      );

      await waitFor(() =>
        expect(screen.getByTestId("loading").textContent).toBe("ready"),
      );
      expect(vi.mocked(api.getMe)).toHaveBeenCalledTimes(1);
    });
  });

  // CONTRACT-TEST: no session is not the same as a session that ended
  //
  // Reproduced in production on 2026-08-24: opening jaot.io, /marketplace or
  // /docs with no cookie landed on /login?expired=1. AuthProvider probes
  // /auth/me on every page load; the 401 an anonymous visitor gets was being
  // read as "your session expired", and the provider redirected from anywhere.
  // Nobody could read what JAOT is without registering first.
  describe("a visitor who never signed in", () => {
    it("probes for a session instead of announcing one ended", async () => {
      // The browser says it has a session, and the API says it does not.
      setSessionHint();
      vi.mocked(api.getApiKey).mockReturnValue(null);
      vi.mocked(api.getMe).mockRejectedValue(new ApiError(401, "Not authenticated"));

      render(
        <AuthProvider>
          <TestConsumer />
        </AuthProvider>
      );

      await waitFor(() =>
        expect(screen.getByTestId("loading").textContent).toBe("ready"),
      );
      expect(screen.getByTestId("auth").textContent).toBe("anon");
      expect(screen.getByTestId("session-ended").textContent).toBe("intact");
      expect(vi.mocked(api.getMe)).toHaveBeenCalledWith({ probeSession: true });
      expect(push).not.toHaveBeenCalled();
    });
  });

  // CONTRACT-TEST: an anonymous page view makes no auth call at all
  //
  // Every public page asked /auth/me, then /auth/refresh, then /auth/me again,
  // and each answered 401: three calls and three red console errors per page
  // view for anybody without an account (found by the full-site browser test,
  // 2026-09-25). The API now sets a readable `jaot_session` cookie with the
  // session, and the page asks only when something says there is a session.
  describe("the session hint", () => {
    it("asks nothing when the browser holds no sign of a session", async () => {
      render(
        <AuthProvider>
          <TestConsumer />
        </AuthProvider>
      );

      await waitFor(() =>
        expect(screen.getByTestId("loading").textContent).toBe("ready"),
      );
      expect(vi.mocked(api.getMe)).not.toHaveBeenCalled();
      expect(screen.getByTestId("auth").textContent).toBe("anon");
      expect(screen.getByTestId("unchecked").textContent).toBe("unchecked");
      expect(screen.getByTestId("session-ended").textContent).toBe("intact");
      expect(push).not.toHaveBeenCalled();
    });

    it("loads the session when the hint is there", async () => {
      setSessionHint();
      vi.mocked(api.getMe).mockResolvedValue(mockMe);

      render(
        <AuthProvider>
          <TestConsumer />
        </AuthProvider>
      );

      await waitFor(() =>
        expect(screen.getByTestId("auth").textContent).toBe("authed"),
      );
      expect(screen.getByTestId("unchecked").textContent).toBe("checked");
    });

    it("drops the hint when the API says the session is gone", async () => {
      setSessionHint();
      vi.mocked(api.getMe).mockRejectedValue(new ApiError(401, "Not authenticated"));

      render(
        <AuthProvider>
          <TestConsumer />
        </AuthProvider>
      );

      await waitFor(() =>
        expect(screen.getByTestId("loading").textContent).toBe("ready"),
      );
      expect(hasSessionHint()).toBe(false);
    });

    it("keeps the hint when the failure says nothing about the session", async () => {
      setSessionHint();
      vi.mocked(api.getMe).mockRejectedValue(new ApiError(503, "Service Unavailable"));

      render(
        <AuthProvider>
          <TestConsumer />
        </AuthProvider>
      );

      await waitFor(
        () => expect(screen.getByTestId("loading").textContent).toBe("ready"),
        { timeout: 5000 },
      );
      expect(hasSessionHint()).toBe(true);
    });

    // A browser signed in before the hint existed has the session cookies and
    // no hint. The user info cached at sign-in lets it ask once.
    it("asks for a session signed in before the hint existed", async () => {
      localStorage.setItem(
        "jaot_user_info",
        JSON.stringify({ user: { id: "u1" }, _expires: Date.now() + 60_000 }),
      );
      vi.mocked(api.getMe).mockResolvedValue(mockMe);

      render(
        <AuthProvider>
          <TestConsumer />
        </AuthProvider>
      );

      await waitFor(() =>
        expect(screen.getByTestId("auth").textContent).toBe("authed"),
      );
    });

    it("asks when a page that needs a session calls ensureSession", async () => {
      vi.mocked(api.getMe).mockResolvedValue(mockMe);

      render(
        <AuthProvider>
          <TestConsumer />
        </AuthProvider>
      );
      await waitFor(() =>
        expect(screen.getByTestId("unchecked").textContent).toBe("unchecked"),
      );
      expect(vi.mocked(api.getMe)).not.toHaveBeenCalled();

      await act(async () => {
        await userEvent.click(screen.getByText("Ensure"));
      });

      await waitFor(() =>
        expect(screen.getByTestId("auth").textContent).toBe("authed"),
      );
      expect(vi.mocked(api.getMe)).toHaveBeenCalledWith({ probeSession: true });
      expect(screen.getByTestId("unchecked").textContent).toBe("checked");
    });

    it("drops the hint when a session ends under the user", async () => {
      setSessionHint();
      vi.mocked(api.getMe).mockResolvedValue(mockMe);

      render(
        <AuthProvider>
          <TestConsumer />
        </AuthProvider>
      );
      await waitFor(() =>
        expect(screen.getByTestId("auth").textContent).toBe("authed"),
      );

      act(() => {
        window.dispatchEvent(new CustomEvent("jaot:session-expired"));
      });

      expect(hasSessionHint()).toBe(false);
    });
  });

  // CONTRACT-TEST: the provider records a session ending, it never navigates
  //
  // ProtectedRoute owns the redirect, because it wraps exactly the pages that
  // need a session. A provider that pushed /login on its own moved people off
  // the public pages too.
  describe("a session that ends under the user", () => {
    it("clears the session and says so without moving anybody", async () => {
      localStorage.setItem("jaot_api_key", "ok_live");
      vi.mocked(api.getApiKey).mockReturnValue("ok_live");
      vi.mocked(api.getMe).mockResolvedValue(mockMe);

      render(
        <AuthProvider>
          <TestConsumer />
        </AuthProvider>
      );

      await waitFor(() =>
        expect(screen.getByTestId("auth").textContent).toBe("authed"),
      );

      act(() => {
        window.dispatchEvent(new CustomEvent("jaot:session-expired"));
      });

      expect(screen.getByTestId("auth").textContent).toBe("anon");
      expect(screen.getByTestId("session-ended").textContent).toBe("ended");
      expect(localStorage.getItem("jaot_api_key")).toBeNull();
      expect(push).not.toHaveBeenCalled();
    });
  });

  // CONTRACT-TEST: only the server saying the workspace is gone discards it
  //
  // The same confusion as the session one, one level down. Every failure landed
  // in the same catch, so a 429 or a dropped connection deleted the workspace
  // the user had chosen and silently switched them to another one. The next
  // model they created was filed in the wrong workspace.
  describe("the workspace the user chose", () => {
    beforeEach(() => {
      localStorage.setItem("jaot_api_key", "ok_live");
      localStorage.setItem("jaot_active_workspace", "ws_1");
      vi.mocked(api.getApiKey).mockReturnValue("ok_live");
      vi.mocked(api.getMe).mockResolvedValue(mockMe);
    });

    it("survives a failure that says nothing about it", async () => {
      vi.mocked(api.getWorkspace).mockRejectedValue(new ApiError(503, "Service Unavailable"));
      vi.mocked(api.listMembers).mockRejectedValue(new ApiError(503, "Service Unavailable"));

      render(
        <AuthProvider>
          <TestConsumer />
        </AuthProvider>
      );

      await waitFor(() =>
        expect(screen.getByTestId("loading").textContent).toBe("ready"),
      );

      expect(localStorage.getItem("jaot_active_workspace")).toBe("ws_1");
      // Nothing went looking for a different workspace to switch to.
      expect(vi.mocked(api.listWorkspaces)).not.toHaveBeenCalled();
    });

    it("is discarded when the server says it is gone", async () => {
      vi.mocked(api.getWorkspace).mockRejectedValue(new ApiError(404, "Not Found"));
      vi.mocked(api.listMembers).mockRejectedValue(new ApiError(404, "Not Found"));
      vi.mocked(api.listWorkspaces).mockResolvedValue({
        items: [],
      } as unknown as Awaited<ReturnType<typeof api.listWorkspaces>>);

      render(
        <AuthProvider>
          <TestConsumer />
        </AuthProvider>
      );

      await waitFor(() =>
        expect(screen.getByTestId("loading").textContent).toBe("ready"),
      );

      await waitFor(() =>
        expect(localStorage.getItem("jaot_active_workspace")).toBeNull(),
      );
      expect(vi.mocked(api.listWorkspaces)).toHaveBeenCalled();
    });
  });
});
