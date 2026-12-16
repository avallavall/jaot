/**
 * Resilient server-side fetch for SSR pages whose visible content is rendered
 * client-side and whose SSR fetch only feeds SEO metadata + JSON-LD.
 *
 * Three outcomes, deliberately distinct:
 *   - `ok`        — got the resource; use it for rich metadata / JSON-LD.
 *   - `notFound`  — backend said 404; the caller should `notFound()` so the
 *                   URL returns a real HTTP 404 and gets de-indexed.
 *   - `unavailable` — transient infra failure (rate-limit 429, 5xx, network).
 *                   The caller must NOT 500 and must NOT 404: render the
 *                   client component with generic metadata so the page still
 *                   serves a 200 and the browser loads the data itself.
 *
 * Why this exists: the marketplace SSR fetches hit the backend over the
 * internal network from a single container IP, so they share one anonymous
 * per-IP rate-limit bucket. A burst (crawler, Lighthouse, fast browsing)
 * trips a 429, which previously became a hard 500 on the model page and a
 * spurious 404 on the author page. A 200 with client-loaded content beats
 * both. Transient statuses get a short bounded retry first.
 */

export type SsrFetchResult<T> =
  | { status: "ok"; data: T }
  | { status: "notFound" }
  | { status: "unavailable" };

// Statuses worth a brief retry — they signal "try again", not "wrong request".
const TRANSIENT_STATUSES = new Set([429, 500, 502, 503, 504]);

/** How long a page waits for the API before it renders without its answer. */
const SSR_TIMEOUT_MS = 5_000;

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

interface SsrFetchOptions {
  /** ISR revalidation window in seconds (passed to Next's fetch cache). */
  revalidate?: number;
  /** Number of extra attempts after the first on a transient failure. */
  retries?: number;
  /** Base backoff in ms; attempt N waits backoffMs * N. */
  backoffMs?: number;
  /** Label for SSR-log lines so failures are greppable. */
  label?: string;
}

/**
 * Marks a request as coming from a server-side render rather than from a reader.
 *
 * The API cannot work this out on its own. It used to infer it — no forwarding
 * header from a private address means internal traffic — but Next's own `/api/*`
 * rewrite proxy adds only `x-forwarded-host` and never `X-Forwarded-For`, so on
 * any deployment where the browser reaches the API *through* Next (the default
 * compose, any self-host without Caddy in front of `/api`) a real reader's call
 * is indistinguishable from an SSR one. Saying it outright works everywhere.
 *
 * A caller who forges this header only excludes itself from an author's view
 * counts. It grants nothing: rate limiting does not read it.
 */
export const SSR_REQUEST_HEADERS: Readonly<Record<string, string>> = { "X-JAOT-SSR": "1" };

/**
 * Fetch JSON for an SSR page, classifying the outcome for graceful SEO degradation.
 * Never throws — a thrown SSR fetch is exactly what turns a backend hiccup into a 500.
 */
export async function ssrJsonFetch<T>(
  url: string,
  { revalidate = 60, retries = 1, backoffMs = 200, label = "ssrJsonFetch" }: SsrFetchOptions = {},
): Promise<SsrFetchResult<T>> {
  for (let attempt = 0; attempt <= retries; attempt++) {
    let res: Response;
    try {
      res = await fetch(url, {
        next: { revalidate },
        headers: SSR_REQUEST_HEADERS,
        // A page nobody can finish is memory nobody gets back. The content is
        // loaded by the browser anyway: without this answer only the metadata
        // is generic.
        signal: AbortSignal.timeout(SSR_TIMEOUT_MS),
      });
    } catch (err) {
      // Network-level failure (proxy down, DNS, connection reset).
      if (attempt < retries) {
        await sleep(backoffMs * (attempt + 1));
        continue;
      }
      console.error(`[${label}] fetch failed`, {
        url,
        error: err instanceof Error ? err.message : String(err),
      });
      return { status: "unavailable" };
    }

    if (res.status === 404) return { status: "notFound" };

    if (res.ok) {
      try {
        return { status: "ok", data: (await res.json()) as T };
      } catch (err) {
        console.error(`[${label}] JSON parse failed`, {
          url,
          error: err instanceof Error ? err.message : String(err),
        });
        return { status: "unavailable" };
      }
    }

    if (TRANSIENT_STATUSES.has(res.status) && attempt < retries) {
      await sleep(backoffMs * (attempt + 1));
      continue;
    }

    console.error(`[${label}] non-ok response`, { url, status: res.status });
    return { status: "unavailable" };
  }

  return { status: "unavailable" };
}
