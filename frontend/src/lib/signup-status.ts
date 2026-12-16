import { connection } from "next/server";
import { sharedRead } from "@/lib/shared-read";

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
 * The answer is shared by every page for a second: see shared-read.ts.
 */
const readSignupOpen = sharedRead({
  read: async () => {
    const res = await fetch(`${BACKEND_URL}/api/v2/auth/signup/status`, {
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    if (!res.ok) throw new Error(`signup status answered ${res.status}`);
    const data = (await res.json()) as { enabled?: unknown };
    return data.enabled !== false;
  },
  fallback: true,
  ttlMs: 1_000,
});

export async function fetchSignupOpen(): Promise<boolean> {
  // The uncached fetch used to mark these pages as rendered per request. A
  // shared answer makes no fetch most of the time, and without this the build
  // would freeze the page with whatever it found then.
  await connection();
  return readSignupOpen();
}
