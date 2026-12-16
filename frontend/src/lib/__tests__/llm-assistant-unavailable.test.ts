/**
 * # CONTRACT-TEST: an assistant that stays down is not reported as a hiccup.
 *
 * With no credit, no key or a refused key the page said "temporarily
 * unavailable, try again in a moment", for as long as it took somebody to fix
 * the account. Everybody now reads that retrying will not help, and an
 * administrator also reads what to check.
 */
import { describe, expect, it } from "vitest";
import { preStreamErrorCode, resolveErrorKey } from "../llm-event-codes";
import ca from "../../../messages/ca.json";
import de from "../../../messages/de.json";
import en from "../../../messages/en.json";
import es from "../../../messages/es.json";
import fr from "../../../messages/fr.json";

const refusal = (status: number, reason: string) =>
  new Response(JSON.stringify({ detail: { error: "ai_error", reason } }), { status });

function text(messages: { builder: object }, key: string): unknown {
  return key
    .split(".")
    .reduce<unknown>((node, part) => (node as Record<string, unknown>)?.[part], messages.builder);
}

describe("an assistant that is down until somebody fixes it", () => {
  it.each([
    [502, "assistant_unavailable"],
    [503, "llm_not_configured"],
  ])("reads a %i with reason %s as unavailable, not as a hiccup", async (status, reason) => {
    expect(await preStreamErrorCode(refusal(status, reason))).toBe("assistant_unavailable");
  });

  it("still reads a passing failure as a hiccup", async () => {
    expect(await preStreamErrorCode(refusal(502, "service_unavailable"))).toBe(
      "service_unavailable",
    );
  });

  it("tells an administrator what to check, and nobody else", () => {
    const everybody = resolveErrorKey("assistant_unavailable");
    const admin = resolveErrorKey("assistant_unavailable", true);
    expect(admin).not.toBe(everybody);
    // The rest of the errors are the same for an administrator.
    expect(resolveErrorKey("service_unavailable", true)).toBe(
      resolveErrorKey("service_unavailable"),
    );
  });

  it.each(Object.entries({ en, es, ca, fr, de }))("has both texts in %s", (_locale, messages) => {
    const everybody = text(messages, resolveErrorKey("assistant_unavailable"));
    const admin = text(messages, resolveErrorKey("assistant_unavailable", true));
    expect(everybody).toEqual(expect.any(String));
    // Billing is the administrator's business.
    expect(everybody).not.toMatch(/Anthropic/);
    expect(admin).toMatch(/Anthropic/);
  });
});
