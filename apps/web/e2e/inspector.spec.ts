import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, test, type APIResponse } from "@playwright/test";
import { explorerUrl, SHARED, viewerApi } from "./viewer-fixture";

const SHOTS = process.env.AXIOM_SHOTS; // optional screenshot dir (scratchpad), never the repo
const ROOT = path.resolve(import.meta.dirname, "../../..");
const API = "/api/v1";
const json = async <T,>(r: Promise<APIResponse>) => {
  const res = await r;
  expect(res.ok(), await res.text()).toBeTruthy();
  return (await res.json()) as T;
};

test("P24 T6: select a duct, read its psets, follow its port to the connected duct, isolate its system", async ({ page, request }) => {
  test.setTimeout(120_000);
  const project = await json<{ id: number }>(request.post(`${API}/projects`, { data: { name: `Inspector ${Date.now()}` } }));
  const model = await json<{ id: number }>(request.post(`${API}/projects/${project.id}/models`, { data: { name: "Ventilation" } }));
  const file = { name: "duct-system.ifc", mimeType: "application/octet-stream", buffer: readFileSync(path.join(ROOT, "apps/web/.e2e/duct-system.ifc")) };
  const { job_id } = await json<{ job_id: number }>(request.post(`${API}/models/${model.id}/revisions`, { multipart: { file, stage: "unknown" } }));
  await expect.poll(async () => (await json<{ status: string }>(request.get(`${API}/jobs/${job_id}`))).status, { timeout: 60_000 }).toBe("done");
  const [rev] = await json<{ id: number }[]>(request.get(`${API}/models/${model.id}/revisions`));
  const { items } = await json<{ items: { name: string; global_id: string }[] }>(request.get(`${API}/revisions/${rev.id}/elements?limit=500`));
  const duct2 = items.find((e) => e.name === "Duct 2")!.global_id;

  await page.addInitScript(() => localStorage.setItem("axiom.lang", "en"));
  await page.setViewportSize({ width: 1600, height: 1000 }); // wide enough that Properties starts open
  await page.goto(`/revisions/${rev.id}/explorer`);
  const panel = page.getByRole("complementary", { name: "Properties" });
  await expect(panel).toContainText("Select an element in the 3D view or the tree");

  // a tree pick fills the inspector
  const spatial = page.getByRole("region", { name: "Spatial structure" });
  const modelTree = page.getByRole("button", { name: "Model tree" });
  await expect(modelTree).toHaveAttribute("aria-expanded", "false");
  await spatial.getByRole("button", { name: /^Duct 1\b/ }).first().click();
  await expect(panel.getByRole("heading", { name: "Duct 1" })).toBeVisible();
  await expect(panel).toContainText("DuctProperties");
  await expect(panel).toContainText("Painted"); // occurrence value
  await expect(panel.locator("summary", { hasText: "DuctProperties" }).filter({ hasText: "from type" })).toContainText("from type");
  await expect(panel).toContainText("Qto_DuctSegmentBaseQuantities");
  await expect(panel).toContainText("Supply air");
  await expect(panel.getByRole("link", { name: "Add calculation" })).toHaveAttribute("href", /calculations\?element=/);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/inspector.png` });

  // the port's connected element is a link to that element
  const ports = panel.locator("details", { hasText: "Ports and connected elements" });
  await ports.getByRole("button", { name: new RegExp(duct2.replace(/[$]/g, "\\$")) }).click();
  await expect(panel.getByRole("heading", { name: "Duct 2" })).toBeVisible();
  await expect(panel).toContainText("Steel"); // Duct 2 carries the type's material

  // the Systems tab lists the revision's systems; a click isolates the members
  await modelTree.click();
  await expect(spatial).toBeHidden();
  await page.getByRole("tab", { name: "Systems" }).click();
  const system = page.getByRole("navigation", { name: "Model tree" }).getByRole("button", { name: /Supply air/ });
  await expect(system).toContainText("VENTILATION");
  await system.click();
  await expect(system).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Show all" }).click();
  await expect(system).toHaveAttribute("aria-pressed", "false");
  await expect(page.getByRole("navigation", { name: "Model tree" })).toContainText("No boreholes in this revision.");
  await modelTree.click();
  await expect(spatial).toBeVisible();

  await panel.getByRole("button", { name: "Revision properties" }).click();
  await expect(panel).toContainText("Elements by class");
});

test("an ambiguous GlobalId does not display one of its matches in Properties", async ({ page }) => {
  await viewerApi(page);
  const element = `**/api/v1/revisions/11/elements/${SHARED}`;
  const message = "GlobalId is used by more than one element in this revision";
  await page.route(element, (r) => r.fulfill({ status: 409, json: { error: { code: "ambiguous_global_id", message } } }));
  await page.route(`${element}/inspect`, (r) => r.fulfill({ json: {
    class: "IfcWall", global_id: SHARED, step_id: 3, attributes: { Name: "Wrong wall" },
    psets: [], qtos: [], classification_refs: [], aggregate_children: [], systems: [], ports: [], structural: [],
  } }));
  await page.goto(`${explorerUrl(11)}?focus=${SHARED}`);
  const panel = page.getByRole("complementary", { name: "Properties" });
  await expect(panel.getByRole("alert")).toHaveText(message);
  await expect(panel.getByRole("heading", { name: "Wrong wall" })).toHaveCount(0);
});
