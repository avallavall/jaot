import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";

vi.mock("next-intl", () => ({
  useTranslations: () => {
    const t = (key: string) => key;
    t.rich = (key: string) => key;
    return t;
  },
}));
vi.mock("next/link", () => ({
  default: ({ children }: { children: React.ReactNode }) => <a>{children}</a>,
}));

import { CookieConsent } from "../CookieConsent";
import { CONSENT_KEY, getConsent } from "@/lib/cookie-consent";

describe("CookieConsent", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("shows the notice with one button to a first-time visitor", () => {
    render(<CookieConsent />);

    expect(screen.getByText("cookie.message")).toBeInTheDocument();
    expect(screen.getAllByRole("button")).toHaveLength(1);
  });

  it("hides the notice and remembers it after the visitor confirms", () => {
    render(<CookieConsent />);

    fireEvent.click(screen.getByRole("button", { name: "cookie.acknowledge" }));

    expect(screen.queryByText("cookie.message")).not.toBeInTheDocument();
    expect(getConsent()?.essential).toBe(true);
    // Nothing about analytics is stored: there is no such choice.
    expect(window.localStorage.getItem(CONSENT_KEY)).not.toContain("analytics");
  });

  it("stays hidden for a visitor who answered the old accept-or-reject banner", () => {
    window.localStorage.setItem(
      CONSENT_KEY,
      JSON.stringify({ essential: true, analytics: false, timestamp: "2026-09-25T00:00:00.000Z" }),
    );

    render(<CookieConsent />);

    expect(screen.queryByText("cookie.message")).not.toBeInTheDocument();
  });

  it("shows the notice again when the stored value is not a valid answer", () => {
    window.localStorage.setItem(CONSENT_KEY, "{not json");

    render(<CookieConsent />);

    expect(screen.getByText("cookie.message")).toBeInTheDocument();
  });
});
