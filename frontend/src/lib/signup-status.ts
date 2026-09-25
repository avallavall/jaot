import { cache } from "react";

const BACKEND_URL =
  process.env.API_PROXY_URL ?? process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";

/**
 * Whether this instance takes new accounts, asked on the server.
 *
 * The public pages link to /signup from six places. With registration closed,
 * each of them ended on "Registration is currently closed". The pages now ask
 * first and offer "Sign in" instead.
 *
 * Any failure reads as "open". That is how the pages behaved before, and the
 * signup page still asks for itself before it draws the form.
 *
 * `cache` lets the layout (footer) and the page share one request per render.
 */
export const fetchSignupOpen = cache(async (): Promise<boolean> => {
  try {
    const res = await fetch(`${BACKEND_URL}/api/v2/auth/signup/status`, {
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    if (!res.ok) return true;
    const data = (await res.json()) as { enabled?: unknown };
    return data.enabled !== false;
  } catch {
    return true;
  }
});
