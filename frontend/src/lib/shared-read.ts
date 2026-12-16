/**
 * One answer from the API, shared by every page this server renders.
 *
 * The public pages ask the API a few questions that have the same answer for
 * every visitor: is registration open, is there an announcement, is the site in
 * maintenance. Each render asked again, so the number of requests to the API
 * grew with the number of visitors, and a slow API held every one of those
 * renders in memory until it answered. On 2026-12-15 a crawler did that: the API
 * ran out of connections, the renders waiting for it filled the heap, and the
 * frontend crashed.
 *
 * With this, one request is in flight at a time whatever the traffic. An answer
 * older than `ttlMs` is asked for again, and the page waits `PATIENCE_MS` for the
 * new one: enough for an API that works, so an administrator's change shows at
 * the next load. An API that is slower than that gets the last answer instead of
 * a page that waits.
 */
const PATIENCE_MS = 500;

interface SharedReadOptions<T> {
  /** Fetch the answer. May throw: the last answer, or `fallback`, stands. */
  read: () => Promise<T>;
  /** The answer until the first read works. */
  fallback: T;
  /** How long an answer is served without asking again. */
  ttlMs: number;
}

export function sharedRead<T>({ read, fallback, ttlMs }: SharedReadOptions<T>): () => Promise<T> {
  let last: { value: T; expiresAt: number } | null = null;
  let inFlight: Promise<T> | null = null;
  /** `inFlight`, or the last answer once patience runs out. */
  let soonest: Promise<T> | null = null;

  const refresh = async (): Promise<T> => {
    let value: T;
    try {
      value = await read();
    } catch {
      // Remembered like an answer. Otherwise every visitor of an API that is
      // down would wait for it to time out again.
      value = last ? last.value : fallback;
    }
    last = { value, expiresAt: Date.now() + ttlMs };
    inFlight = soonest = null;
    return value;
  };

  return () => {
    if (last && Date.now() < last.expiresAt) return Promise.resolve(last.value);
    if (!inFlight) {
      inFlight = refresh();
      if (last) {
        const stale = last.value;
        // One timer for everybody who arrives during this request.
        soonest = Promise.race([
          inFlight,
          new Promise<T>((resolve) => setTimeout(() => resolve(stale), PATIENCE_MS)),
        ]);
      }
    }
    return soonest ?? inFlight;
  };
}
