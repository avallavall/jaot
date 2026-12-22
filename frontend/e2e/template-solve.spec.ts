import { test, expect, type Page } from "@playwright/test";
import { interceptGuidanceApi } from "./helpers/dismiss-wizard";

/**
 * Does a card of the gallery solve once it is in the studio?
 *
 * `tests/test_template_solve.py` proves that the generator behind each template
 * builds a model with a solution. It cannot prove that the gallery offers the
 * card, that "Use" fills a project with that model, or that the studio solves it
 * with no console error and no 5xx. These are templates whose generator was
 * rewritten, one per kind of change.
 */

const NAV_TIMEOUT = 20_000;
const SOLVE_TIMEOUT = 60_000;

const TEMPLATES = [
  "property_portfolio",
  "mine_production_scheduling",
  "wastewater_treatment_allocation",
  "drug_distribution",
  "inventory_optimization",
  "emission_reduction_planning",
  "warehouse_slotting",
  "public_facility_location",
  "train_timetabling",
  "tournament_scheduling",
  "job_shop_scheduling",
] as const;

/** What the browser or the server complained about while the page was open. */
function watchForProblems(page: Page): string[] {
  const problems: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") problems.push(`console: ${msg.text().slice(0, 200)}`);
  });
  page.on("pageerror", (err) => problems.push(`pageerror: ${String(err).slice(0, 200)}`));
  page.on("response", (res) => {
    if (res.status() >= 500) problems.push(`${res.status()} ${res.url()}`);
  });
  return problems;
}

test.describe("A template solves in the studio", () => {
  test.beforeEach(async ({ page }) => {
    await interceptGuidanceApi(page);
    await page.addInitScript(() => {
      window.localStorage.setItem(
        "jaot_cookie_consent",
        JSON.stringify({ essential: true, analytics: false, timestamp: new Date().toISOString() }),
      );
    });
  });

  for (const templateId of TEMPLATES) {
    test(`${templateId}: use it from the gallery and solve it`, async ({ page }) => {
      const problems = watchForProblems(page);
      await page.goto("/studio/templates");
      await page.getByTestId("studio-templates-search").fill(templateId);
      await page.getByTestId(`use-template-${templateId}`).click();
      await page.waitForURL(/\/studio\/mp_[A-Za-z0-9]+\/build/, { timeout: NAV_TIMEOUT });

      await page.getByTestId("studio-tab-solve").click();
      const run = page.getByTestId("studio-solve-run");
      await expect(run).toBeEnabled({ timeout: NAV_TIMEOUT });
      await run.click();
      await expect(
        page.getByTestId("studio-solve-done"),
        `${templateId}: the solve did not finish`,
      ).toBeVisible({ timeout: SOLVE_TIMEOUT });

      const drawer = page.getByRole("dialog");
      if (!(await drawer.isVisible())) await page.getByTestId("studio-solve-done").click();
      await expect(
        drawer.getByText("OPTIMAL", { exact: true }),
        `${templateId}: the solve was not optimal`,
      ).toBeVisible({ timeout: 10_000 });
      await expect(drawer.locator(".tabular-nums.font-bold").first()).toHaveText(/\d/);

      expect(problems, `${templateId} hit browser or server errors`).toEqual([]);
    });
  }
});

/**
 * Does the marketplace show the card's new words, in the reader's language?
 *
 * `tests/test_template_translations.py` proves the locale files carry the text.
 * It cannot prove the page reads them: `useTemplateTranslation` falls back to
 * the English the API served whenever a key is missing, silently, which is how
 * one card ran untranslated in all five locales without anything failing.
 *
 * The assertion runs against `document.body.innerText`, not the HTML source.
 * next-intl embeds the whole message dictionary in the page, so a `grep` over
 * the source finds text from every namespace whether it is displayed or not.
 */
// The detail page renders the long `description`, so these phrases come from it.
const MARKETPLACE_COPY: Array<{ id: string; en: string; es: string }> = [
  {
    id: "tournament_scheduling",
    en: "which of the two clubs hosts it",
    es: "decide cuál de los dos clubes lo acoge",
  },
  {
    id: "train_timetabling",
    en: "Chooses a departure minute for every train",
    es: "Elige un minuto de salida para cada tren",
  },
  {
    id: "job_shop_scheduling",
    en: "Each order is a chain of operations",
    es: "Cada pedido es una cadena de operaciones",
  },
  {
    id: "dye_batch_scheduling",
    en: "the cost is how long it sits waiting for a machine",
    es: "el coste es el tiempo que un trabajo pasa esperando máquina",
  },
  {
    id: "fleet_dispatch_mining",
    en: "The model sets a rate on every shovel-to-tip route",
    es: "El modelo fija un caudal en cada ruta de pala",
  },
];

test.describe("Marketplace shows the card's own words", () => {
  for (const { id, en, es } of MARKETPLACE_COPY) {
    test(`${id}: reads in English and Spanish`, async ({ page }) => {
      for (const [locale, expected] of [
        ["en", en],
        ["es", es],
      ] as const) {
        await page.goto(`/${locale}/marketplace/official_${id}`);
        await expect(page.getByRole("heading", { level: 1 })).toBeVisible({
          timeout: NAV_TIMEOUT,
        });
        const shown = await page.evaluate(() => document.body.innerText);
        expect(
          shown,
          `${id} in ${locale}: the page does not show "${expected}"`,
        ).toContain(expected);
      }
    });
  }
});
