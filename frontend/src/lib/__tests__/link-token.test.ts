import { describe, it, expect } from "vitest";
import { readLinkToken } from "../link-token";

/** A token shaped like the API's: header.payload.signature, base64url. */
function token(payload: Record<string, unknown>): string {
  const encode = (value: unknown) =>
    btoa(JSON.stringify(value)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  return `${encode({ alg: "HS256", typ: "JWT" })}.${encode(payload)}.c2lnbmF0dXJl`;
}

const NOW = Date.UTC(2026, 8, 25, 12, 0, 0);
const IN_AN_HOUR = NOW / 1000 + 3600;
const AN_HOUR_AGO = NOW / 1000 - 3600;

describe("readLinkToken", () => {
  it.each([
    ["no token", null],
    ["an empty token", ""],
    ["the word null", "null"],
    ["a token cut in half", token({ type: "reset", exp: IN_AN_HOUR }).slice(0, 40)],
    ["two parts only", "abc.def"],
    ["a payload that is not JSON", "abc.bm90IGpzb24.sig"],
  ])("calls %s incomplete", (_label, value) => {
    expect(readLinkToken(value, NOW)).toEqual({ status: "incomplete" });
  });

  it("calls a token of another kind incomplete", () => {
    expect(readLinkToken(token({ type: "access", exp: IN_AN_HOUR }), NOW)).toEqual({
      status: "incomplete",
    });
  });

  it("reads a usable reset link", () => {
    expect(readLinkToken(token({ type: "reset", exp: IN_AN_HOUR }), NOW)).toEqual({
      status: "usable",
      kind: "reset",
    });
  });

  it("reads an invitation", () => {
    expect(readLinkToken(token({ type: "invite", exp: IN_AN_HOUR }), NOW)).toEqual({
      status: "usable",
      kind: "invite",
    });
  });

  it.each(["reset", "invite"] as const)("says when a %s link has expired", (kind) => {
    expect(readLinkToken(token({ type: kind, exp: AN_HOUR_AGO }), NOW)).toEqual({
      status: "expired",
      kind,
    });
  });
});
