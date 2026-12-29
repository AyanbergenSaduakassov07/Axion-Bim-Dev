import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

const ROOT = path.resolve(import.meta.dirname, "../../..");
const CASES = path.join(ROOT, "apps/web/.e2e/evidence-cases.json"); // written by scripts/e2e_seed_evidence.py
const SHOTS = process.env.AXIOM_SHOTS;

test("perfect partial score keeps an undecided gate and exposes missing inputs and stored provenance", async ({ page }) => {
  const cases = JSON.parse(readFileSync(CASES, "utf8"));
  await page.goto(`/revisions/${cases.incomplete}/quality`);
  await expect(page.getByTestId("mhi-score")).toHaveText("100.0");
  await expect(page.getByTestId("gate-decision")).toHaveText("Not enough data to assess");
  await expect(page.getByTestId("check-completeness")).toContainText("Unresolved rules: IFC-SCHEMA, SPA-001");
  await expect(page.getByText(`Evidence manifest SHA-256: ${cases.manifest}`)).toBeVisible();
  const coverage = page.getByTestId("coverage-view");
  await coverage.locator("summary").click();
  await expect(coverage.getByTestId("coverage-unchecked")).toContainText("SPA-001");
  await page.getByRole("combobox", { name: "Status" }).selectOption("insufficient_data");
  const list = page.getByRole("list", { name: "Findings" });
  await list.getByRole("button", { expanded: false }).first().click();
  await list.getByRole("row").first().press("Enter");
  const detail = page.getByRole("region", { name: "Finding detail" });
  await expect(detail.getByText("Missing inputs")).toBeVisible();
  await expect(detail.getByText("IfcBuildingStorey or IfcFacility", { exact: true })).toBeVisible();
  await expect(detail.getByText("Project rule · Axiom spatial containment policy")).toBeVisible();
  await expect(detail.getByText("spatial, container_global_id")).toBeVisible();
  await expect(detail.getByText("GlobalId", { exact: true })).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/incomplete-evidence.png`, fullPage: true });
});

test("historical audit requires a rerun and identifies unavailable source provenance", async ({ page }) => {
  const cases = JSON.parse(readFileSync(CASES, "utf8"));
  await page.goto(`/revisions/${cases.legacy}/quality`);
  await expect(page.getByTestId("check-completeness")).toContainText("Legacy audit — rerun required");
  await expect(page.getByTestId("gate-decision")).toHaveText("Not enough data to assess");
  const list = page.getByRole("list", { name: "Findings" });
  await list.getByRole("button", { expanded: false }).first().click();
  await list.getByRole("row").first().press("Enter");
  await expect(page.getByRole("region", { name: "Finding detail" }).getByText("Source not recorded for this audit")).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/legacy-evidence.png`, fullPage: true });
});
