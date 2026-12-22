import { test, expect } from "@playwright/test";
import { createBlankProject, deleteProject } from "./helpers/studio-project";
import { interceptGuidanceApi } from "./helpers/dismiss-wizard";

/**
 * E2E tests for the auto-generating Breadcrumbs component.
 *
 * Runs against the real authenticated backend (chromium project storageState
 * from global.setup.ts). Auth is provided via the user.json cookie — no API
 * mocking. See plan 11-05 (P11-REFACTOR-10).
 *
 * Covers visibility (hidden on top-level, shown on nested), navigation,
 * ARIA accessibility, and the studio workspace, which fills the screen.
 */

test.describe("Breadcrumbs Visibility", () => {
  // chromium project storageState (user.json) provides auth automatically —
  // no test.use({ storageState }) override needed.

  test("no breadcrumbs on /studio (top-level page)", async ({ page }) => {
    await page.goto("/studio");
    await page.waitForSelector("aside", { timeout: 15_000 });
    const breadcrumbNav = page.locator('nav[aria-label="Breadcrumb"]');
    await expect(breadcrumbNav).not.toBeVisible();
  });

  test("no breadcrumbs on /workspace (top-level page)", async ({ page }) => {
    await page.goto("/workspace");
    await page.waitForSelector("aside", { timeout: 15_000 });
    const breadcrumbNav = page.locator('nav[aria-label="Breadcrumb"]');
    await expect(breadcrumbNav).not.toBeVisible();
  });

  test("breadcrumbs visible on /workspace/profile (nested page)", async ({ page }) => {
    await page.goto("/workspace/profile");
    await page.waitForSelector("aside", { timeout: 15_000 });
    const breadcrumbNav = page.locator('nav[aria-label="Breadcrumb"]');
    await expect(breadcrumbNav).toBeVisible();
    await expect(breadcrumbNav.getByText("Workspace")).toBeVisible();
    await expect(breadcrumbNav.getByText("Profile")).toBeVisible();
  });

  // Admin pages require special auth mock (requireAdmin flag on ProtectedRoute).
  // The admin layout renders its own sidebar config and needs a full admin auth session.
  // These are tested indirectly through the admin E2E suite.
  test("no breadcrumbs on /admin (top-level page)", async ({ page }) => {
    await page.goto("/admin");
    // Admin requires special auth; if sidebar renders, check no breadcrumbs
    const sidebar = page.locator("aside");
    const sidebarVisible = await sidebar.isVisible().catch(() => false);
    if (sidebarVisible) {
      const breadcrumbNav = page.locator('nav[aria-label="Breadcrumb"]');
      await expect(breadcrumbNav).not.toBeVisible();
    } else {
      // Admin auth gate - page didn't fully render, skip assertion
      test.skip();
    }
  });

  test("breadcrumbs visible on /workspace/api-keys (nested page)", async ({ page }) => {
    await page.goto("/workspace/api-keys");
    await page.waitForSelector("aside", { timeout: 15_000 });
    const breadcrumbNav = page.locator('nav[aria-label="Breadcrumb"]');
    await expect(breadcrumbNav).toBeVisible({ timeout: 10_000 });
    await expect(breadcrumbNav.getByText("Workspace")).toBeVisible();
    await expect(breadcrumbNav.getByText("API Keys")).toBeVisible();
  });

  test("no breadcrumbs on /marketplace (top-level page)", async ({ page }) => {
    await page.goto("/marketplace");
    await page.waitForSelector("aside", { timeout: 15_000 });
    const breadcrumbNav = page.locator('nav[aria-label="Breadcrumb"]');
    await expect(breadcrumbNav).not.toBeVisible();
  });

  test("no breadcrumbs on /triggers (top-level page)", async ({ page }) => {
    await page.goto("/triggers");
    await page.waitForSelector("aside", { timeout: 15_000 });
    const breadcrumbNav = page.locator('nav[aria-label="Breadcrumb"]');
    await expect(breadcrumbNav).not.toBeVisible();
  });

  test("breadcrumbs visible on /solve/favorites (nested page)", async ({ page }) => {
    await page.goto("/solve/favorites");
    await page.waitForSelector("aside", { timeout: 15_000 });
    const breadcrumbNav = page.locator('nav[aria-label="Breadcrumb"]');
    await expect(breadcrumbNav).toBeVisible({ timeout: 10_000 });
    await expect(breadcrumbNav.getByText("Solve")).toBeVisible();
    await expect(breadcrumbNav.getByText("Favorites")).toBeVisible();
  });

  test("breadcrumbs visible on /solve/executions (nested page)", async ({ page }) => {
    await page.goto("/solve/executions");
    await page.waitForSelector("aside", { timeout: 15_000 });
    const breadcrumbNav = page.locator('nav[aria-label="Breadcrumb"]');
    await expect(breadcrumbNav).toBeVisible({ timeout: 10_000 });
    await expect(breadcrumbNav.getByText("Solve")).toBeVisible();
    await expect(breadcrumbNav.getByText("Executions")).toBeVisible();
  });
});

test.describe("Breadcrumbs Navigation", () => {
  test("clicking breadcrumb link navigates to parent on /workspace/profile", async ({ page }) => {
    await page.goto("/workspace/profile");
    await page.waitForSelector("aside", { timeout: 15_000 });
    const breadcrumbNav = page.locator('nav[aria-label="Breadcrumb"]');
    await breadcrumbNav.getByRole("link", { name: "Workspace" }).click();
    await expect(page).toHaveURL(/\/workspace$/);
  });

  test("clicking breadcrumb link navigates to parent on /solve/favorites", async ({ page }) => {
    await page.goto("/solve/favorites");
    await page.waitForSelector("aside", { timeout: 15_000 });
    const breadcrumbNav = page.locator('nav[aria-label="Breadcrumb"]');
    await breadcrumbNav.getByRole("link", { name: "Solve" }).click();
    // P1.5 fusion: the /solve parent redirects to the studio.
    await expect(page).toHaveURL(/\/studio$/);
  });

  test("Home link navigates to /", async ({ page }) => {
    await page.goto("/solve/favorites");
    await page.waitForSelector("aside", { timeout: 15_000 });
    const breadcrumbNav = page.locator('nav[aria-label="Breadcrumb"]');
    await breadcrumbNav.getByRole("link", { name: "Home" }).click();
    await expect(page).toHaveURL(/\/$/);
  });
});

test.describe("Breadcrumbs Accessibility", () => {
  test("nav has aria-label Breadcrumb", async ({ page }) => {
    await page.goto("/solve/favorites");
    await page.waitForSelector("aside", { timeout: 15_000 });
    const breadcrumbNav = page.locator('nav[aria-label="Breadcrumb"]');
    await expect(breadcrumbNav).toBeVisible();
  });

  test("contains ol element for list semantics", async ({ page }) => {
    await page.goto("/solve/favorites");
    await page.waitForSelector("aside", { timeout: 15_000 });
    const breadcrumbNav = page.locator('nav[aria-label="Breadcrumb"]');
    const ol = breadcrumbNav.locator("ol");
    await expect(ol).toBeVisible();
  });

  test("last item has aria-current=page", async ({ page }) => {
    await page.goto("/solve/favorites");
    await page.waitForSelector("aside", { timeout: 15_000 });
    const breadcrumbNav = page.locator('nav[aria-label="Breadcrumb"]');
    const currentItem = breadcrumbNav.locator('[aria-current="page"]');
    await expect(currentItem).toBeVisible();
    await expect(currentItem).toHaveText("Favorites");
  });

  test("separators have aria-hidden=true", async ({ page }) => {
    await page.goto("/solve/favorites");
    await page.waitForSelector("aside", { timeout: 15_000 });
    const breadcrumbNav = page.locator('nav[aria-label="Breadcrumb"]');
    const hiddenSeparators = breadcrumbNav.locator('[aria-hidden="true"]');
    // At least 2 separators (after Home, after Solve)
    expect(await hiddenSeparators.count()).toBeGreaterThanOrEqual(2);
  });
});

test.describe("Studio pages", () => {
  test("breadcrumbs visible on /studio/templates (nested, sidebar layout)", async ({ page }) => {
    await page.goto("/studio/templates");
    await page.waitForSelector("aside", { timeout: 15_000 });
    const breadcrumbNav = page.locator('nav[aria-label="Breadcrumb"]');
    await expect(breadcrumbNav).toBeVisible();
    await expect(breadcrumbNav.getByText("Studio")).toBeVisible();
    await expect(breadcrumbNav.getByText("Templates")).toBeVisible();
  });

  test("a model opens full-screen, with no breadcrumbs over the canvas", async ({ page }) => {
    await interceptGuidanceApi(page);
    const projectId = await createBlankProject(page);

    try {
      await expect(page.getByTestId("studio-name-input")).toBeVisible({ timeout: 15_000 });
      await expect(page.locator('nav[aria-label="Breadcrumb"]')).toHaveCount(0);
    } finally {
      await deleteProject(page, projectId);
    }
  });
});
