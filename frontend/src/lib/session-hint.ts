/**
 * The session hint: a cookie that says "this browser has a session".
 *
 * The session cookies are httpOnly, so a page cannot see them. It used to ask
 * `/auth/me` on every page load to find out, and an anonymous visitor paid for
 * that with three failing calls (`/auth/me`, `/auth/refresh`, `/auth/me`) and
 * three red console errors on every public page.
 *
 * The API sets `jaot_session=1` next to the session cookies (sign-in, refresh,
 * the first `/auth/me` of an older session) and clears it with them (sign-out,
 * account deletion, a refused refresh). Its value is always "1": it carries no
 * secret, only the fact.
 */

export const SESSION_HINT_COOKIE = "jaot_session";

/** True when the browser holds the session hint. */
export function hasSessionHint(): boolean {
  if (typeof document === "undefined") return false;
  return document.cookie
    .split(";")
    .some((part) => part.trim().startsWith(`${SESSION_HINT_COOKIE}=`));
}

/**
 * Remove the hint once the page knows the session is over.
 *
 * The API clears it too. This covers the cases where its answer never arrives,
 * such as a sign-out request that fails on the network.
 */
export function clearSessionHint(): void {
  if (typeof document === "undefined") return;
  const secure = window.location.protocol === "https:" ? "; Secure" : "";
  document.cookie = `${SESSION_HINT_COOKIE}=; Max-Age=0; path=/; SameSite=Lax${secure}`;
}
