import type {
  InviteAccepted,
  InvitePreview,
  OrganizationMember,
  SignupInvite,
  LoginResult,
  UserInfo,
  Organization,
  OrgProfile,
  User,
  UserProfile,
  APIKey,
  CreateKeyResponse,
  ExactAnalysis,
  ScenarioAnalysisJob,
  ScenarioExplanationResponse,
  ModelCatalogItem,
  OrganizationModel,
  ExecutionSummary,
  ModelExecution,
  AsyncTask,
  AsyncTaskStatus,
  AsyncSolveEnvelope,
  AsyncSolveResultEnvelope,
  SolveAsyncStatus,
  OptimizationProblem,
  SolveResult,
  ValidationResult,
  NotificationList,
  NotificationPreferencesResponse,
  Review,
  ReviewList,
  AdminStats,
  PaginatedResponse,
  AdminListResponse,
  InputField,
  TemplateSummary,
  BuilderDocument,
  BuilderDocumentListItem,
  BuilderDocumentUpdate,
  ModelVersion,
  ModelVersionListItem,
  ProjectRead,
  ProjectListItem,
  ProjectExecutionItem,
  ProjectVersionSummary,
  ProjectVersionRead,
  ProjectVersionDiff,
  DraftUpdateBody,
  ModelStats,
  SolveTrigger,
  CreateTriggerResponse,
  CreateTriggerRequest,
  UpdateTriggerRequest,
  TriggerRun,
  Workspace,
  WorkspaceMember,
  WorkspaceInvite,
  WorkspaceRole,
  AuditLogEntry,
  MultiObjectiveConfig,
  MultiObjectiveResult,
  GuidanceState,
  GuidanceUpdate,
  TriggerSchedule,
  ScheduleCreateRequest,
  ScheduleUpdateRequest,
  CronValidationResponse,
  AdminAnalytics,
  AnalyticsSummary,
  AnalyticsTimeSeries,
  GeoDistribution,
  ModelPerformanceRow,
  ConversionFunnel,
  AuthorListingRow,
  AuthorReviews,
  OnboardingStatus,
  VerificationRequestStatus,
  AdminVerificationEntry,
  FileImportPreviewResponse,
  SolveAnalyticsSummary,
  SolveAnalyticsTrends,
  SolveAnalyticsCompare,
  DslCompileResult,
  DslDegroundResult,
  DslGenerateAttachment,
  DslGenerateResult,
  DslInspectResult,
  DslLatexResult,
  ProjectDataset,
  ProjectDatasetSummary,
  DatasetImportPreview,
  SolverInfo,
  ComparisonBatchDetail,
  ComparisonBatchListResponse,
  ComparisonDetail,
  ComparisonListResponse,
  CreateComparisonBatchRequest,
  CreateComparisonRequest,
} from "./types";
import { localeHeader } from "@/lib/locale-header";
import { readValidationProblems } from "@/lib/validation-error";

import type {
  AnthropicKeyStatus,
  AttachmentInfo,
  InfeasibilityAnalysis,
} from "./llm-types";
import type { AdminOrganizationOverview } from "@/types/admin";

export type { AttachmentInfo } from "./llm-types";

export type {
  LoginResult,
  UserInfo,
  Organization,
  OrgProfile,
  User,
  UserProfile,
  APIKey,
  CreateKeyResponse,
  ExactAnalysis,
  ScenarioAnalysisJob,
  ScenarioExplanationResponse,
  ModelCatalogItem,
  OrganizationModel,
  ExecutionSummary,
  ModelExecution,
  AsyncTask,
  AsyncTaskStatus,
  OptimizationProblem,
  OptimizationResult,
  SolveResult,
  ValidationResult,
  Notification,
  NotificationList,
  NotificationPreferenceEntry,
  NotificationPreferencesResponse,
  Review,
  ReviewList,
  AdminStats,
  PaginatedResponse,
  AdminListResponse,
  InputField,
  TemplateSummary,
  BuilderDocument,
  BuilderDocumentListItem,
  BuilderDocumentUpdate,
  ModelVersion,
  ModelVersionListItem,
  ProjectRead,
  ProjectListItem,
  ProjectExecutionItem,
  ProjectVersionSummary,
  ProjectVersionRead,
  ProjectVersionDiff,
  DraftUpdateBody,
  ModelStats,
  SolveTrigger,
  CreateTriggerResponse,
  CreateTriggerRequest,
  UpdateTriggerRequest,
  TriggerRun,
  OverrideField,
  TriggerRunStatus,
  Workspace,
  WorkspaceMember,
  WorkspaceInvite,
  WorkspaceRole,
  AuditLogEntry,
  MultiObjectiveConfig,
  MultiObjectiveResult,
  ObjectiveSpec,
  ParetoPoint,
  WarmStartConfig,
  ConstraintSensitivity,
  SensitivityResult,
  GuidanceState,
  GuidanceUpdate,
  TriggerSchedule,
  ScheduleCreateRequest,
  ScheduleUpdateRequest,
  CronValidationResponse,
  AnalyticsSummary,
  AdminAnalytics,
  AnalyticsTimeSeries,
  GeoDistribution,
  ModelPerformanceRow,
  ConversionFunnel,
  AuthorListingRow,
  AuthorReviews,
  OnboardingStatus,
  VerificationRequestStatus,
  AdminVerificationEntry,
  FileImportPreviewResponse,
  SolveAnalyticsSummary,
  SolveAnalyticsTrends,
  SolveAnalyticsCompare,
  TrendBucket,
  ComparedExecution,
  SolverCapabilities,
  SolverInfo,
} from "./types";

export interface RegistryEntry {
  key: string;
  label: string;
  description: string;
  category: string;
  setting_type: "int" | "float" | "bool" | "str" | "json";
  min_value: number | null;
  max_value: number | null;
  unit: string | null;
  is_secret: boolean;
  is_readonly: boolean;
}

export interface SettingValue {
  value: string;
  env_default: string | null;
  is_modified: boolean;
  last_changed_by: string | null;
  last_changed_at: string | null;
  /** `unreadable`: a secret encrypted with another JWT_SECRET. It counts as not set. */
  source?: "db" | "env" | "none" | "default" | "unreadable" | null;
}

export interface SettingsRegistryResponse {
  categories: Record<string, RegistryEntry[]>;
}

export interface SettingsValuesResponse {
  settings: Record<string, SettingValue>;
}

export interface SettingsUpdateResponse {
  updated: string[];
  errors: Record<string, string>;
}

export interface SettingsAuditEntry {
  id: number;
  setting_key: string;
  old_value: string | null;
  new_value: string | null;
  changed_by: string;
  changed_at: string;
  category: string | null;
}

export interface SettingsAuditLogResponse {
  items: SettingsAuditEntry[];
  total: number;
  page: number;
  page_size: number;
}

export class ApiError extends Error {
  status: number;
  detail?: string;
  /** Stable identifier the UI translates; absent on errors that carry no code. */
  code?: string;
  params?: Record<string, unknown>;

  constructor(
    status: number,
    message: string,
    detail?: string,
    code?: string,
    params?: Record<string, unknown>,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.code = code;
    this.params = params;
  }
}

export interface AuthTokenResponse {
  success: boolean;
  user: {
    id: string;
    name: string;
    email: string;
    is_admin: boolean;
    is_org_owner?: boolean;
  };
  organization: { id: string; name: string; plan: string };
  permissions: { ai_builder_enabled: boolean };
  email_verified: boolean;
}

export interface EmailSignupResponse {
  user_id: string;
  organization_id: string;
  plan: string;
  message: string;
  email_verified: boolean;
  /** Set when the signup redeemed an invite: the workspace the account joined. */
  joined_workspace_id?: string | null;
}

const BASE_URL =
  typeof window !== "undefined"
    ? (process.env.NEXT_PUBLIC_API_URL ?? window.location.origin)
    : "http://localhost:8001";

function getApiKey(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("jaot_api_key");
}

function authHeaders(): Record<string, string> {
  const key = getApiKey();
  if (!key) return {};
  return { Authorization: `Bearer ${key}` };
}

type QueryParams = Record<string, string | number | boolean | undefined | null>;

function buildUrl(path: string, params?: QueryParams): string {
  const url = new URL(path, BASE_URL);
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== null) {
        url.searchParams.set(k, String(v));
      }
    }
  }
  return url.toString();
}

// Exponential backoff for transient failures (5xx, network errors).
interface RetryConfig {
  maxAttempts: number;
  baseDelayMs: number;
}

const DEFAULT_RETRY: RetryConfig = { maxAttempts: 3, baseDelayMs: 1000 };

/**
 * Methods a retry cannot duplicate.
 *
 * The retry used to apply to every request whatever the method, so one click on
 * Create Account sent three POSTs to /auth/signup/email. Nothing came of it
 * there because the 503 was the "registration is closed" refusal and no row was
 * written — but a signup that timed out AFTER writing the row is retried and
 * comes back "Email already registered", telling the visitor their own address
 * is taken. Same shape for a solve: a second execution nobody asked for.
 *
 * A GET repeated is the same GET. A POST repeated is a second thing created.
 * PUT and DELETE are idempotent by HTTP semantics, but this client's writes are
 * not automatically safe to replay either — the draft PUT carries an `If-Match`
 * lock version whose retry would 409 — so only the read methods retry unless a
 * caller asks for it by passing its own `retry` config.
 */
const RETRYABLE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

function isRetryableStatus(status: number): boolean {
  return status >= 500;
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/**
 * Execution provenance sent alongside a solve so the resulting history row
 * can navigate back to where it came from. The backend sanitises unknown
 * values, so callers only need to set what they know.
 */
export interface SolveSource {
  origin: string;
  sourceKind?: string;
  sourceId?: string | null;
  /** §8/S1: the named dataset the model was compiled against (async solves only). */
  datasetId?: string | null;
}

/** Merge workspace + provenance into the query params for a /solve call. */
function buildSolveParams(
  workspaceId?: string,
  source?: SolveSource,
): Record<string, string> | undefined {
  const params: Record<string, string> = {};
  if (workspaceId) params.workspace_id = workspaceId;
  if (source) {
    params.origin = source.origin;
    if (source.sourceKind) params.source_kind = source.sourceKind;
    if (source.sourceId) params.source_id = source.sourceId;
    if (source.datasetId) params.dataset_id = source.datasetId;
  }
  return Object.keys(params).length > 0 ? params : undefined;
}

// Single-flight refresh prevents parallel refresh race condition.
let refreshPromise: Promise<void> | null = null;

async function refreshAccessToken(): Promise<void> {
  if (refreshPromise) return refreshPromise;
  refreshPromise = fetch(`${BASE_URL}/api/v2/auth/refresh`, {
    method: "POST",
    credentials: "include",
  })
    .then(async (res) => {
      if (res.ok) return;
      // Another tab can rotate the same refresh token a moment earlier. The
      // server then refuses this one, but that tab's new cookies are already
      // in the browser. A session that still answers /auth/me is alive.
      if (res.status === 401) {
        const probe = await fetch(`${BASE_URL}/api/v2/auth/me`, {
          credentials: "include",
        });
        if (probe.ok) return;
      }
      throw new Error("Refresh failed");
    })
    .finally(() => {
      refreshPromise = null;
    });
  return refreshPromise;
}

/**
 * The refresh for the paths that call fetch() themselves: uploads, imports and
 * exports. A failed refresh there threw a bare Error("Refresh failed"), so the
 * page printed those two English words and the session never ended. It now
 * ends the way request() ends it.
 */
async function refreshOrEndSession(): Promise<void> {
  try {
    await refreshAccessToken();
  } catch {
    if (typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent("jaot:session-expired"));
    }
    throw new ApiError(401, "Your session ended. Sign in again to carry on.");
  }
}

/** The answer of an endpoint that emails a link. */
export interface EmailSentResult {
  success: boolean;
  message: string;
  /** False when the mail server refused the email. */
  sent: boolean;
  /** True when the address was verified already, so nothing was sent. */
  already_verified?: boolean;
}

export type RequestOptions = RequestInit & {
  params?: QueryParams;
  _retried?: boolean;
  /** Set to false to disable automatic retry on 5xx / network errors */
  retry?: boolean | RetryConfig;
  /**
   * Solve-family endpoints only (ADR-007 S5): when the server degrades a long
   * solve to `202 + task envelope` (it outlived the ~100s server-side wait), the
   * client transparently polls the async task to completion and returns the final
   * result — so the sync callers keep receiving a plain result of any solve length.
   * Off for every other endpoint.
   */
  resolveAsync?: boolean;
  /**
   * This request only asks whether a session exists. "No" is an answer here, not
   * an event: someone who never signed in has no session to lose. A 401 on a
   * probe never fires `jaot:session-expired`, so an anonymous reader of the home
   * page, the marketplace or the docs is left where they are.
   */
  probeSession?: boolean;
};

async function request<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const { params, _retried, retry, resolveAsync, probeSession, ...fetchOptions } =
    options;
  const url = buildUrl(path, params);

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...localeHeader(),
    ...authHeaders(),
    ...(fetchOptions.headers as Record<string, string> | undefined),
  };

  if (!fetchOptions.body) {
    delete headers["Content-Type"];
  }

  const method = String(fetchOptions.method ?? "GET").toUpperCase();
  const retryConfig: RetryConfig | null =
    retry === false
      ? null
      : typeof retry === "object"
        ? retry
        : RETRYABLE_METHODS.has(method)
          ? DEFAULT_RETRY
          : null;

  const maxAttempts = retryConfig?.maxAttempts ?? 1;
  const baseDelay = retryConfig?.baseDelayMs ?? 1000;

  let lastError: unknown = null;

  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    let res: Response;
    try {
      res = await fetch(url, {
        ...fetchOptions,
        headers,
        credentials: "include",
        // Authenticated API data must never be served from the browser HTTP
        // cache: a stale empty response (e.g. an admin list cached before data
        // existed) would otherwise be returned without ever hitting the server.
        cache: "no-store",
      });
    } catch (networkError) {
      lastError = networkError;
      if (retryConfig && attempt < maxAttempts) {
        const delayMs = baseDelay * Math.pow(2, attempt - 1);
        await sleep(delayMs);
        continue;
      }
      throw networkError;
    }

    if (!res.ok) {
      if (
        retryConfig &&
        isRetryableStatus(res.status) &&
        attempt < maxAttempts
      ) {
        // Don't retry maintenance 503s; fall through to maintenance handling.
        if (res.status === 503) {
          try {
            const body = await res.clone().json();
            if (body.status === "maintenance") {
              // fall through
            } else {
              const delayMs = baseDelay * Math.pow(2, attempt - 1);
              await sleep(delayMs);
              continue;
            }
          } catch {
            const delayMs = baseDelay * Math.pow(2, attempt - 1);
            await sleep(delayMs);
            continue;
          }
        } else {
          const delayMs = baseDelay * Math.pow(2, attempt - 1);
          await sleep(delayMs);
          continue;
        }
      }

      if (res.status === 503) {
        try {
          const body = await res.clone().json();
          if (body.status === "maintenance" && typeof window !== "undefined") {
            window.dispatchEvent(
              new CustomEvent("jaot:maintenance", { detail: body }),
            );
            throw new ApiError(
              503,
              body.detail || "Platform under maintenance",
              body.detail,
            );
          }
        } catch (e) {
          if (e instanceof ApiError) throw e;
        }
      }

      // Auto-refresh on expired access token; let 401 propagate if refresh fails.
      if (res.status === 401 && !_retried) {
        try {
          await refreshAccessToken();
          return request<T>(path, { ...options, _retried: true });
        } catch {
          // The refresh failed too: this session is over. Say so once, here,
          // instead of leaving every screen to invent its own answer — the
          // executions page told a logged-out user "No executions yet", which
          // reads as "your work is gone", and the studio kept the whole
          // logged-in shell up with a Retry button that could only fail.
          if (typeof window !== "undefined" && !probeSession) {
            window.dispatchEvent(new CustomEvent("jaot:session-expired"));
          }
        }
      }

      let message = `Request failed (${res.status})`;
      let detail: string | undefined;
      let code: string | undefined;
      let params: Record<string, unknown> | undefined;
      try {
        const body = await res.json();
        // Pydantic validation errors come as body.detail = [{msg, loc, type}, ...].
        // Naming the field is the whole point: this used to render as the two
        // bare words "Field required".
        if (Array.isArray(body.detail)) {
          const read = readValidationProblems(body.detail);
          message = read.message;
          code = read.code;
          params = read.params;
        } else if (typeof body.detail === "object" && body.detail !== null) {
          // Rate limit or structured error — extract nested message.
          message =
            body.detail.message ||
            body.detail.error ||
            JSON.stringify(body.detail);
          // Some routes (scenario solve, matrix launch) put the code inside the
          // detail object. Without reading it here their refusals stayed English.
          if (typeof body.detail.code === "string") {
            code = body.detail.code;
            params =
              body.detail.params &&
              typeof body.detail.params === "object" &&
              !Array.isArray(body.detail.params)
                ? (body.detail.params as Record<string, unknown>)
                : undefined;
          }
        } else {
          message = body.error || body.detail || body.message || message;
        }
        detail = typeof body.detail === "string" ? body.detail : undefined;
        // Additive on the wire: `detail` is unchanged, `code`+`params` are what a
        // localized screen renders instead of the English text. A code the server
        // sent wins over the one read out of a validation list above.
        if (typeof body.code === "string") {
          code = body.code;
          params =
            body.params && typeof body.params === "object" && !Array.isArray(body.params)
              ? (body.params as Record<string, unknown>)
              : undefined;
        }
      } catch {
        // ignore parse errors
      }
      throw new ApiError(res.status, message, detail, code, params);
    }

    if (res.status === 204) {
      return undefined as T;
    }

    // ADR-007 S5: a solve that outlived the server-side wait budget degrades to
    // 202 + task envelope. For solve-family callers (resolveAsync) resolve it
    // transparently by polling to completion, so the sync contract holds for a
    // solve of any length; every other endpoint returns the 202 body verbatim.
    if (res.status === 202 && resolveAsync) {
      const envelope = (await res.json()) as AsyncSolveEnvelope;
      return awaitAsyncSolveResult<T>(envelope);
    }

    return res.json();
  }

  throw lastError;
}

/** Poll interval + client patience cap while resolving a degraded (202) solve. */
const ASYNC_RESOLVE_POLL_MS = 1500;
const ASYNC_RESOLVE_MAX_WAIT_MS = 10 * 60 * 1000; // 10 min

/**
 * Resolve a degraded (202) solve by polling `/solve/async/{task_id}` to a terminal
 * state and returning the unwrapped result (ADR-007 S5). Mirrors the studio's
 * completion poller. Throws on failure or once the client patience cap is hit (the
 * solve keeps running server-side — its row is in the executions history).
 */
async function awaitAsyncSolveResult<T>(
  envelope: AsyncSolveEnvelope,
): Promise<T> {
  const taskId = envelope.task_id;
  const deadline = Date.now() + ASYNC_RESOLVE_MAX_WAIT_MS;
  for (;;) {
    await sleep(ASYNC_RESOLVE_POLL_MS);
    let status: SolveAsyncStatus;
    try {
      status = await request<SolveAsyncStatus>(`/api/v2/solve/async/${taskId}`);
    } catch (err) {
      // 401, 403 and 404 do not heal by waiting (signed out, removed from the
      // workspace, a run that is gone). Asking again for ten minutes only hid them.
      const code = (err as { status?: number })?.status;
      if (code === 401 || code === 403 || code === 404) throw err;
      if (Date.now() > deadline) throw err;
      continue; // transient poll error — keep trying until the deadline
    }
    if (status.status === "completed") {
      return unwrapAsyncSolveBody<T>(status, envelope.execution_id);
    }
    if (status.status === "failed") {
      throw new ApiError(500, status.error || "Solve failed");
    }
    // A stopped solve never becomes "completed"; without this the loop polled it
    // until the ten-minute cap.
    if (status.status === "cancelled" || status.status === "revoked") {
      throw new ApiError(409, status.error || "The solve was cancelled");
    }
    if (Date.now() > deadline) {
      throw new ApiError(
        504,
        "The solve is taking longer than expected — it is still running; check the executions history for the result.",
      );
    }
  }
}

/**
 * Unwrap a completed async-solve poll into the plain result the sync callers expect.
 * The poll nests the real result at `status.result.result` (the worker envelope);
 * some paths return it directly at `status.result`. The `execution_id` from the
 * original 202 envelope is injected because the worker's raw result dump omits it.
 */
function unwrapAsyncSolveBody<T>(
  status: SolveAsyncStatus,
  executionId: string,
): T {
  const envelope = status.result as AsyncSolveResultEnvelope | undefined;
  const base = (envelope?.result ?? envelope ?? {}) as Record<string, unknown>;
  const merged: Record<string, unknown> = {
    ...base,
    execution_id: (base.execution_id as string | undefined) ?? executionId,
  };
  // Single-solve telemetry the poll hoists to the top level (absent/harmless for multi-obj).
  if (status.solver_used !== undefined) merged.solver_used = status.solver_used;
  if (status.auto_route_reason !== undefined)
    merged.auto_route_reason = status.auto_route_reason;
  if (status.warning !== undefined) merged.warning = status.warning;
  return merged as T;
}

export const api = {
  request<T = unknown>(path: string, options?: RequestOptions): Promise<T> {
    return request<T>(path, options);
  },

  setApiKey(key: string): void {
    if (typeof window !== "undefined")
      localStorage.setItem("jaot_api_key", key);
  },
  clearApiKey(): void {
    if (typeof window !== "undefined") localStorage.removeItem("jaot_api_key");
  },
  getApiKey(): string | null {
    return getApiKey();
  },
  isAuthenticated(): boolean {
    return !!getApiKey();
  },

  async login(apiKey: string): Promise<LoginResult> {
    localStorage.setItem("jaot_api_key", apiKey);
    try {
      const result = await request<LoginResult>("/api/v2/auth/login", {
        method: "POST",
        body: JSON.stringify({ api_key: apiKey }),
      });
      return result;
    } catch (err) {
      localStorage.removeItem("jaot_api_key");
      throw err;
    }
  },

  getMe(options?: RequestOptions): Promise<UserInfo> {
    return request("/api/v2/auth/me", options);
  },

  async loginWithEmail(
    email: string,
    password: string,
    rememberMe: boolean = false,
  ): Promise<AuthTokenResponse> {
    return request("/api/v2/auth/login/email", {
      method: "POST",
      body: JSON.stringify({ email, password, remember_me: rememberMe }),
    });
  },

  /** Whether this instance is taking new accounts. Public; asked before the
   * signup form is drawn, so a closed instance says so instead of letting five
   * fields be filled in for a 503. */
  signupStatus(): Promise<{ enabled: boolean }> {
    return request("/api/v2/auth/signup/status");
  },

  /** What an invite leads to, for a person with no account. Throws its refusal. */
  signupInvite(token: string): Promise<SignupInvite> {
    return request("/api/v2/auth/signup/invite", {
      method: "POST",
      body: JSON.stringify({ invite_token: token }),
    });
  },

  async signupWithEmail(data: {
    email: string;
    name: string;
    /** Required without an invite; with one the account joins the inviting organization. */
    organization_name?: string;
    /** The invite the person followed to sign up. */
    invite_token?: string;
    password: string;
    confirm_password: string;
    tos_accepted?: boolean;
    /** The language the person signed up in — every later email follows it. */
    locale?: string;
  }): Promise<EmailSignupResponse> {
    return request("/api/v2/auth/signup/email", {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  /**
   * Open a verification link. The same link page confirms a new address asked
   * for on My Profile: then `email_changed` is true and `email` is the new one.
   */
  async verifyEmail(
    token: string,
  ): Promise<{ success: boolean; message: string; email_changed?: boolean; email?: string | null }> {
    return request("/api/v2/auth/verify-email", {
      method: "POST",
      body: JSON.stringify({ token }),
    });
  },

  /** Send the "verify your address" email again. Signed-in only. */
  async resendVerification(): Promise<EmailSentResult> {
    return request("/api/v2/auth/resend-verification", { method: "POST" });
  },

  /**
   * Change the password of the signed-in account. The other sessions of the
   * account end; this one keeps working.
   */
  async changePassword(
    currentPassword: string,
    newPassword: string,
  ): Promise<{ success: boolean; message: string }> {
    return request("/api/v2/auth/password", {
      method: "POST",
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    });
  },

  /**
   * Ask to move the signed-in account to another address. Nothing changes until
   * someone opens the link sent to the new address.
   */
  async requestEmailChange(
    newEmail: string,
    currentPassword: string,
  ): Promise<EmailSentResult> {
    return request("/api/v2/auth/email", {
      method: "POST",
      body: JSON.stringify({ new_email: newEmail, current_password: currentPassword }),
    });
  },

  async forgotPassword(
    email: string,
  ): Promise<{ success: boolean; message: string }> {
    return request("/api/v2/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email }),
    });
  },

  async resetPassword(
    token: string,
    password: string,
  ): Promise<{ success: boolean; message: string }> {
    return request("/api/v2/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({ token, password }),
    });
  },

  async logoutSession(): Promise<void> {
    return request("/api/v2/auth/logout", { method: "POST" });
  },

  async exportUserData(): Promise<void> {
    const response = await fetch(buildUrl("/api/v2/user/data-export"), {
      headers: authHeaders(),
      credentials: "include",
    });
    if (!response.ok) throw new Error("Export failed");
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "jaot-data-export.json";
    a.click();
    URL.revokeObjectURL(url);
  },

  /** The active members an owner can hand the organization to. */
  listPossibleOwners(): Promise<OrganizationMember[]> {
    return request("/api/v2/organization/possible-owners");
  },

  transferOwnership(
    newOwnerId: string,
    password: string,
  ): Promise<{ new_owner_id: string; new_owner_name: string }> {
    return request("/api/v2/organization/transfer-ownership", {
      method: "POST",
      body: JSON.stringify({ new_owner_id: newOwnerId, password }),
    });
  },

  async deleteUserAccount(password: string): Promise<void> {
    return request("/api/v2/user/account", {
      method: "DELETE",
      body: JSON.stringify({ password, confirmation: "DELETE" }),
    });
  },

  // P1.5 fusion: the legacy my-models CRUD is retired — the single model entity
  // is the ModelProject (listProjects/getProject/updateProject/archiveProject).

  getCatalog(
    params?: QueryParams,
  ): Promise<PaginatedResponse<ModelCatalogItem>> {
    return request("/api/v2/models/catalog", { params });
  },

  getCatalogModel(modelId: string): Promise<ModelCatalogItem> {
    return request(`/api/v2/models/catalog/${modelId}`);
  },

  getCatalogModelSchema(
    modelId: string,
  ): Promise<{
    input_fields: InputField[];
    example_input: Record<string, unknown>;
  }> {
    return request(`/api/v2/models/catalog/${modelId}/schema`);
  },

  executeModel(
    modelId: string,
    data: Record<string, unknown>,
    solverName?: string,
  ): Promise<ModelExecution> {
    const url = solverName
      ? `/api/v2/models/${modelId}/execute?solver_name=${encodeURIComponent(solverName)}`
      : `/api/v2/models/${modelId}/execute`;
    return request(url, {
      method: "POST",
      body: JSON.stringify({ input_data: data, async_mode: false }),
    });
  },

  executeModelAsync(
    modelId: string,
    data: Record<string, unknown>,
    solverName?: string,
  ): Promise<AsyncTask> {
    const url = solverName
      ? `/api/v2/models/${modelId}/execute?solver_name=${encodeURIComponent(solverName)}`
      : `/api/v2/models/${modelId}/execute`;
    return request(url, {
      method: "POST",
      body: JSON.stringify({ input_data: data, async_mode: true }),
    });
  },

  getAsyncTaskStatus(taskId: string): Promise<AsyncTaskStatus> {
    return request(`/api/v2/models/async/${taskId}`);
  },

  cancelAsyncTask(taskId: string): Promise<void> {
    return request(`/api/v2/models/async/${taskId}/cancel`, { method: "POST" });
  },

  getModelExecutions(
    modelId: string,
    params?: QueryParams,
  ): Promise<PaginatedResponse<ExecutionSummary>> {
    return request(`/api/v2/models/${modelId}/executions`, { params });
  },

  getAllExecutions(
    params?: QueryParams,
  ): Promise<PaginatedResponse<ExecutionSummary>> {
    return request("/api/v2/models/executions/all", { params });
  },

  getExecution(executionId: string): Promise<ModelExecution> {
    return request(`/api/v2/models/executions/${executionId}`);
  },

  /** Exact, solution-based analysis (A3) — binding constraints, slack/utilization
   * and objective contributions, computed on demand from x* + the problem. */
  getExecutionExactAnalysis(executionId: string): Promise<ExactAnalysis> {
    return request(`/api/v2/models/executions/${executionId}/exact-analysis`);
  },

  /** Queue the what-if batch (Sensitivity L2) — RHS ranging + decision regret by
   * real re-solves. Idempotent: a batch already running is joined, a finished one
   * is served from the cache. */
  startExecutionScenarioAnalysis(
    executionId: string,
  ): Promise<ScenarioAnalysisJob> {
    return request(
      `/api/v2/models/executions/${executionId}/scenario-analysis`,
      {
        method: "POST",
      },
    );
  },

  /** Poll the what-if batch of an execution. */
  getExecutionScenarioAnalysis(
    executionId: string,
  ): Promise<ScenarioAnalysisJob> {
    return request(
      `/api/v2/models/executions/${executionId}/scenario-analysis`,
    );
  },

  /** Plain-language reading of a finished what-if batch. Cached server-side, so
   * asking twice costs nothing. */
  explainExecutionScenarios(
    executionId: string,
    useAdvancedModel = false,
  ): Promise<ScenarioExplanationResponse> {
    return request(`/api/v2/llm/executions/${executionId}/explain-scenarios`, {
      method: "POST",
      body: JSON.stringify({ use_advanced_model: useAdvancedModel }),
    });
  },

  getSolvers(): Promise<{ solvers: SolverInfo[] }> {
    return request("/api/v2/solvers/available");
  },

  /**
   * Solver comparison — the same problem run against several solvers under
   * identical terms, one after another on one machine.
   *
   * An uploaded file goes through `fileImport.preview` first; what is sent here
   * is the parsed problem, and it lives only inside the comparison.
   */
  solverComparison: {
    /** Queue a comparison. Comes back with every row already present, pending. */
    create(payload: CreateComparisonRequest): Promise<ComparisonDetail> {
      return request("/api/v2/solvers/compare", {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },

    /** One comparison and its table, whatever state it is in. */
    get(comparisonId: string): Promise<ComparisonDetail> {
      return request(`/api/v2/solvers/compare/${comparisonId}`);
    },

    /** This organization's comparisons, newest first. */
    list(params?: {
      limit?: number;
      offset?: number;
    }): Promise<ComparisonListResponse> {
      return request("/api/v2/solvers/compare", { params });
    },

    /** Stop a comparison before its next solver starts. The solve already
     * running finishes; the columns that never got their turn are cancelled. */
    cancel(comparisonId: string): Promise<ComparisonDetail> {
      return request(`/api/v2/solvers/compare/${comparisonId}/cancel`, {
        method: "POST",
      });
    },

    /** The matrix: several of a model's datasets crossed with several solvers.
     * Each row is a comparison of its own; the batch ties them together. */
    batches: {
      /** Queue a matrix. Comes back with every cell already present, pending. */
      create(payload: CreateComparisonBatchRequest): Promise<ComparisonBatchDetail> {
        return request("/api/v2/solvers/compare/batches", {
          method: "POST",
          body: JSON.stringify(payload),
        });
      },

      /** One matrix, whatever state it is in. This is what the page polls. */
      get(batchId: string): Promise<ComparisonBatchDetail> {
        return request(`/api/v2/solvers/compare/batches/${batchId}`);
      },

      /** This organization's matrices, newest first. */
      list(params?: {
        project_id?: string;
        limit?: number;
        offset?: number;
      }): Promise<ComparisonBatchListResponse> {
        return request("/api/v2/solvers/compare/batches", { params });
      },

      /** Stop every row that has not finished. */
      cancel(batchId: string): Promise<ComparisonBatchDetail> {
        return request(`/api/v2/solvers/compare/batches/${batchId}/cancel`, {
          method: "POST",
        });
      },
    },
  },

  getExecutionInsights(
    executionId: string,
  ): Promise<{
    execution_id: string;
    // `message` is the English wire value API and MCP clients read; `code` +
    // `params` is what the interface renders in the reader's language.
    insights: {
      category: string;
      message: string;
      severity: string;
      code?: string;
      params?: Record<string, unknown>;
    }[];
  }> {
    return request(`/api/v2/solve/insights/${executionId}`);
  },

  /**
   * Compute (or fetch the cached) minimal conflicting set (IIS) for an INFEASIBLE
   * execution. The deletion-filtering cost is paid on demand, never on every solve.
   */
  analyzeInfeasibility(executionId: string): Promise<InfeasibilityAnalysis> {
    return request(`/api/v2/solve/${executionId}/infeasibility-analysis`, {
      method: "POST",
    });
  },

  /** BYOK: whether the org has its own Anthropic key set (owner also gets a hint). */
  getOrgAnthropicKey(): Promise<AnthropicKeyStatus> {
    return request("/api/v2/organization/anthropic-key");
  },

  /** BYOK: store the org's own Anthropic key (owner only). */
  setOrgAnthropicKey(apiKey: string): Promise<AnthropicKeyStatus> {
    return request("/api/v2/organization/anthropic-key", {
      method: "PUT",
      body: JSON.stringify({ api_key: apiKey }),
    });
  },

  /** BYOK: remove the org's Anthropic key — fall back to the platform key (owner only). */
  clearOrgAnthropicKey(): Promise<AnthropicKeyStatus> {
    return request("/api/v2/organization/anthropic-key", { method: "DELETE" });
  },

  solve(
    problem: OptimizationProblem,
    workspaceId?: string,
    source?: SolveSource,
  ): Promise<SolveResult> {
    return request("/api/v2/solve", {
      method: "POST",
      body: JSON.stringify(problem),
      params: buildSolveParams(workspaceId, source),
      resolveAsync: true,
    });
  },

  /** Universal async solve — enqueues the solve and returns a task id to poll/stream. */
  solveAsync(
    problem: OptimizationProblem,
    workspaceId?: string,
    source?: SolveSource,
  ): Promise<AsyncTask> {
    return request("/api/v2/solve/async", {
      method: "POST",
      body: JSON.stringify(problem),
      params: buildSolveParams(workspaceId, source),
    });
  },

  /** Poll the status (and, once finished, the result) of an async `/solve/async` task. */
  getSolveAsyncStatus(taskId: string): Promise<SolveAsyncStatus> {
    return request(`/api/v2/solve/async/${taskId}`);
  },

  /** Cancel a running async solve. */
  cancelSolveAsync(taskId: string): Promise<void> {
    return request(`/api/v2/solve/async/${taskId}/cancel`, { method: "POST" });
  },

  validateProblem(problem: OptimizationProblem): Promise<ValidationResult> {
    return request("/api/v2/solve/validate", {
      method: "POST",
      body: JSON.stringify(problem),
    });
  },

  /** Compile JModel (DSL) source into a flat problem. Gated behind JAOT_DSL (404
   * when off). A user syntax error is a 200 with `ok:false` + `{message, position}`.
   * `datasetId` names an org-owned dataset whose set members / param values fill a
   * declaration-only source (§8 model/data separation). */
  compileDsl(
    source: string,
    datasetId?: string | null,
  ): Promise<DslCompileResult> {
    return request("/api/v2/dsl/compile", {
      method: "POST",
      body: JSON.stringify({
        source,
        ...(datasetId ? { dataset_id: datasetId } : {}),
      }),
    });
  },

  /** Parse-only list of a JModel source's sets/params (S2a) — powers the dataset
   * skeleton button and the live dataset↔model validation. Succeeds where compile
   * errors (declaration-only sources, missing data). Gated like compile. */
  inspectDsl(source: string): Promise<DslInspectResult> {
    return request("/api/v2/dsl/inspect", {
      method: "POST",
      body: JSON.stringify({ source }),
    });
  },

  /** Parse-only symbolic-math (KaTeX) render of a JModel source (B1). Renders the
   * indexed objective / ∀-quantified constraint families / variable domains from the
   * AST before grounding, so it succeeds where compile errors (declaration-only
   * sources, missing data). Gated like compile; a parse error is 200 with ok:false. */
  latexDsl(source: string): Promise<DslLatexResult> {
    return request("/api/v2/dsl/latex", {
      method: "POST",
      body: JSON.stringify({ source }),
    });
  },

  /** Reconstruct a compact JModel draft from a flat problem (B2). Returns
   * `{source}` — null when no compact structure round-trips (a graceful decline).
   * With `allowDataset`, the source is the PURE formulation (declaration-only
   * sets/params) and `dataset` carries the values — store it as a project dataset
   * and compile against it. Gated like compile. */
  degroundDsl(
    problem: OptimizationProblem,
    allowDataset = false,
  ): Promise<DslDegroundResult> {
    return request("/api/v2/dsl/deground", {
      method: "POST",
      body: JSON.stringify({ problem, allow_dataset: allowDataset }),
    });
  },

  /** Generate a JModel source from a description and/or screenshots/PDFs (B3). The
   * backend runs a generate→compile→retry loop, so `ok` is true only when `source`
   * verifiably compiles; on failure `source` is still the best-effort draft and
   * `error` names the last compile failure. Gated like compile. `retry:false` — the
   * loop is a slow, billable multi-call LLM request; never auto-retry (double-bill). */
  generateDsl(body: {
    description: string;
    attachments?: DslGenerateAttachment[];
    currentSource?: string | null;
    useAdvancedModel?: boolean;
  }): Promise<DslGenerateResult> {
    return request("/api/v2/dsl/generate", {
      method: "POST",
      retry: false,
      body: JSON.stringify({
        description: body.description,
        attachments: body.attachments ?? [],
        ...(body.currentSource ? { current_source: body.currentSource } : {}),
        use_advanced_model: body.useAdvancedModel ?? false,
      }),
    });
  },

  solveMultiObjective(
    problem: OptimizationProblem,
    config: MultiObjectiveConfig,
    workspaceId?: string,
    source?: SolveSource,
  ): Promise<MultiObjectiveResult> {
    return request("/api/v2/solve/multi-objective", {
      method: "POST",
      params: buildSolveParams(workspaceId, source),
      body: JSON.stringify({ problem, config }),
      resolveAsync: true,
    });
  },

  getFavorites(): Promise<OrganizationModel[]> {
    return request("/api/v2/models/favorites");
  },

  addFavorite(modelId: string): Promise<void> {
    return request(`/api/v2/models/favorites/${modelId}`, { method: "POST" });
  },

  removeFavorite(modelId: string): Promise<void> {
    return request(`/api/v2/models/favorites/${modelId}`, { method: "DELETE" });
  },

  getRecents(params?: QueryParams): Promise<OrganizationModel[]> {
    return request("/api/v2/models/recents", { params });
  },

  getAdminAuthorAnalytics(period: string = "30d"): Promise<AdminAnalytics> {
    return request("/api/v2/admin/marketplace/author-analytics", {
      params: { period },
    });
  },

  // --- Author area: what I publish, how it performs, what people say ---

  getAuthorAnalyticsSummary(period: string = "30d"): Promise<AnalyticsSummary> {
    return request("/api/v2/author/analytics/summary", { params: { period } });
  },

  getAuthorAnalyticsTimeSeries(period: string = "30d"): Promise<AnalyticsTimeSeries> {
    return request("/api/v2/author/analytics/time-series", { params: { period } });
  },

  getAuthorAnalyticsGeo(period: string = "30d"): Promise<GeoDistribution> {
    return request("/api/v2/author/analytics/geo", { params: { period } });
  },

  getAuthorAnalyticsModels(period: string = "30d"): Promise<ModelPerformanceRow[]> {
    return request("/api/v2/author/analytics/models", { params: { period } });
  },

  getAuthorAnalyticsFunnel(period: string = "30d"): Promise<ConversionFunnel> {
    return request("/api/v2/author/analytics/funnel", { params: { period } });
  },

  getAuthorListings(): Promise<AuthorListingRow[]> {
    return request("/api/v2/author/listings");
  },

  getAuthorReviews(params?: { page?: number; page_size?: number }): Promise<AuthorReviews> {
    return request("/api/v2/author/reviews", { params });
  },

  getAuthorOnboardingStatus(): Promise<OnboardingStatus> {
    return request("/api/v2/author/onboarding/status");
  },

  unpublishModelProject(projectId: string): Promise<ModelCatalogItem> {
    return request(`/api/v2/projects/${projectId}/unpublish`, { method: "POST" });
  },

  republishModelProject(projectId: string): Promise<ModelCatalogItem> {
    return request(`/api/v2/projects/${projectId}/republish`, { method: "POST" });
  },

  requestVerification(): Promise<VerificationRequestStatus> {
    return request("/api/v2/author/verification/request", {
      method: "POST",
      body: JSON.stringify({}),
    });
  },

  getVerificationStatus(): Promise<VerificationRequestStatus | null> {
    return request("/api/v2/author/verification/status");
  },

  getNotificationPreferences(): Promise<NotificationPreferencesResponse> {
    return request("/api/v2/author/notifications/preferences");
  },

  updateNotificationPreference(data: {
    event_type: string;
    channel: string;
    enabled: boolean;
  }): Promise<NotificationPreferencesResponse> {
    return request("/api/v2/author/notifications/preferences", {
      method: "PUT",
      body: JSON.stringify(data),
    });
  },

  getAdminVerificationRequests(): Promise<AdminVerificationEntry[]> {
    return request("/api/v2/admin/marketplace/verification");
  },

  decideVerification(
    id: string,
    decision: { status: "approved" | "rejected"; admin_note?: string },
  ): Promise<{ status: string }> {
    return request(`/api/v2/admin/marketplace/verification/${id}/decide`, {
      method: "POST",
      body: JSON.stringify(decision),
    });
  },

  /** The user's live keys. A revoked key is dead and has nothing to act on, so it is not listed. */
  async getKeys(): Promise<APIKey[]> {
    const res = await request<PaginatedResponse<APIKey>>("/api/v2/keys/", {
      params: { is_active: true },
    });
    return res.items;
  },

  createKey(data: {
    name: string;
    description?: string;
    expires_days?: number;
  }): Promise<CreateKeyResponse> {
    return request("/api/v2/keys/", {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  deleteKey(id: string): Promise<void> {
    return request(`/api/v2/keys/${id}`, { method: "DELETE" });
  },

  getNotifications(params?: QueryParams): Promise<NotificationList> {
    return request("/api/v2/notifications", { params });
  },

  getUnreadCount(): Promise<{ unread_count: number }> {
    return request("/api/v2/notifications/unread-count");
  },

  markAsRead(id: string): Promise<void> {
    return request(`/api/v2/notifications/${id}/read`, { method: "POST" });
  },

  markAllAsRead(): Promise<void> {
    return request("/api/v2/notifications/read-all", { method: "POST" });
  },

  // P1.5 fusion: publishing pins a committed version of a ModelProject as its
  // marketplace listing (the id is the project id).
  publishModel(
    projectId: string,
    data: Record<string, unknown>,
  ): Promise<ModelCatalogItem> {
    return request(`/api/v2/projects/${projectId}/publish`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  getOrgProfile(orgId: string): Promise<OrgProfile> {
    return request(`/api/v2/organizations/${orgId}/public`);
  },

  /** One page of an author's published models. Fifty at a time; the author
   * profile's `total_models_published` says how many there are in all. */
  getOrgModels(orgId: string, page = 1, pageSize = 50): Promise<ModelCatalogItem[]> {
    return request(`/api/v2/organizations/${orgId}/models`, {
      params: { page, page_size: pageSize },
    });
  },

  updateOrgProfile(data: Record<string, unknown>): Promise<OrgProfile> {
    return request("/api/v2/organizations/profile", {
      method: "PATCH",
      body: JSON.stringify(data),
    });
  },

  getUserProfile(userId: string): Promise<UserProfile> {
    return request(`/api/v2/users/${userId}/public`);
  },

  updateUserProfile(data: Record<string, unknown>): Promise<UserProfile> {
    return request("/api/v2/users/profile", {
      method: "PATCH",
      body: JSON.stringify(data),
    });
  },

  getUserReviews(userId: string): Promise<Review[]> {
    return request(`/api/v2/users/${userId}/reviews`);
  },

  getCatalogReviews(
    catalogId: string,
    params?: QueryParams,
  ): Promise<ReviewList> {
    return request(`/api/v2/models/catalog/${catalogId}/reviews`, { params });
  },

  /**
   * Whether the signed-in user may review this model. `code` is the error code
   * a submit would be refused with (`review.requires_use`, …), so the page can
   * say it before the form is filled in.
   */
  getReviewEligibility(
    catalogId: string,
  ): Promise<{ can_review: boolean; code: string | null }> {
    return request(`/api/v2/models/catalog/${catalogId}/reviews/eligibility`);
  },

  createReview(
    catalogId: string,
    data: { rating: number; title?: string; comment?: string },
  ): Promise<Review> {
    return request(`/api/v2/models/catalog/${catalogId}/reviews`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  deleteReview(reviewId: string): Promise<void> {
    return request(`/api/v2/models/reviews/${reviewId}`, { method: "DELETE" });
  },

  reportReview(reviewId: string, data: { reason: string }): Promise<void> {
    return request(`/api/v2/models/reviews/${reviewId}/report`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  createBuilderDocument(
    name?: string,
    workspaceId?: string,
    signal?: AbortSignal,
  ): Promise<BuilderDocument> {
    return request("/api/v2/builder/", {
      method: "POST",
      body: JSON.stringify({ name: name ?? "Untitled Model" }),
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
      signal,
    });
  },

  listBuilderDocuments(
    workspaceId?: string,
  ): Promise<BuilderDocumentListItem[]> {
    return request("/api/v2/builder/", {
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
    });
  },

  getBuilderDocument(
    id: string,
    workspaceId?: string,
  ): Promise<BuilderDocument> {
    return request(`/api/v2/builder/${id}`, {
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
    });
  },

  updateBuilderDocument(
    id: string,
    data: BuilderDocumentUpdate,
    workspaceId?: string,
  ): Promise<BuilderDocument> {
    return request(`/api/v2/builder/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
    });
  },

  deleteBuilderDocument(id: string, workspaceId?: string): Promise<void> {
    return request(`/api/v2/builder/${id}`, {
      method: "DELETE",
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
    });
  },

  // ── ModelProject (first-class model entity; P1e) ────────────────────────
  createProject(
    body: {
      name?: string;
      description?: string;
      workspace_id?: string;
      /** Get your last never-saved blank back instead of one more. */
      reuse_blank?: boolean;
    },
    workspaceId?: string,
  ): Promise<ProjectRead> {
    return request("/api/v2/projects", {
      method: "POST",
      body: JSON.stringify(body),
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
    });
  },

  /** Seed a ModelProject from a template (P2 centralization). The backend
   * materializes the template via the existing engine and auto-commits v1. */
  createProjectFromTemplate(
    templateId: string,
    workspaceId?: string,
  ): Promise<ProjectRead> {
    return request(
      `/api/v2/projects/from-template/${encodeURIComponent(templateId)}`,
      {
        method: "POST",
        params: workspaceId ? { workspace_id: workspaceId } : undefined,
      },
    );
  },

  /** Seed a ModelProject from a published marketplace model (P2 centralization). */
  createProjectFromMarketplace(
    modelId: string,
    workspaceId?: string,
  ): Promise<ProjectRead> {
    return request(
      `/api/v2/projects/from-marketplace/${encodeURIComponent(modelId)}`,
      {
        method: "POST",
        params: workspaceId ? { workspace_id: workspaceId } : undefined,
      },
    );
  },

  getProject(id: string, workspaceId?: string): Promise<ProjectRead> {
    return request(`/api/v2/projects/${id}`, {
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
    });
  },

  /** Patch project metadata (name / description / status) — the rename path. */
  updateProject(
    id: string,
    body: { name?: string; description?: string; status?: string },
    workspaceId?: string,
  ): Promise<ProjectRead> {
    return request(`/api/v2/projects/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
    });
  },

  /** Soft-archive a project (hidden from the active list). Reversible via
   * `updateProject(id, { status: "active" })`. */
  archiveProject(id: string, workspaceId?: string): Promise<void> {
    return request<void>(`/api/v2/projects/${id}`, {
      method: "DELETE",
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
    });
  },

  /** Permanently delete an ARCHIVED project and its versions (irreversible).
   * The backend rejects this (409) unless the project is already archived. */
  deleteProjectPermanently(id: string, workspaceId?: string): Promise<void> {
    return request<void>(`/api/v2/projects/${id}`, {
      method: "DELETE",
      params: {
        permanent: true,
        ...(workspaceId ? { workspace_id: workspaceId } : {}),
      },
    });
  },

  listProjects(
    params?: {
      status?: string;
      q?: string;
      mine?: boolean;
      skip?: number;
      limit?: number;
    },
    workspaceId?: string,
  ): Promise<ProjectListItem[]> {
    return request("/api/v2/projects", {
      params: {
        // A project opened from "New model" and never saved is not a model yet.
        include_blank: false,
        ...params,
        ...(workspaceId ? { workspace_id: workspaceId } : {}),
      },
    });
  },

  getModelStats(id: string, workspaceId?: string): Promise<ModelStats> {
    return request(`/api/v2/projects/${id}/stats`, {
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
    });
  },

  /**
   * Executions for a project (newest first) — the server-side anchor for
   * RECONCILING a solve on workspace open: a running async run is re-attached by
   * its `celery_task_id`; a finished one becomes the "last run" summary.
   */
  getProjectExecutions(
    id: string,
    params?: { status?: string; limit?: number },
    workspaceId?: string,
  ): Promise<ProjectExecutionItem[]> {
    return request(`/api/v2/projects/${id}/executions`, {
      params: {
        ...params,
        ...(workspaceId ? { workspace_id: workspaceId } : {}),
      },
    });
  },

  /**
   * S7: server-side scenario solve — the backend compiles the project's persisted
   * JModel source against the named dataset and enqueues the async solve, so the
   * client sends a URL instead of a compiled problem (up to ~31MB pre-S7).
   * Compile failures surface as a 422 whose message is the structured compiler error.
   */
  solveProjectDataset(
    projectId: string,
    datasetId: string,
    solverName?: string,
    workspaceId?: string,
  ): Promise<AsyncTask> {
    return request(
      `/api/v2/projects/${projectId}/datasets/${datasetId}/solve`,
      {
        method: "POST",
        params: {
          ...(solverName ? { solver_name: solverName } : {}),
          ...(workspaceId ? { workspace_id: workspaceId } : {}),
        },
      },
    );
  },

  /** Replace the HEAD draft. `lockVersion` becomes the `If-Match` optimistic-concurrency token. */
  updateProjectDraft(
    id: string,
    body: DraftUpdateBody,
    lockVersion?: number,
    workspaceId?: string,
  ): Promise<ProjectRead> {
    return request(`/api/v2/projects/${id}/draft`, {
      method: "PUT",
      body: JSON.stringify(body),
      headers:
        lockVersion != null ? { "If-Match": String(lockVersion) } : undefined,
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
    });
  },

  commitProjectVersion(
    id: string,
    payload: { summary: string; body?: string },
    workspaceId?: string,
  ): Promise<ProjectVersionRead> {
    return request(`/api/v2/projects/${id}/commit`, {
      method: "POST",
      body: JSON.stringify(payload),
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
    });
  },

  listProjectVersions(
    id: string,
    params?: { skip?: number; limit?: number },
    workspaceId?: string,
  ): Promise<ProjectVersionSummary[]> {
    return request(`/api/v2/projects/${id}/versions`, {
      params: {
        ...params,
        ...(workspaceId ? { workspace_id: workspaceId } : {}),
      },
    });
  },

  getProjectVersion(
    id: string,
    versionId: string,
    workspaceId?: string,
  ): Promise<ProjectVersionRead> {
    return request(`/api/v2/projects/${id}/versions/${versionId}`, {
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
    });
  },

  diffProjectVersions(
    id: string,
    a: string,
    b: string,
    workspaceId?: string,
  ): Promise<ProjectVersionDiff> {
    return request(`/api/v2/projects/${id}/versions/${a}/diff/${b}`, {
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
    });
  },

  restoreProjectVersion(
    id: string,
    versionId: string,
    discardDraft?: boolean,
    workspaceId?: string,
  ): Promise<ProjectRead> {
    return request(`/api/v2/projects/${id}/versions/${versionId}/restore`, {
      method: "POST",
      params: {
        ...(discardDraft ? { discard_draft: true } : {}),
        ...(workspaceId ? { workspace_id: workspaceId } : {}),
      },
    });
  },

  /** List a project's datasets ("scenarios") — compact rows, no values (§8). */
  listProjectDatasets(id: string): Promise<ProjectDatasetSummary[]> {
    return request(`/api/v2/projects/${id}/datasets`);
  },

  /** Fetch one dataset with its full `data_json` values. */
  getProjectDataset(id: string, datasetId: string): Promise<ProjectDataset> {
    return request(`/api/v2/projects/${id}/datasets/${datasetId}`);
  },

  createProjectDataset(
    id: string,
    payload: {
      name: string;
      description?: string | null;
      data_json: Record<string, unknown>;
    },
  ): Promise<ProjectDataset> {
    return request(`/api/v2/projects/${id}/datasets`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateProjectDataset(
    id: string,
    datasetId: string,
    payload: {
      name?: string;
      description?: string | null;
      data_json?: Record<string, unknown>;
    },
  ): Promise<ProjectDataset> {
    return request(`/api/v2/projects/${id}/datasets/${datasetId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  },

  deleteProjectDataset(id: string, datasetId: string): Promise<void> {
    return request(`/api/v2/projects/${id}/datasets/${datasetId}`, {
      method: "DELETE",
    });
  },

  /** Parse a data file (.dat / .json / .csv) into a dataset PREVIEW (S2c) — nothing
   * is stored; the caller fills the editor and saves via the normal create. */
  async importProjectDataset(
    id: string,
    file: File,
    paramName?: string | null,
  ): Promise<DatasetImportPreview> {
    const doUpload = async (): Promise<Response> => {
      const formData = new FormData();
      formData.append("file", file);
      if (paramName) formData.append("param_name", paramName);
      return fetch(buildUrl(`/api/v2/projects/${id}/datasets/import`), {
        method: "POST",
        headers: { ...localeHeader(), ...authHeaders() }, // NO Content-Type — browser sets multipart boundary
        body: formData,
        credentials: "include",
      });
    };
    let res = await doUpload();
    if (res.status === 401) {
      await refreshOrEndSession();
      res = await doUpload();
    }
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      const detail = typeof body.detail === "string" ? body.detail : undefined;
      throw new ApiError(
        res.status,
        detail || `Import failed (${res.status})`,
        detail,
      );
    }
    return res.json();
  },

  /** The template catalog is paged (25 by default) since it grew past 100 entries.
   * Both template screens search and filter locally, so they take the whole
   * catalog in one call — the summaries are small now that the long descriptions
   * live only on the detail endpoint. */
  listTemplates(
    params: { page?: number; page_size?: number } = {},
  ): Promise<{ templates: TemplateSummary[]; total: number }> {
    return request("/api/v2/solve/templates", {
      params: { page_size: 200, ...params },
    });
  },

  getTemplate(templateId: string): Promise<Record<string, unknown>> {
    return request(`/api/v2/solve/templates/${templateId}`);
  },

  solveTemplate(
    templateId: string,
    input: Record<string, unknown>,
    workspaceId?: string,
  ): Promise<SolveResult> {
    return request(`/api/v2/solve/templates/${templateId}/solve`, {
      method: "POST",
      body: JSON.stringify(input),
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
      resolveAsync: true,
    });
  },

  previewModel(
    modelId: string,
    inputData: Record<string, unknown>,
  ): Promise<OptimizationProblem> {
    return request(`/api/v2/models/${modelId}/preview`, {
      method: "POST",
      body: JSON.stringify({ input_data: inputData }),
    });
  },

  previewTemplate(
    templateId: string,
    inputData?: Record<string, unknown>,
  ): Promise<OptimizationProblem> {
    return request(`/api/v2/solve/templates/${templateId}/preview`, {
      method: "POST",
      body: JSON.stringify(inputData ?? null),
    });
  },

  listVersions(
    documentId: string,
    params?: { limit?: number; skip?: number },
    workspaceId?: string,
  ): Promise<ModelVersionListItem[]> {
    // Trailing slash matches the backend collection route (@router.get("/")).
    // Without it FastAPI issues a 307 redirect that downgrades https→http behind
    // the proxy, which browsers block as mixed content. See createVersion below.
    return request(`/api/v2/builder/${documentId}/versions/`, {
      params: {
        ...params,
        ...(workspaceId ? { workspace_id: workspaceId } : {}),
      },
    });
  },

  getVersion(
    documentId: string,
    versionId: string,
    workspaceId?: string,
  ): Promise<ModelVersion> {
    return request(`/api/v2/builder/${documentId}/versions/${versionId}`, {
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
    });
  },

  createVersion(
    documentId: string,
    data: { canvas_json: Record<string, unknown> },
    workspaceId?: string,
  ): Promise<ModelVersion> {
    // Trailing slash matches the backend collection route (@router.post("/")) to
    // avoid the 307 redirect that downgrades https→http (mixed content) in prod.
    return request(`/api/v2/builder/${documentId}/versions/`, {
      method: "POST",
      body: JSON.stringify(data),
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
    });
  },

  promoteVersion(
    documentId: string,
    versionId: string,
    data: { version_name: string; version_description?: string },
    workspaceId?: string,
  ): Promise<ModelVersion> {
    return request(`/api/v2/builder/${documentId}/versions/${versionId}`, {
      method: "PATCH",
      body: JSON.stringify(data),
      params: workspaceId ? { workspace_id: workspaceId } : undefined,
    });
  },

  restoreVersion(
    documentId: string,
    versionId: string,
    data: { current_canvas_json: Record<string, unknown> },
    workspaceId?: string,
  ): Promise<{ checkpoint_id: string; document: BuilderDocument }> {
    return request(
      `/api/v2/builder/${documentId}/versions/${versionId}/restore`,
      {
        method: "POST",
        body: JSON.stringify(data),
        params: workspaceId ? { workspace_id: workspaceId } : undefined,
      },
    );
  },

  triggers: {
    list: (
      documentId?: string,
      workspaceId?: string,
    ): Promise<SolveTrigger[]> => {
      const params: QueryParams = {};
      if (documentId) params.document_id = documentId;
      if (workspaceId) params.workspace_id = workspaceId;
      return request<SolveTrigger[]>("/api/v2/triggers/", { params });
    },
    get: (triggerId: string, workspaceId?: string): Promise<SolveTrigger> =>
      request<SolveTrigger>(`/api/v2/triggers/${triggerId}`, {
        params: workspaceId ? { workspace_id: workspaceId } : undefined,
      }),
    create: (
      body: CreateTriggerRequest,
      workspaceId?: string,
    ): Promise<CreateTriggerResponse> =>
      request<CreateTriggerResponse>("/api/v2/triggers/", {
        method: "POST",
        body: JSON.stringify(body),
        params: workspaceId ? { workspace_id: workspaceId } : undefined,
      }),
    /**
     * Queue one run with the trigger's own settings, as the signed-in user.
     * Uses the session, never the trigger secret, which the page does not hold.
     */
    runNow: (
      triggerId: string,
      workspaceId?: string,
    ): Promise<{ run_id: string; status: string }> =>
      request<{ run_id: string; status: string }>(`/api/v2/triggers/${triggerId}/run`, {
        method: "POST",
        params: workspaceId ? { workspace_id: workspaceId } : undefined,
      }),
    update: (
      triggerId: string,
      body: UpdateTriggerRequest,
      workspaceId?: string,
    ): Promise<SolveTrigger> =>
      request<SolveTrigger>(`/api/v2/triggers/${triggerId}`, {
        method: "PATCH",
        body: JSON.stringify(body),
        params: workspaceId ? { workspace_id: workspaceId } : undefined,
      }),
    delete: (triggerId: string, workspaceId?: string): Promise<void> =>
      request<void>(`/api/v2/triggers/${triggerId}`, {
        method: "DELETE",
        params: workspaceId ? { workspace_id: workspaceId } : undefined,
      }),
    toggle: (
      triggerId: string,
      enabled: boolean,
      workspaceId?: string,
    ): Promise<SolveTrigger> =>
      request<SolveTrigger>(`/api/v2/triggers/${triggerId}/toggle`, {
        method: "POST",
        body: JSON.stringify({ enabled }),
        params: workspaceId ? { workspace_id: workspaceId } : undefined,
      }),
    runs: {
      list: (
        triggerId: string,
        page = 1,
        pageSize = 20,
        workspaceId?: string,
        /** Solver filter, search and sort, as `runListParams` builds them. */
        options?: QueryParams,
      ): Promise<{
        items: TriggerRun[];
        total: number;
        page: number;
        page_size: number;
      }> => {
        const params: QueryParams = {
          ...options,
          page: String(page),
          page_size: String(pageSize),
        };
        if (workspaceId) params.workspace_id = workspaceId;
        return request<{
          items: TriggerRun[];
          total: number;
          page: number;
          page_size: number;
        }>(`/api/v2/triggers/${triggerId}/runs`, { params });
      },
      get: (
        triggerId: string,
        runId: string,
        workspaceId?: string,
      ): Promise<TriggerRun> =>
        request<TriggerRun>(`/api/v2/triggers/${triggerId}/runs/${runId}`, {
          params: workspaceId ? { workspace_id: workspaceId } : undefined,
        }),
      rerun: (triggerId: string, runId: string): Promise<{ run_id: string }> =>
        request<{ run_id: string }>(
          `/api/v2/triggers/${triggerId}/runs/${runId}/rerun`,
          { method: "POST" },
        ),
    },
  },

  schedules: {
    /** The trigger's schedule, or null when it has none (the usual case). */
    get(triggerId: string): Promise<TriggerSchedule | null> {
      return request<TriggerSchedule | null>(`/api/v2/triggers/${triggerId}/schedule`);
    },
    create(
      triggerId: string,
      body: ScheduleCreateRequest,
    ): Promise<TriggerSchedule> {
      return request<TriggerSchedule>(
        `/api/v2/triggers/${triggerId}/schedule`,
        {
          method: "POST",
          body: JSON.stringify(body),
        },
      );
    },
    update(
      triggerId: string,
      body: ScheduleUpdateRequest,
    ): Promise<TriggerSchedule> {
      return request<TriggerSchedule>(
        `/api/v2/triggers/${triggerId}/schedule`,
        {
          method: "PATCH",
          body: JSON.stringify(body),
        },
      );
    },
    delete(triggerId: string): Promise<void> {
      return request<void>(`/api/v2/triggers/${triggerId}/schedule`, {
        method: "DELETE",
      });
    },
    validate(body: ScheduleCreateRequest): Promise<CronValidationResponse> {
      return request<CronValidationResponse>("/api/v2/schedules/validate", {
        method: "POST",
        body: JSON.stringify(body),
      });
    },
  },

  attachments: {
    async upload(conversationId: string, file: File): Promise<AttachmentInfo> {
      const doUpload = async (): Promise<Response> => {
        const formData = new FormData();
        formData.append("file", file);
        return fetch(
          buildUrl(`/api/v2/llm/conversations/${conversationId}/attachments`),
          {
            method: "POST",
            headers: { ...localeHeader(), ...authHeaders() }, // NO Content-Type — browser sets multipart boundary
            body: formData,
            credentials: "include",
          },
        );
      };

      let res = await doUpload();

      if (res.status === 401) {
        await refreshOrEndSession();
        res = await doUpload();
      }

      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        const detail =
          typeof body.detail === "string" ? body.detail : undefined;
        throw new ApiError(
          res.status,
          detail || `Upload failed (${res.status})`,
          detail,
        );
      }

      return res.json();
    },

    async remove(conversationId: string, attachmentId: string): Promise<void> {
      return request<void>(
        `/api/v2/llm/conversations/${conversationId}/attachments/${attachmentId}`,
        { method: "DELETE" },
      );
    },
  },

  fileImport: {
    async preview(file: File): Promise<FileImportPreviewResponse> {
      const doUpload = async (): Promise<Response> => {
        const formData = new FormData();
        formData.append("file", file);
        return fetch(buildUrl("/api/v2/solve/import/preview"), {
          method: "POST",
          headers: { ...localeHeader(), ...authHeaders() },
          body: formData,
          credentials: "include",
        });
      };

      let res = await doUpload();

      if (res.status === 401) {
        await refreshOrEndSession();
        res = await doUpload();
      }

      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        const detail =
          typeof body.detail === "string" ? body.detail : undefined;
        throw new ApiError(
          res.status,
          detail || `Preview failed (${res.status})`,
          detail,
        );
      }

      return res.json();
    },

    async import(file: File, solverName?: string): Promise<SolveResult> {
      const doUpload = async (): Promise<Response> => {
        const formData = new FormData();
        formData.append("file", file);
        if (solverName) {
          formData.append("solver_name", solverName);
        }
        return fetch(buildUrl("/api/v2/solve/import"), {
          method: "POST",
          headers: { ...localeHeader(), ...authHeaders() },
          body: formData,
          credentials: "include",
        });
      };

      let res = await doUpload();

      if (res.status === 401) {
        await refreshOrEndSession();
        res = await doUpload();
      }

      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        const detail =
          typeof body.detail === "string" ? body.detail : undefined;
        throw new ApiError(
          res.status,
          detail || `Import failed (${res.status})`,
          detail,
        );
      }

      // ADR-007 S5: a long import solve degrades to 202 — resolve it transparently
      // like the request()-based solve methods (this route uses a bespoke fetch).
      if (res.status === 202) {
        const envelope = (await res.json()) as AsyncSolveEnvelope;
        return awaitAsyncSolveResult<SolveResult>(envelope);
      }

      return res.json();
    },
  },

  fileExport: {
    async download(executionId: string, fmt: string): Promise<Blob> {
      const url = buildUrl(`/api/v2/solve/export/${executionId}/${fmt}`);
      const doFetch = async (): Promise<Response> =>
        fetch(url, {
          headers: { ...localeHeader(), ...authHeaders() },
          credentials: "include",
        });

      let res = await doFetch();

      if (res.status === 401) {
        await refreshOrEndSession();
        res = await doFetch();
      }

      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        const detail =
          typeof body.detail === "string" ? body.detail : undefined;
        throw new ApiError(
          res.status,
          detail || `Export failed (${res.status})`,
          detail,
        );
      }

      return res.blob();
    },

    /** Export a MODEL (no solve needed) in a standard format. fmt: mps|lp|cip|json. */
    async exportModel(
      problem: OptimizationProblem,
      fmt: string,
    ): Promise<Blob> {
      const url = buildUrl(`/api/v2/solve/export/model/${fmt}`);
      const doFetch = async (): Promise<Response> =>
        fetch(url, {
          method: "POST",
          headers: { "Content-Type": "application/json", ...localeHeader(), ...authHeaders() },
          credentials: "include",
          body: JSON.stringify(problem),
        });

      let res = await doFetch();

      if (res.status === 401) {
        await refreshOrEndSession();
        res = await doFetch();
      }

      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        const detail =
          typeof body.detail === "string" ? body.detail : undefined;
        throw new ApiError(
          res.status,
          detail || `Export failed (${res.status})`,
          detail,
        );
      }

      return res.blob();
    },
  },

  solveAnalytics: {
    getSummary(days = 30): Promise<SolveAnalyticsSummary> {
      return request(`/api/v2/solve/analytics/summary`, { params: { days } });
    },
    getTrends(
      days = 30,
      bucket: "day" | "week" = "day",
    ): Promise<SolveAnalyticsTrends> {
      return request(`/api/v2/solve/analytics/trends`, {
        params: { days, bucket },
      });
    },
    compare(ids: string[]): Promise<SolveAnalyticsCompare> {
      return request(`/api/v2/solve/analytics/compare`, {
        params: { ids: ids.join(",") },
      });
    },
  },

  createWorkspace(data: {
    name: string;
    description?: string;
  }): Promise<Workspace> {
    return request("/api/v2/workspaces/", {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  listWorkspaces(
    page?: number,
    limit?: number,
  ): Promise<PaginatedResponse<Workspace>> {
    return request("/api/v2/workspaces/", { params: { page, limit } });
  },

  getWorkspace(workspaceId: string): Promise<Workspace> {
    return request(`/api/v2/workspaces/${workspaceId}`);
  },

  updateWorkspace(
    workspaceId: string,
    data: { name?: string; description?: string },
  ): Promise<Workspace> {
    return request(`/api/v2/workspaces/${workspaceId}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    });
  },

  deleteWorkspace(workspaceId: string): Promise<void> {
    return request(`/api/v2/workspaces/${workspaceId}`, { method: "DELETE" });
  },

  listMembers(workspaceId: string): Promise<WorkspaceMember[]> {
    return request(`/api/v2/workspaces/${workspaceId}/members/`);
  },

  updateMemberRole(
    workspaceId: string,
    userId: string,
    role: WorkspaceRole,
  ): Promise<void> {
    return request(`/api/v2/workspaces/${workspaceId}/members/${userId}`, {
      method: "PATCH",
      body: JSON.stringify({ role }),
    });
  },

  leaveWorkspace(workspaceId: string): Promise<void> {
    return request(`/api/v2/workspaces/${workspaceId}/members/leave`, { method: "POST" });
  },

  removeMember(workspaceId: string, userId: string): Promise<void> {
    return request(`/api/v2/workspaces/${workspaceId}/members/${userId}`, {
      method: "DELETE",
    });
  },

  createEmailInvite(
    workspaceId: string,
    data: { email: string; role: WorkspaceRole },
  ): Promise<WorkspaceInvite> {
    return request(`/api/v2/workspaces/${workspaceId}/invites/email`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  createLinkInvite(
    workspaceId: string,
    data: { role: WorkspaceRole },
  ): Promise<{ invite_url: string; expires_at: string }> {
    return request(`/api/v2/workspaces/${workspaceId}/invites/link`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  /** What an invite leads to, without using it. Refuses what accepting would. */
  previewInvite(token: string): Promise<InvitePreview> {
    return request("/api/v2/workspaces/invites/preview", {
      method: "POST",
      body: JSON.stringify({ token }),
    });
  },

  acceptInvite(token: string): Promise<InviteAccepted> {
    return request("/api/v2/workspaces/invites/accept", {
      method: "POST",
      body: JSON.stringify({ token }),
    });
  },

  listInvites(workspaceId: string): Promise<WorkspaceInvite[]> {
    return request(`/api/v2/workspaces/${workspaceId}/invites/`);
  },

  revokeInvite(workspaceId: string, inviteId: string): Promise<void> {
    return request(`/api/v2/workspaces/${workspaceId}/invites/${inviteId}`, {
      method: "DELETE",
    });
  },

  listAuditLogs(
    workspaceId: string,
    params?: {
      action?: string;
      actor_id?: string;
      date_from?: string;
      date_to?: string;
      page?: number;
      limit?: number;
    },
  ): Promise<PaginatedResponse<AuditLogEntry>> {
    return request(`/api/v2/workspaces/${workspaceId}/audit/`, { params });
  },

  getGuidance(): Promise<GuidanceState> {
    return request("/api/v2/guidance");
  },

  updateGuidance(update: GuidanceUpdate): Promise<GuidanceState> {
    return request("/api/v2/guidance", {
      method: "PATCH",
      body: JSON.stringify(update),
    });
  },

  admin: {
    getStats(): Promise<AdminStats> {
      return request("/api/v2/admin/stats");
    },

    // Admin lists answer with `pages`, not `total_pages` — see
    // AdminListResponse. Typing them as PaginatedResponse made four pages read
    // a field the server never sends.
    getOrganizations(
      params?: QueryParams,
    ): Promise<AdminListResponse<Organization>> {
      return request("/api/v2/admin/organizations", { params });
    },

    createOrganization(data: Record<string, unknown>): Promise<Organization> {
      return request("/api/v2/admin/organizations", {
        method: "POST",
        body: JSON.stringify(data),
      });
    },

    updateOrganization(
      id: string,
      data: Record<string, unknown>,
    ): Promise<Organization> {
      return request(`/api/v2/admin/organizations/${id}`, {
        method: "PATCH",
        body: JSON.stringify(data),
      });
    },

    deleteOrganization(id: string): Promise<void> {
      return request(`/api/v2/admin/organizations/${id}`, { method: "DELETE" });
    },

    verifyOrg(id: string): Promise<void> {
      return request(`/api/v2/admin/organizations/${id}/verify`, {
        method: "POST",
      });
    },

    unverifyOrg(id: string): Promise<void> {
      return request(`/api/v2/admin/organizations/${id}/verify`, {
        method: "DELETE",
      });
    },

    getOrganizationOverview(id: string): Promise<AdminOrganizationOverview> {
      return request(`/api/v2/admin/organizations/${id}/overview`);
    },

    getUsers(params?: QueryParams): Promise<AdminListResponse<User>> {
      return request("/api/v2/admin/users", { params });
    },

    createUser(data: Record<string, unknown>): Promise<User> {
      return request("/api/v2/admin/users", {
        method: "POST",
        body: JSON.stringify(data),
      });
    },

    updateUser(id: string, data: Record<string, unknown>): Promise<User> {
      return request(`/api/v2/admin/users/${id}`, {
        method: "PATCH",
        body: JSON.stringify(data),
      });
    },

    deleteUser(id: string): Promise<void> {
      return request(`/api/v2/admin/users/${id}`, { method: "DELETE" });
    },

    /** Send the "choose your password" invitation again. */
    sendInvitation(id: string): Promise<{ sent: boolean; email: string }> {
      return request(`/api/v2/admin/users/${id}/invitation`, { method: "POST" });
    },

    getApiKeys(params?: QueryParams): Promise<AdminListResponse<APIKey>> {
      return request("/api/v2/admin/api-keys", { params });
    },

    createApiKey(data: Record<string, unknown>): Promise<APIKey> {
      return request("/api/v2/admin/api-keys", {
        method: "POST",
        body: JSON.stringify(data),
      });
    },

    toggleApiKey(id: string): Promise<APIKey> {
      return request(`/api/v2/admin/api-keys/${id}/toggle`, {
        method: "PATCH",
      });
    },

    deleteApiKey(id: string): Promise<void> {
      return request(`/api/v2/admin/api-keys/${id}`, { method: "DELETE" });
    },

    getModels(
      params?: QueryParams,
    ): Promise<AdminListResponse<ModelCatalogItem>> {
      return request("/api/v2/admin/models", { params });
    },

    updateModelVisibility(id: string, isPublic: boolean): Promise<void> {
      return request(
        `/api/v2/admin/models/${id}/visibility?is_public=${isPublic}`,
        {
          method: "PATCH",
        },
      );
    },

    updateModel(id: string, data: Record<string, unknown>): Promise<void> {
      return request(`/api/v2/admin/models/${id}`, {
        method: "PATCH",
        body: JSON.stringify(data),
      });
    },

    getExecutions(
      params?: QueryParams,
    ): Promise<AdminListResponse<ModelExecution>> {
      return request("/api/v2/admin/executions", { params });
    },

    getReportedReviews(): Promise<Review[]> {
      return request("/api/v2/admin/reviews/reported");
    },

    deleteReview(id: string): Promise<void> {
      return request(`/api/v2/admin/reviews/${id}`, { method: "DELETE" });
    },

    updateReviewVisibility(id: string, visible: boolean): Promise<void> {
      return request(
        `/api/v2/admin/reviews/${id}/visibility?visible=${visible}`,
        {
          method: "PATCH",
        },
      );
    },

    getSettingsRegistry(): Promise<SettingsRegistryResponse> {
      return request("/api/v2/admin/settings/registry");
    },
    getSettingsValues(category?: string): Promise<SettingsValuesResponse> {
      const params = category ? { category } : undefined;
      return request("/api/v2/admin/settings/values", { params });
    },
    updateSettings(
      updates: Record<string, string>,
    ): Promise<SettingsUpdateResponse> {
      return request("/api/v2/admin/settings/values", {
        method: "PUT",
        body: JSON.stringify({ updates }),
      });
    },
    resetSetting(
      key: string,
    ): Promise<{ value: string; env_default: string | null }> {
      return request(`/api/v2/admin/settings/reset/${key}`, { method: "POST" });
    },
    getSettingsAudit(params?: {
      page?: number;
      page_size?: number;
      category?: string;
      changed_by?: string;
    }): Promise<SettingsAuditLogResponse> {
      return request("/api/v2/admin/settings/audit", { params });
    },
  },
};
