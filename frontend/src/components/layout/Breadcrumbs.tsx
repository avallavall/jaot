"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { ChevronRight, Home } from "lucide-react";
import { routing } from "@/i18n/routing";
import { useAuth } from "@/contexts/AuthContext";

/**
 * Segment-to-translation-key mapping for human-readable breadcrumb names.
 * Falls back to the raw segment if not found (see {@link breadcrumbLabel}).
 */
const SEGMENT_KEYS: Record<string, string> = {
  solve: "breadcrumbs.solve",
  studio: "breadcrumbs.studio",
  compare: "breadcrumbs.compare",
  import: "breadcrumbs.import",
  platform: "breadcrumbs.platform",
  publish: "breadcrumbs.publish",
  workspace: "breadcrumbs.workspace",
  marketplace: "breadcrumbs.marketplace",
  admin: "breadcrumbs.admin",
  triggers: "breadcrumbs.triggers",
  builder: "breadcrumbs.builder",
  catalog: "breadcrumbs.catalog",
  models: "breadcrumbs.models",
  profile: "breadcrumbs.profile",
  templates: "breadcrumbs.templates",
  audit: "breadcrumbs.audit",
  team: "breadcrumbs.team",
  settings: "breadcrumbs.settings",
  chat: "breadcrumbs.chat",
  workspaces: "breadcrumbs.workspaces",
  organizations: "breadcrumbs.organizations",
  users: "breadcrumbs.users",
  executions: "breadcrumbs.executions",
  reviews: "breadcrumbs.reviews",
  favorites: "breadcrumbs.favorites",
  "api-keys": "breadcrumbs.apiKeys",
  new: "breadcrumbs.new",
  "ai-assistant": "breadcrumbs.aiAssistant",
  "multi-objective": "breadcrumbs.multiObjective",
  analytics: "breadcrumbs.analytics",
  "author-analytics": "breadcrumbs.authorAnalytics",
  verification: "breadcrumbs.verification",
  create: "breadcrumbs.create",
  custom: "breadcrumbs.custom",
  "my-profile": "breadcrumbs.myProfile",
  docs: "breadcrumbs.docs",
  licenses: "breadcrumbs.licenses",
  history: "breadcrumbs.history",
};

/**
 * Labels for a whole path, where one segment names different pages. The admin
 * page under `analytics` is "Feature Analytics", and the solve page under the
 * same word is "Solve Analytics". The breadcrumb called both "Feature Analytics",
 * so the solve page carried two different titles.
 */
const PATH_KEYS: Record<string, string> = {
  "solve/analytics": "breadcrumbs.solveAnalytics",
};

/**
 * An id or a code, not a word: it has a digit or an underscore in it.
 * `exe_1848fe…`, `trg_e91c…`, `mpr_…` and every uuid match.
 */
function looksLikeId(segment: string): boolean {
  return /[0-9_]/.test(segment);
}

/**
 * The label for a path segment that has no translation.
 *
 * Capitalising it turned the ids in the path into "Exe_1848fe…" and
 * "Trg_e91c…", which are not ids anyone can search for. An id is shown as it
 * is; a plain word still gets a capital letter.
 */
export function breadcrumbLabel(segment: string): string {
  let decoded = segment;
  try {
    decoded = decodeURIComponent(segment);
  } catch {
    // A malformed escape: show the segment as it came.
  }
  if (looksLikeId(decoded)) return decoded;
  return decoded.charAt(0).toUpperCase() + decoded.slice(1);
}

/**
 * Auto-generating breadcrumb navigation from URL pathname.
 *
 * Returns null on root path ("/") and top-level pages (single segment like "/solve").
 * Renders accessible nav > ol > li structure with proper ARIA attributes.
 */
export function Breadcrumbs() {
  const pathname = usePathname();
  const locale = useLocale();
  const t = useTranslations("common");
  // A workspace page's segment is the workspace id. It was printed capitalized,
  // "Wks_3273a900…", in every locale. The page makes the workspace it shows the
  // active one, so its name is known here.
  const { activeWorkspaceId, activeWorkspaceName } = useAuth();

  // Split, remove empty segments, and filter out the locale prefix
  const locales: readonly string[] = routing.locales;
  const allSegments = pathname.split("/").filter(Boolean);
  const segments = allSegments[0] && locales.includes(allSegments[0])
    ? allSegments.slice(1)
    : allSegments;

  // Return null for root or top-level pages (redundant with sidebar)
  if (segments.length <= 1) {
    return null;
  }

  const getLabel = (segment: string, index: number): string => {
    if (activeWorkspaceName && segment === activeWorkspaceId) {
      return activeWorkspaceName;
    }
    const pathKey = PATH_KEYS[segments.slice(0, index + 1).join("/")];
    if (pathKey) {
      return t(pathKey);
    }
    const key = SEGMENT_KEYS[segment];
    if (key) {
      return t(key);
    }
    return breadcrumbLabel(segment);
  };

  return (
    <nav aria-label="Breadcrumb" className="mb-4">
      <ol className="flex items-center gap-1.5 text-sm text-muted-foreground">
        <li className="flex items-center">
          <Link
            href="/"
            className="hover:text-foreground transition-colors"
            aria-label={t("breadcrumbs.home")}
          >
            <Home className="h-4 w-4" />
          </Link>
        </li>

        {segments.map((segment, index) => {
          const pathPrefix = locale === routing.defaultLocale ? "" : `/${locale}`;
          const href = pathPrefix + "/" + segments.slice(0, index + 1).join("/");
          const isLast = index === segments.length - 1;
          const label = getLabel(segment, index);

          return (
            <li key={href} className="flex items-center gap-1.5">
              <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
              {isLast ? (
                <span
                  className="text-foreground font-medium truncate max-w-[200px]"
                  aria-current="page"
                >
                  {label}
                </span>
              ) : (
                <Link
                  href={href}
                  className="hover:text-foreground transition-colors hover:underline"
                >
                  {label}
                </Link>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
