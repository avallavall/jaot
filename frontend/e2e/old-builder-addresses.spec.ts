import { test, expect } from "@playwright/test";
import { interceptGuidanceApi } from "./helpers/dismiss-wizard";

/**
 * The visual builder that came before the studio is gone. Its addresses stay in
 * bookmarks and in saved runs: each one has to open the studio, in the language
 * it was written in, and a run made there has to stay readable.
 */

const NAV = 20_000;

const ADDRESSES: Array<[old: string, now: string]> = [
  ["/builder", "/studio"],
  ["/builder/new", "/studio"],
  ["/builder/bld_c2c0fa9fef2e6188", "/studio"],
  ["/builder/bld_c2c0fa9fef2e6188/chat", "/studio"],
  ["/builder/ai-assistant", "/studio"],
  ["/builder/templates", "/studio/templates"],
  ["/builder/templates/official_knapsack", "/studio/templates?q=knapsack"],
  ["/es/builder", "/es/studio"],
  ["/es/builder/bld_c2c0fa9fef2e6188/chat", "/es/studio"],
  ["/ca/builder/templates/official_knapsack", "/ca/studio/templates?q=knapsack"],
];

test.describe("Addresses of the old builder", () => {
  test.beforeEach(async ({ page }) => {
    await interceptGuidanceApi(page);
  });

  for (const [old, now] of ADDRESSES) {
    test(`${old} opens ${now}`, async ({ page }) => {
      await page.goto(old);

      await expect(page).toHaveURL(new URL(now, page.url()).href, { timeout: NAV });
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: NAV });
    });
  }

  test("the address of a template opens the gallery on its card", async ({ page }) => {
    await page.goto("/builder/templates/official_knapsack");

    await expect(page.getByTestId("use-template-knapsack")).toBeVisible({ timeout: NAV });
    expect(await page.locator('[data-testid^="use-template-"]').count()).toBeLessThan(10);
  });

  test("a run made in the old builder is listed and opens, with no link to the builder", async ({
    page,
  }) => {
    const solved = await page.request.post(
      "/api/v2/solve?origin=visual_builder&source_kind=builder_document&source_id=bld_gone",
      {
        data: {
          name: "e2e_old_builder_run",
          variables: [{ name: "x", type: "continuous", lower_bound: 0, upper_bound: 5 }],
          objective: { sense: "maximize", expression: "x" },
          constraints: [],
        },
      },
    );
    await expect(solved, `solve failed: ${solved.status()}`).toBeOK();
    const { execution_id: executionId } = (await solved.json()) as { execution_id: string };

    await page.goto("/solve/executions");
    await expect(page.locator("table").getByText("Visual builder").first()).toBeVisible({
      timeout: NAV,
    });
    await expect(page.locator('a[href*="/builder"]')).toHaveCount(0);

    await page.goto(`/solve/executions/${executionId}`);
    await expect(page.getByText(executionId).first()).toBeVisible({ timeout: NAV });
    await expect(page.locator('a[href*="/builder"]')).toHaveCount(0);
  });
});
