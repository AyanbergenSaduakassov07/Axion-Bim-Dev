import { expect, test } from "@playwright/test";

const API = "/api/v1";

test("P19: generate a concept model from a brief, see the label and its audit", async ({ page, request }) => {
  test.setTimeout(120_000);
  const res = await request.post(`${API}/projects`, { data: { name: "Concept Pavilion" } });
  expect(res.ok()).toBeTruthy();
  const project = (await res.json()) as { id: number };

  await page.goto(`/projects/${project.id}`);
  const form = page.getByRole("form", { name: "New concept model" });
  await expect(form.getByLabel("Length, m")).toHaveValue("8");
  await expect(form).toContainText("Concept only — not for construction.");
  await form.getByLabel("Concept name").fill("Pavilion");
  await form.getByRole("button", { name: "Generate concept model" }).click();

  const tab = page.getByRole("tab", { name: /Pavilion/ });
  await expect(tab).toHaveAttribute("aria-selected", "true");
  await expect(tab).toContainText("Concept only");

  // the generated file goes through the normal pipeline: elements and an audit appear
  const latest = page.locator("section").filter({ has: page.getByRole("heading", { name: "Latest revision", exact: true }) });
  await expect(latest).toContainText("r1", { timeout: 60_000 });
  await expect(latest).toContainText("Elements5"); // 4 walls + slab
  await page.getByRole("link", { name: "Quality" }).first().click();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByText("Concept only", { exact: true }).first()).toBeVisible();

  // replaying the same brief returns the same model; a changed brief under the same name is refused
  const brief = { name: "Pavilion", length_m: 8, width_m: 6, wall_height_m: 3, wall_thickness_m: 0.2, slab_thickness_m: 0.15 };
  const replay = await request.post(`${API}/projects/${project.id}/concept-models`, { data: brief });
  expect(replay.status()).toBe(202);
  const changed = await request.post(`${API}/projects/${project.id}/concept-models`, { data: { ...brief, length_m: 9 } });
  expect(changed.status()).toBe(409);
});
