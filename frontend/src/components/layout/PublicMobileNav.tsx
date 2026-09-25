"use client";

import Link from "next/link";
import { Menu } from "lucide-react";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

/**
 * The header's page links on a narrow screen.
 *
 * Below the `sm` breakpoint the public header hides Marketplace and Docs to
 * make room. At 390 px a phone visitor had no menu, and reached those pages
 * only through the footer (full-site browser test, 2026-09-25). Radix gives
 * the button its expanded state, keyboard focus and Escape to close.
 */
export function PublicMobileNav() {
  const t = useTranslations("public.nav");

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" className="sm:hidden" aria-label={t("menu")}>
          <Menu className="h-5 w-5" aria-hidden />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem asChild>
          <Link href="/marketplace">{t("marketplace")}</Link>
        </DropdownMenuItem>
        <DropdownMenuItem asChild>
          <Link href="/docs/getting-started/introduction">{t("docs")}</Link>
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
