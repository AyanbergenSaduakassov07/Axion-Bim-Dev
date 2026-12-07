import { expect, test } from "@playwright/test";

test("selected standards pack shows its level of information need on demand", async ({ page }) => {
  const loinPath = "/api/v1/standards/packs/kz-itz-template-buildings/loin";
  const requests: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === loinPath) requests.push(request.url());
  });

  await page.goto("/");
  await page.getByLabel("Project name").fill("Standards LOIN");
  await page.getByRole("button", { name: "Create project" }).click();
  await page.waitForURL(/\/projects\/\d+$/);

  const picker = page.getByTestId("standards-picker");
  await picker.getByLabel("Jurisdiction").selectOption("KZ");
  await expect(picker.getByLabel("Object type")).toHaveValue("building");

  const pack = picker.locator(":scope > div").filter({ has: page.getByText(/^kz-itz-template-buildings@/) });
  const panel = pack.locator("details");
  const summary = panel.getByText("Level of information need (ISO 7817-1)", { exact: true });
  await expect(summary).toBeVisible();
  await expect(panel).toHaveJSProperty("open", false);
  expect(requests).toHaveLength(0);

  await summary.click();
  await expect(panel.getByText("Model handed to Госэкспертиза with the ИТЗ; the expert checks the model against the ИТЗ")).toBeVisible();
  await expect(panel.getByRole("row", { name: /^detail .*LOD 200/ })).toBeVisible();
  await expect(panel.getByRole("row").filter({ hasText: "KZ-WALL" })).toBeVisible();
  // Annex Д LOD per object and stage
  await expect(panel.getByRole("row", { name: /Помещение \(Д\.1\) П Номинальная площадь/ })).toBeVisible();
  await expect(panel.getByRole("row", { name: /РП\/РД Точная площадь, положение, высота/ })).toBeVisible();
  expect(requests).toHaveLength(1);
});
