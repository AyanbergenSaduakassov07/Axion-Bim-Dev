import { expect, test, type APIRequestContext } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

const ROOT = path.resolve(import.meta.dirname, "../../..");
const SHOTS = process.env.AXIOM_SHOTS;
const API = "/api/v1";

async function json<T>(r: ReturnType<APIRequestContext["get"]>): Promise<T> {
  const res = await r;
  expect(res.ok(), `${res.url()} → ${res.status()}`).toBeTruthy();
  return (await res.json()) as T;
}

type Rev = { id: number; seq: number };

test("P17: propose → approve → apply → new revision → undo, from the element view", async ({ page, request }) => {
  test.setTimeout(180_000);
  const project = await json<{ id: number }>(request.post(`${API}/projects`, { data: { name: "Edit Tower" } }));
  const model = await json<{ id: number }>(request.post(`${API}/projects/${project.id}/models`, { data: { name: "Structure" } }));
  const file = { name: "rev2.ifc", mimeType: "application/octet-stream", buffer: readFileSync(path.join(ROOT, "apps/web/.e2e/rev2.ifc")) };
  const { job_id } = await json<{ job_id: number }>(request.post(`${API}/models/${model.id}/revisions`, { multipart: { file, stage: "unknown" } }));
  await expect.poll(async () => (await json<{ status: string }>(request.get(`${API}/jobs/${job_id}`))).status, { timeout: 60_000 }).toBe("done");
  const revs = () => json<Rev[]>(request.get(`${API}/models/${model.id}/revisions`));
  const [base] = await revs();
  const tree = await json<{ elements: { name: string | null; global_id: string }[] }>(request.get(`${API}/revisions/${base.id}/tree`));
  const w5 = tree.elements.find((e) => e.name === "W5")!;

  await page.setViewportSize({ width: 1200, height: 800 });
  await page.goto(`/revisions/${base.id}/explorer?focus=${encodeURIComponent(w5.global_id)}`);
  const properties = page.getByRole("complementary", { name: "Properties" });
  await properties.getByLabel("Proposed change").selectOption("Pset_WallCommon.FireRating");
  await properties.getByLabel("After").fill("REI120");
  await properties.getByRole("button", { name: "Propose", exact: true }).click();

  const card = page.locator('[data-testid^="edit-"]').first();
  await expect(card.getByTestId("edit-state")).toHaveText("proposed");
  await expect(card).toContainText("REI90");
  await expect(card).toContainText("REI120");
  await card.getByRole("button", { name: "Approve" }).click();
  await expect(card.getByTestId("edit-state")).toHaveText("approved");
  await card.getByRole("button", { name: "Apply" }).click();
  await expect(card.getByTestId("edit-state")).toHaveText("applied", { timeout: 60_000 });

  await expect.poll(async () => (await revs()).length).toBe(2);
  const result = (await revs()).find((r) => r.seq === 2)!;
  await card.getByRole("link", { name: "Applied as revision 2" }).click();
  await expect(page).toHaveURL(new RegExp(`/revisions/${result.id}/explorer`));
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/edit-applied.png`, fullPage: true });

  // Undo is a new proposal of its own: it needs approval before it is applied.
  await page.goto(`/revisions/${result.id}/explorer?focus=${encodeURIComponent(w5.global_id)}`);
  const applied = page.locator('[data-testid^="edit-"]', { hasText: "applied" }).first();
  await applied.getByRole("button", { name: "Undo" }).click();
  const pending = page.locator('[data-testid^="edit-"]', { has: page.getByTestId("edit-state").getByText("proposed") }).first();
  const undo = page.getByTestId((await pending.getAttribute("data-testid"))!); // pin it: its state text changes below
  await undo.getByRole("button", { name: "Approve" }).click();
  await expect(undo.getByTestId("edit-state")).toHaveText("approved");
  await undo.getByRole("button", { name: "Apply" }).click();
  await expect.poll(async () => (await revs()).length, { timeout: 60_000 }).toBe(3);
  const head = (await revs()).find((r) => r.seq === 3)!;
  const restored = await json<{ properties: { pset: string; name: string; value: unknown }[] }>(
    request.get(`${API}/revisions/${head.id}/elements/${encodeURIComponent(w5.global_id)}`),
  );
  expect(restored.properties.find((p) => p.pset === "Pset_WallCommon" && p.name === "FireRating")?.value).toBe("REI90");
});
