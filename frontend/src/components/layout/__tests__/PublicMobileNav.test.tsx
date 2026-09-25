/**
 * The public header's menu for narrow screens.
 *
 * At 390 px the header hid Marketplace and Docs and showed no menu button
 * (full-site browser test, 2026-09-25). The menu carries the same two links
 * the wide header shows, and it is hidden from `sm` up, where those links fit.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React from "react";

vi.mock("next-intl", () => ({
  useTranslations: (ns: string) => (key: string) => `${ns}.${key}`,
}));

vi.mock("next/link", () => ({
  default: ({ children, href, ...rest }: { children: React.ReactNode; href: string }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

import { PublicMobileNav } from "../PublicMobileNav";

describe("the public header menu on a phone", () => {
  it("is a named button that only narrow screens show", () => {
    render(<PublicMobileNav />);

    const button = screen.getByRole("button", { name: "public.nav.menu" });
    expect(button).toHaveClass("sm:hidden");
    expect(button).toHaveAttribute("aria-expanded", "false");
  });

  it("opens on the same links the wide header shows", async () => {
    const user = userEvent.setup();
    render(<PublicMobileNav />);

    const button = screen.getByRole("button", { name: "public.nav.menu" });
    await user.click(button);

    // Radix hides the rest of the page from assistive tech while the menu is
    // open, so the button is read from the reference taken before the click.
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(await screen.findByRole("menuitem", { name: "public.nav.marketplace" })).toHaveAttribute(
      "href",
      "/marketplace",
    );
    expect(screen.getByRole("menuitem", { name: "public.nav.docs" })).toHaveAttribute(
      "href",
      "/docs/getting-started/introduction",
    );
  });

  it("closes on Escape", async () => {
    const user = userEvent.setup();
    render(<PublicMobileNav />);

    await user.click(screen.getByRole("button", { name: "public.nav.menu" }));
    await screen.findByRole("menuitem", { name: "public.nav.docs" });
    await user.keyboard("{Escape}");

    expect(screen.queryByRole("menuitem", { name: "public.nav.docs" })).not.toBeInTheDocument();
  });
});
