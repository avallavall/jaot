/**
 * # CONTRACT-TEST: visitors do not multiply into API requests, and a slow API
 * does not hold their pages.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { sharedRead } from "../shared-read";

describe("sharedRead", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("asks once for a crowd that arrives together", async () => {
    let answer: (value: string) => void = () => {};
    const read = vi.fn(() => new Promise<string>((resolve) => (answer = resolve)));
    const get = sharedRead({ read, fallback: "none", ttlMs: 1000 });

    const crowd = Array.from({ length: 500 }, () => get());
    expect(read).toHaveBeenCalledTimes(1);
    answer("open");

    expect(new Set(await Promise.all(crowd))).toEqual(new Set(["open"]));
  });

  it("gives the new answer at once when the API is quick", async () => {
    const read = vi.fn().mockResolvedValueOnce("on").mockResolvedValueOnce("off");
    const get = sharedRead({ read, fallback: "none", ttlMs: 1000 });
    await get();
    vi.advanceTimersByTime(1001);
    expect(await get()).toBe("off");
  });

  it("shows the last answer after half a second when the API is slow", async () => {
    const read = vi
      .fn<() => Promise<string>>()
      .mockResolvedValueOnce("first")
      .mockReturnValueOnce(new Promise(() => {}));
    const get = sharedRead({ read, fallback: "none", ttlMs: 1000 });
    await get();

    vi.advanceTimersByTime(1001);

    const crowd = Array.from({ length: 100 }, () => get());
    await vi.advanceTimersByTimeAsync(500);
    expect(new Set(await Promise.all(crowd))).toEqual(new Set(["first"]));

    // The request is still open, and nobody waits for it any more.
    expect(await get()).toBe("first");
    expect(read).toHaveBeenCalledTimes(2);
  });

  it("falls back once, not per visitor, while the API is down", async () => {
    const read = vi.fn().mockRejectedValue(new Error("down"));
    const get = sharedRead({ read, fallback: "open", ttlMs: 1000 });

    expect(await get()).toBe("open");
    expect(await get()).toBe("open");
    expect(read).toHaveBeenCalledTimes(1);
  });

  it("keeps the last good answer when a later read fails, and asks again after", async () => {
    const read = vi
      .fn()
      .mockResolvedValueOnce("good")
      .mockRejectedValueOnce(new Error("down"))
      .mockResolvedValueOnce("better");
    const get = sharedRead({ read, fallback: "none", ttlMs: 1000 });
    await get();
    vi.advanceTimersByTime(1001);
    expect(await get()).toBe("good");
    vi.advanceTimersByTime(1001);
    expect(await get()).toBe("better");
  });
});
