"use client";

import {
  createContext,
  useContext,
  useEffect,
  useState,
  useCallback,
  type ReactNode,
} from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import { clearSessionHint, hasSessionHint } from "@/lib/session-hint";
import type { PlanLimits, WorkspaceRole } from "@/lib/types";

/** Only the server saying "this session is not valid" is final. */
function isSessionRejection(error: unknown): boolean {
  return error instanceof ApiError && (error.status === 401 || error.status === 403);
}

/**
 * Only the server saying "this workspace is not yours" is final.
 *
 * A workspace of another organisation, or one that was deleted, answers 404 on
 * every one of its pages; being refused it answers 403. A 429, a 5xx or a
 * dropped connection say nothing about it.
 */
function isWorkspaceRejection(error: unknown): boolean {
  return error instanceof ApiError && (error.status === 403 || error.status === 404);
}

/**
 * Read the current session, retrying failures that say nothing about it.
 *
 * A 429 (a rate-limit window the user happened to fill by navigating quickly),
 * a 5xx or a dropped connection are not evidence that the session ended, but
 * they used to land in the same catch as a genuine 401 — which logged the user
 * out mid-session. Retry those briefly; let a real rejection through at once.
 */
async function getMeWithRetry(attempts = 3): Promise<Awaited<ReturnType<typeof api.getMe>>> {
  for (let attempt = 1; ; attempt++) {
    try {
      return await api.getMe({ probeSession: true });
    } catch (error) {
      if (isSessionRejection(error) || attempt >= attempts) throw error;
      await new Promise((resolve) => setTimeout(resolve, 400 * 2 ** (attempt - 1)));
    }
  }
}

/**
 * Whether this browser may hold a session worth asking the API about.
 *
 * - The session hint cookie: set by the API with every session.
 * - A stored API key.
 * - Cached user info from a sign-in. A browser signed in before the hint
 *   existed has the session cookies and no hint. The cache (kept 7 days) lets
 *   it ask once; the answer sets the hint.
 *
 * With none of them the visitor is anonymous, and asking would cost three
 * failing calls on every public page. A page that needs a session still asks
 * (see `ensureSession`), so an older session past the 7 days is found there.
 */
function mayHaveSession(): boolean {
  return (
    hasSessionHint() ||
    !!localStorage.getItem("jaot_api_key") ||
    !!localStorage.getItem("jaot_user_info")
  );
}

interface User {
  id: string;
  name: string;
  email: string | null;
  is_admin: boolean;
  is_org_owner: boolean;
  email_verified?: boolean;
}

interface Organization {
  id: string;
  name: string;
}

interface AuthState {
  user: User | null;
  organization: Organization | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  planLimits: PlanLimits | null;
  activeWorkspaceId: string | null;
  activeWorkspaceName: string | null;
  workspaceRole: WorkspaceRole | null;
  isOwner: boolean;
  /** True once a session ran out under the user, so the login page can say so. */
  sessionEnded: boolean;
  /**
   * True once the user signed out on purpose. ProtectedRoute then sends them to
   * a plain /login: carrying the page they were on (`?next=/workspace`) landed
   * the next person who signed in on that browser on the last user's page.
   */
  signedOut: boolean;
  /**
   * True when the page load did not ask the API for a session, because nothing
   * in the browser said there was one. A page that needs a session calls
   * `ensureSession` before it sends anybody to /login.
   */
  sessionUnchecked: boolean;
  /** Ask the API for the session now. For pages that need one. */
  ensureSession: () => Promise<void>;
  /** Change fields of the signed-in user, after an action that changed them. */
  updateUser: (changes: Partial<User>) => void;
  login: (apiKey: string) => Promise<void>;
  loginWithEmail: (
    email: string,
    password: string,
    rememberMe?: boolean,
  ) => Promise<void>;
  /** Sign out, then go to `redirectTo` (a locale-free path), or to /login. */
  logout: (redirectTo?: string) => void;
  setActiveWorkspace: (id: string | null) => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [organization, setOrganization] = useState<Organization | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [planLimits, setPlanLimits] = useState<PlanLimits | null>(null);
  const [activeWorkspaceId, setActiveWorkspaceIdState] = useState<
    string | null
  >(null);
  const [activeWorkspaceName, setActiveWorkspaceName] = useState<string | null>(
    null,
  );
  const [workspaceRole, setWorkspaceRole] = useState<WorkspaceRole | null>(
    null,
  );
  const [sessionEnded, setSessionEnded] = useState(false);
  const [signedOut, setSignedOut] = useState(false);
  const [sessionUnchecked, setSessionUnchecked] = useState(false);

  const isAuthenticated = !!user;

  // Platform admins (is_admin=true) are NOT silently treated as owners of foreign orgs.
  const isOwner = user?.is_org_owner ?? false;

  const clearAuth = useCallback(() => {
    setUser(null);
    setOrganization(null);
    setPlanLimits(null);
    setActiveWorkspaceIdState(null);
    setActiveWorkspaceName(null);
    setWorkspaceRole(null);
    localStorage.removeItem("jaot_api_key");
    localStorage.removeItem("jaot_user_info");
    localStorage.removeItem("jaot_user");
    localStorage.removeItem("jaot_org");
    localStorage.removeItem("jaot_permissions");
    localStorage.removeItem("jaot_active_workspace");
  }, []);

  const logout = useCallback(async (redirectTo?: string) => {
    try {
      await api.logoutSession();
    } catch { /* best-effort: clear local state regardless */ }
    // The API clears the hint too; this covers a sign-out that never reached it.
    clearSessionHint();
    setSignedOut(true);
    clearAuth();
    // `onClick={logout}` hands over the click event: only a string is a path.
    router.push(typeof redirectTo === "string" ? redirectTo : "/login");
  }, [clearAuth, router]);

  const login = useCallback(async (apiKey: string) => {
    const result = await api.login(apiKey);
    if (result.success) {
      setSignedOut(false);
      setSessionUnchecked(false);
      setUser({
        id: result.user.id,
        name: result.user.name,
        email: result.user.email,
        is_admin: result.user.is_admin,
        is_org_owner: result.user.is_org_owner ?? false,
      });
      setOrganization({
        id: result.organization.id,
        name: result.organization.name,
      });
      localStorage.setItem(
        "jaot_user_info",
        JSON.stringify({
          user: result.user,
          organization: result.organization,
          permissions: result.permissions,
          _expires: Date.now() + 7 * 24 * 60 * 60 * 1000, // 7 days
        }),
      );
    }
  }, []);

  const loginWithEmail = useCallback(
    async (email: string, password: string, rememberMe: boolean = false) => {
      const result = await api.loginWithEmail(email, password, rememberMe);
      if (result.success) {
        setSignedOut(false);
        setSessionUnchecked(false);
        setUser({
          id: result.user.id,
          name: result.user.name,
          email: result.user.email,
          is_admin: result.user.is_admin,
          is_org_owner: result.user.is_org_owner ?? false,
          email_verified: result.email_verified,
        });
        setOrganization({
          id: result.organization.id,
          name: result.organization.name,
        });
        // Cookie-based session — no API key in localStorage. Cached user info enables optimistic UI.
        localStorage.setItem(
          "jaot_user_info",
          JSON.stringify({
            user: result.user,
            organization: result.organization,
            permissions: result.permissions,
            _expires: Date.now() + 7 * 24 * 60 * 60 * 1000, // 7 days
          }),
        );
      }
    },
    [],
  );

  const setActiveWorkspace = useCallback(
    async (id: string | null) => {
      if (!id) {
        setActiveWorkspaceIdState(null);
        setActiveWorkspaceName(null);
        setWorkspaceRole(null);
        localStorage.removeItem("jaot_active_workspace");
        return;
      }

      setActiveWorkspaceIdState(id);
      localStorage.setItem("jaot_active_workspace", id);

      try {
        const [workspace, members] = await Promise.all([
          api.getWorkspace(id),
          api.listMembers(id),
        ]);
        setActiveWorkspaceName(workspace.name);
        const currentUserId = user?.id;
        const myMembership = members.find((m) => m.user_id === currentUserId);
        if (myMembership) {
          setWorkspaceRole(myMembership.role);
        } else if (isOwner) {
          // Org owner without explicit membership gets admin-equivalent access.
          setWorkspaceRole("admin");
        } else {
          setWorkspaceRole(null);
        }
      } catch {
        // Fetch failed — fall back to null role (still allows isOwner bypass).
        setActiveWorkspaceName(null);
        if (isOwner) {
          setWorkspaceRole("admin");
        } else {
          setWorkspaceRole(null);
        }
      }
    },
    [user?.id, isOwner],
  );

  // A session that ran out is a fact the whole app has to act on once. The API
  // client says so when a 401 survives its refresh, and this is what listens:
  // drop what is left of the session and record that it ended. Before it, each
  // screen answered on its own — the executions page said "No executions yet"
  // to somebody whose session had simply expired.
  //
  // It does NOT navigate. Sending every listener to /login logged out the home
  // page, the marketplace and the docs, which are for people with no session at
  // all: an anonymous visitor landed on /login?expired=1 and could not read a
  // word about JAOT without an account. ProtectedRoute owns the redirect — it
  // wraps exactly the pages that need a session, and it carries the page the
  // visitor was on so signing in finishes the navigation.
  useEffect(() => {
    const onExpired = () => {
      clearAuth();
      clearSessionHint();
      setSessionEnded(true);
    };
    window.addEventListener("jaot:session-expired", onExpired);
    return () => window.removeEventListener("jaot:session-expired", onExpired);
  }, [clearAuth]);

  const restoreWorkspace = useCallback(async (userId: string, isAdmin: boolean) => {
    const autoSelectWorkspace = async () => {
      try {
        const workspaces = await api.listWorkspaces(1, 1);
        if (workspaces.items.length > 0) {
          const ws = workspaces.items[0];
          setActiveWorkspaceIdState(ws.id);
          setActiveWorkspaceName(ws.name);
          localStorage.setItem("jaot_active_workspace", ws.id);
          try {
            const members = await api.listMembers(ws.id);
            const myMembership = members.find((m) => m.user_id === userId);
            if (myMembership) {
              setWorkspaceRole(myMembership.role);
            } else if (isAdmin) {
              setWorkspaceRole("admin");
            }
          } catch {
            if (isAdmin) setWorkspaceRole("admin");
          }
        }
      } catch { /* no workspaces available */ }
    };

    const savedWorkspaceId = localStorage.getItem("jaot_active_workspace");
    if (savedWorkspaceId) {
      setActiveWorkspaceIdState(savedWorkspaceId);
      try {
        const [workspace, members] = await Promise.all([
          api.getWorkspace(savedWorkspaceId),
          api.listMembers(savedWorkspaceId),
        ]);
        setActiveWorkspaceName(workspace.name);
        const myMembership = members.find((m) => m.user_id === userId);
        if (myMembership) {
          setWorkspaceRole(myMembership.role);
        } else if (isAdmin) {
          setWorkspaceRole("admin");
        }
      } catch (error) {
        // Discard the saved workspace only when the server says it is gone or
        // refused. Every failure used to land here, so a 429 or a dropped
        // connection deleted the choice from localStorage and switched the
        // user to a different workspace without saying so — and the next
        // model they created was filed in the wrong one.
        if (!isWorkspaceRejection(error)) return;
        localStorage.removeItem("jaot_active_workspace");
        setActiveWorkspaceIdState(null);
        await autoSelectWorkspace();
      }
      return;
    }

    await autoSelectWorkspace();
  }, []);

  /** Ask /auth/me (with the API key, or the session cookies) and load the user. */
  const probeSession = useCallback(async () => {
    try {
      const me = await getMeWithRetry();
      setUser({
        id: me.user_id,
        name: me.user_name,
        email: me.user_email ?? null,
        is_admin: me.is_admin,
        is_org_owner: me.is_org_owner ?? false,
        email_verified:
          ((me as unknown as Record<string, unknown>).email_verified as
            | boolean
            | undefined) ?? false,
      });
      setOrganization({
        id: me.organization_id,
        name: me.organization_name,
      });
      setPlanLimits(me.plan_limits ?? null);
      await restoreWorkspace(me.user_id, me.is_admin);
    } catch (error) {
      // Discard what the browser holds only when the server rejected it. A
      // transient failure that survived the retries leaves it in place, so the
      // next navigation can recover instead of forcing a fresh login.
      if (isSessionRejection(error)) {
        clearAuth();
        // No session: the next page load need not ask again.
        clearSessionHint();
      }
    }
  }, [clearAuth, restoreWorkspace]);

  const ensureSession = useCallback(async () => {
    setSessionUnchecked(false);
    setIsLoading(true);
    try {
      await probeSession();
    } finally {
      setIsLoading(false);
    }
  }, [probeSession]);

  const updateUser = useCallback((changes: Partial<User>) => {
    setUser((current) => (current ? { ...current, ...changes } : current));
  }, []);

  // Validate existing session (API key or JWT cookie) and restore workspace on mount.
  useEffect(() => {
    // Purge expired PII from localStorage.
    const storedInfo = localStorage.getItem("jaot_user_info");
    if (storedInfo) {
      try {
        const parsed = JSON.parse(storedInfo);
        if (parsed._expires && Date.now() > parsed._expires) {
          localStorage.removeItem("jaot_user_info");
        }
      } catch {
        localStorage.removeItem("jaot_user_info");
      }
    }

    if (!mayHaveSession()) {
      // An anonymous visitor: no call at all. It cost three failing calls and
      // three console errors on every public page.
      setSessionUnchecked(true);
      setIsLoading(false);
      return;
    }

    probeSession().finally(() => setIsLoading(false));
  }, [probeSession]);

  return (
    <AuthContext.Provider
      value={{
        user,
        organization,
        isAuthenticated,
        isLoading,
        planLimits,
        activeWorkspaceId,
        activeWorkspaceName,
        workspaceRole,
        isOwner,
        sessionEnded,
        signedOut,
        sessionUnchecked,
        ensureSession,
        updateUser,
        login,
        loginWithEmail,
        logout,
        setActiveWorkspace,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
