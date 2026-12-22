import path from "path";
import { test, expect } from "@playwright/test";
import { TriggersPage } from "./pages/triggers.page";
import { interceptGuidanceApi } from "./helpers/dismiss-wizard";
import {
  commitVersion,
  createBlankProject,
  deleteProject,
  seedDraft,
} from "./helpers/studio-project";

/**
 * Cron Scheduling E2E Tests (Phase 67-03 → promoted to real backend, Phase 11).
 *
 * Tests the trigger detail page schedule tab and run history tab against the
 * real Docker backend — no page.route().fulfill() calls.
 *
 * Seed chain (beforeAll):
 *   the studio launcher                            → model project
 *   PUT draft + POST commit                        → a version of it
 *   POST /api/v2/triggers                          → trigger (pins that version)
 *
 * Cleanup chain (afterAll):
 *   DELETE /api/v2/triggers/{trigger_id}
 *   DELETE /api/v2/projects/{project_id}
 *
 * Auth: chromium project storageState (user.json from global.setup.ts).
 * Run history: new trigger has 0 runs — tests assert empty state (no seeding endpoint).
 */

const BASE_URL = process.env.BASE_URL || "http://localhost:3000";

let createdTriggerId: string | null = null;
let createdProjectId: string | null = null;

/** Wait for Next.js hydration */
async function waitForHydration(page: import("@playwright/test").Page) {
  await page.waitForLoadState("networkidle").catch(() => {});
  await page.waitForLoadState("domcontentloaded");
}

test.describe("Cron Scheduling E2E", () => {
  test.beforeAll(async ({ browser }) => {
    const context = await browser.newContext({
      storageState: path.join(__dirname, ".auth/user.json"),
    });
    const page = await context.newPage();

    try {
      // Step 1: a model in the studio, with a version a trigger can pin
      await interceptGuidanceApi(page);
      createdProjectId = await createBlankProject(page);
      await seedDraft(page, createdProjectId);
      const versionId = await commitVersion(page, createdProjectId);

      // Step 2: Create a trigger
      // Trailing slash matters: the canonical route is POST /triggers/ and the
      // FastAPI slash-redirect points at the Docker-internal hostname (http://api:8001),
      // which is unresolvable from the host running Playwright
      const triggerResp = await page.request.post(`${BASE_URL}/api/v2/triggers/`, {
        data: {
          name: "e2e-cron-schedule-test",
          description: "Created by cron.spec.ts — auto-deleted",
          model_project_id: createdProjectId,
          model_project_version_id: versionId,
          webhook_url: "https://example.com/e2e-webhook",
        },
      });
      await expect(triggerResp, `trigger failed: ${triggerResp.status()}`).toBeOK();
      const trigger = (await triggerResp.json()) as { id: string };
      createdTriggerId = trigger.id;
    } finally {
      await context.close();
    }
  });

  test.afterAll(async ({ browser }) => {
    if (!createdTriggerId && !createdProjectId) return;

    const context = await browser.newContext({
      storageState: path.join(__dirname, ".auth/user.json"),
    });
    const page = await context.newPage();

    try {
      if (createdTriggerId) {
        await page.request.delete(`${BASE_URL}/api/v2/triggers/${createdTriggerId}`);
        createdTriggerId = null;
      }
      if (createdProjectId) {
        await deleteProject(page, createdProjectId);
        createdProjectId = null;
      }
    } finally {
      await context.close();
    }
  });

  test("displays schedule tab and shows empty schedule state", async ({ page }) => {
    test.skip(!createdTriggerId, "Trigger seeding failed in beforeAll");

    const triggers = new TriggersPage(page);
    await triggers.goto(createdTriggerId!);
    await waitForHydration(page);

    await triggers.openScheduleTab();

    // A freshly-created trigger has no schedule — real backend returns 404 on GET schedule
    await expect(triggers.setupScheduleButton).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText(/no schedule configured/i)).toBeVisible({ timeout: 10_000 });
  });

  test("shows empty state when no schedule exists", async ({ page }) => {
    test.skip(!createdTriggerId, "Trigger seeding failed in beforeAll");

    const triggers = new TriggersPage(page);
    await triggers.goto(createdTriggerId!);
    await waitForHydration(page);

    await triggers.openScheduleTab();

    await expect(triggers.setupScheduleButton).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText(/no schedule configured/i)).toBeVisible({ timeout: 10_000 });
  });

  test("creates a new schedule with day and time selection", async ({ page }) => {
    test.skip(!createdTriggerId, "Trigger seeding failed in beforeAll");

    const triggers = new TriggersPage(page);
    await triggers.goto(createdTriggerId!);
    await waitForHydration(page);

    await triggers.openScheduleTab();

    // Click "Set up schedule" to show the form
    await triggers.setupScheduleButton.click();

    // Wait for the schedule form to appear
    await expect(triggers.saveButton).toBeVisible({ timeout: 10_000 });

    // Select days using the DayOfWeekPicker
    const monButton = page.locator("button[aria-pressed]").filter({ hasText: /Mon/i });
    const wedButton = page.locator("button[aria-pressed]").filter({ hasText: /Wed/i });
    const friButton = page.locator("button[aria-pressed]").filter({ hasText: /Fri/i });

    await monButton.click();
    await wedButton.click();
    await friButton.click();

    // Interact with hour select (Radix Select component)
    const hourTrigger = page.getByRole("combobox").first();
    await hourTrigger.click();

    const hourOption = page.getByRole("option", { name: "10:00" });
    await hourOption.waitFor({ state: "visible", timeout: 5_000 }).catch(() => {});
    if (await hourOption.isVisible()) {
      await hourOption.click();
    } else {
      await page.keyboard.press("Escape");
    }

    // Click Save — real backend validates cron expression and creates the schedule
    await triggers.saveButton.click();

    // After save, backend created the schedule — UI transitions to enabled view
    await expect(page.getByText(/schedule enabled/i).first()).toBeVisible({ timeout: 10_000 });
  });

  test("toggles schedule enable/disable", async ({ page }) => {
    test.skip(!createdTriggerId, "Trigger seeding failed in beforeAll");

    const triggers = new TriggersPage(page);
    await triggers.goto(createdTriggerId!);
    await waitForHydration(page);

    await triggers.openScheduleTab();

    // The trigger may or may not have a schedule from a prior test run.
    // Ensure a schedule exists before testing the toggle. isVisible() does not
    // wait, so first wait for the tab to show one state or the other.
    const scheduleEnabled = page.getByText(/schedule enabled/i).first();
    await expect(triggers.setupScheduleButton.or(scheduleEnabled).first()).toBeVisible({
      timeout: 10_000,
    });
    const hasSetupButton = await triggers.setupScheduleButton.isVisible();

    // In a parallel run this test gets its own trigger, with no schedule yet.
    // The form needs at least one day before it saves.
    if (hasSetupButton) {
      await triggers.setupScheduleButton.click();
      await expect(triggers.saveButton).toBeVisible({ timeout: 10_000 });
      await page.locator("button[aria-pressed]").filter({ hasText: /Mon/i }).click();
      await triggers.saveButton.click();
      await expect(page.getByText(/schedule enabled/i).first()).toBeVisible({ timeout: 10_000 });
    }

    // Verify schedule is enabled
    await expect(page.getByText(/schedule enabled/i).first()).toBeVisible({ timeout: 10_000 });

    // Click "Disable schedule" — real backend PATCH disables it
    await triggers.disableToggle.click();

    await expect(page.getByText(/schedule paused/i).first()).toBeVisible({ timeout: 10_000 });
  });

  test("shows empty run history when trigger has no runs", async ({ page }) => {
    test.skip(!createdTriggerId, "Trigger seeding failed in beforeAll");

    const triggers = new TriggersPage(page);
    await triggers.goto(createdTriggerId!);
    await waitForHydration(page);

    await triggers.openRunHistoryTab();

    // A freshly-created trigger has 0 runs — real backend returns empty list
    await expect(page.getByText(/no runs yet/i)).toBeVisible({ timeout: 10_000 });
  });
});
