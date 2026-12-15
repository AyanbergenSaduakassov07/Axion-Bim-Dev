import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

const ROOT = path.resolve(import.meta.dirname, "../../..");
const CASES = path.join(ROOT, "apps/web/.e2e/evidence-cases.json"); // written by scripts/e2e_seed_evidence.py

test("pre-check card lists the four Госэкспертиза lines with status chips and links to evidence", async ({ page }) => {
  const cases = JSON.parse(readFileSync(CASES, "utf8"));
  await page.goto(`/revisions/${cases.incomplete}/quality`);
  const lines = page.getByTestId(/^precheck-line-/);
  await expect(lines).toHaveCount(4);
  for (const key of ["file", "itz", "documentation", "clashes"]) {
    await expect(page.getByTestId(`precheck-line-${key}`)).toBeVisible();
  }
  for (const line of await lines.all()) {
    await expect(line.getByText(/^(OK|Issues found|Not checked)$/)).toHaveCount(1);
  }
  await expect(page.getByText("Pre-check, not a Госэкспертиза conclusion")).toBeVisible();
  const before = page.url();
  await page.getByTestId("precheck-line-file").getByRole("link").first().click();
  await expect.poll(() => page.url()).not.toBe(before);
});
