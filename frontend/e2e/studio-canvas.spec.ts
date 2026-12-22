import { test, expect, type Locator, type Page } from "@playwright/test";
import { interceptGuidanceApi } from "./helpers/dismiss-wizard";
import { createBlankProject } from "./helpers/studio-project";

/**
 * Editing a model by hand on the studio canvas: the palette, the context menu
 * and the properties panel, against the real backend.
 */

const NAV = 20_000;

const nodes = (page: Page): Locator => page.locator(".react-flow__node");
const variables = (page: Page): Locator => page.locator(".react-flow__node-variable");

/** Right-click the canvas and pick "add variable" or "add constraint". */
async function addFromMenu(page: Page, kind: RegExp, x: number, y: number): Promise<void> {
  const before = await nodes(page).count();
  await page.locator(".react-flow__pane").click({ button: "right", position: { x, y } });
  await page.getByRole("menuitem").filter({ hasText: kind }).click();
  await expect(nodes(page)).toHaveCount(before + 1);
}

test.describe("Studio canvas", () => {
  test.beforeEach(async ({ page }) => {
    await interceptGuidanceApi(page);
    await createBlankProject(page);
    // A blank model holds its objective and nothing else.
    await expect(nodes(page)).toHaveCount(1, { timeout: NAV });
  });

  test("a variable dragged from the palette lands on the canvas", async ({ page }) => {
    await page
      .locator('[draggable="true"]')
      .filter({ hasText: /variable/i })
      .first()
      .dragTo(page.locator(".react-flow__pane"), { targetPosition: { x: 150, y: 120 } });

    await expect(variables(page)).toHaveCount(1);
  });

  test("the context menu adds variables and constraints", async ({ page }) => {
    await addFromMenu(page, /variable/i, 120, 100);
    await addFromMenu(page, /variable/i, 320, 100);
    await addFromMenu(page, /constraint/i, 120, 320);

    await expect(variables(page)).toHaveCount(2);
    await expect(page.locator(".react-flow__node-constraint")).toHaveCount(1);
  });

  test("the properties panel renames a variable and sets its bounds", async ({ page }) => {
    await addFromMenu(page, /variable/i, 120, 100);
    const variable = variables(page).first();
    await variable.click();

    await page.locator("input.font-mono").first().fill("production_quantity");
    const bounds = page.locator('input[type="number"]');
    await bounds.first().fill("0");
    await bounds.nth(1).fill("100");

    await expect(variable.getByText("production_quantity")).toBeVisible();
    await expect(variable.getByText("[0, 100]")).toBeVisible();
  });

  test("the objective shows its sense while selected, and nothing once deselected", async ({
    page,
  }) => {
    await page.locator(".react-flow__node-objective").click();
    const sense = page.getByRole("combobox").filter({ hasText: /minimize|maximize/i });
    await expect(sense).toBeVisible();

    await page.locator(".react-flow__pane").click({ position: { x: 20, y: 20 } });
    await expect(sense).toHaveCount(0);
  });
});
