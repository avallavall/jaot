/**
 * Read the token in a reset-password link before showing the form.
 *
 * The page showed the full form for any `?token=`: a link cut short by an
 * email program, or no link at all, and the visitor typed a new password twice
 * before learning the link was broken. This checks the shape only. The server
 * still decides whether the token is valid.
 *
 * The token is a JWT. Its middle part is plain JSON and carries no secret: the
 * type ("reset", or "invite" for an account an administrator created) and the
 * expiry time.
 */

export type LinkTokenKind = "reset" | "invite";

export type LinkTokenState =
  /** No token in the link, or one that cannot be read. */
  | { status: "incomplete" }
  /** A readable token whose time is up. */
  | { status: "expired"; kind: LinkTokenKind }
  | { status: "usable"; kind: LinkTokenKind };

const KINDS: readonly LinkTokenKind[] = ["reset", "invite"];

function decodeSegment(segment: string): unknown {
  const base64 = segment.replace(/-/g, "+").replace(/_/g, "/");
  const padded = base64 + "=".repeat((4 - (base64.length % 4)) % 4);
  const bytes = Uint8Array.from(atob(padded), (c) => c.charCodeAt(0));
  return JSON.parse(new TextDecoder().decode(bytes));
}

export function readLinkToken(
  token: string | null | undefined,
  now: number = Date.now(),
): LinkTokenState {
  if (!token) return { status: "incomplete" };
  const parts = token.split(".");
  if (parts.length !== 3 || parts.some((part) => part.length === 0)) {
    return { status: "incomplete" };
  }
  let payload: unknown;
  try {
    payload = decodeSegment(parts[1]);
  } catch {
    return { status: "incomplete" };
  }
  if (typeof payload !== "object" || payload === null) return { status: "incomplete" };
  const { type, exp } = payload as { type?: unknown; exp?: unknown };
  if (typeof type !== "string" || !KINDS.includes(type as LinkTokenKind)) {
    return { status: "incomplete" };
  }
  const kind = type as LinkTokenKind;
  if (typeof exp === "number" && exp * 1000 <= now) return { status: "expired", kind };
  return { status: "usable", kind };
}
