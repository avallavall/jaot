import { describe, it, expect, beforeEach } from "vitest";
import { clearSessionHint, hasSessionHint } from "../session-hint";

describe("session hint", () => {
  beforeEach(() => {
    document.cookie = "jaot_session=; Max-Age=0; path=/";
    document.cookie = "jaot_session_other=; Max-Age=0; path=/";
  });

  it("is absent in a browser that never signed in", () => {
    expect(hasSessionHint()).toBe(false);
  });

  it("is seen when the API set it", () => {
    document.cookie = "jaot_session=1; path=/";
    expect(hasSessionHint()).toBe(true);
  });

  it("is not confused with a cookie whose name starts the same way", () => {
    document.cookie = "jaot_session_other=1; path=/";
    expect(hasSessionHint()).toBe(false);
  });

  it("is gone once cleared", () => {
    document.cookie = "jaot_session=1; path=/";
    clearSessionHint();
    expect(hasSessionHint()).toBe(false);
  });
});
