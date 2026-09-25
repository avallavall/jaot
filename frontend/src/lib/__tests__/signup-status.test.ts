/**
 * `fetchSignupOpen` decides whether the public pages offer "Create account" or
 * "Sign in". Only an explicit `enabled: false` closes the links. Any failure
 * keeps them open, because the signup page checks again before it draws.
 */
import { describe, it, expect, vi, afterEach } from "vitest";

import { fetchSignupOpen } from "../signup-status";

function respond(body: unknown, ok = true): void {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({ ok, json: () => Promise.resolve(body) }),
  );
}

describe("fetchSignupOpen", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("reads closed registration as closed", async () => {
    respond({ enabled: false });
    expect(await fetchSignupOpen()).toBe(false);
  });

  it("reads open registration as open", async () => {
    respond({ enabled: true });
    expect(await fetchSignupOpen()).toBe(true);
  });

  it("asks the public signup status endpoint without caching", async () => {
    respond({ enabled: true });
    await fetchSignupOpen();
    const [url, init] = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls[0];
    expect(String(url)).toMatch(/\/api\/v2\/auth\/signup\/status$/);
    expect(init).toMatchObject({ cache: "no-store" });
  });

  it("keeps the links open when the API answers with an error", async () => {
    respond({ detail: "boom" }, false);
    expect(await fetchSignupOpen()).toBe(true);
  });

  it("keeps the links open when the API cannot be reached", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fetch failed")));
    expect(await fetchSignupOpen()).toBe(true);
  });

  it("keeps the links open when the answer has no flag", async () => {
    respond({});
    expect(await fetchSignupOpen()).toBe(true);
  });
});
