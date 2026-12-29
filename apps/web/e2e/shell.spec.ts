import { expect, test, type Page } from "@playwright/test";
import { explorerUrl, SHARED, viewerApi } from "./viewer-fixture";

const SHOTS = process.env.AXIOM_SHOTS; // optional screenshot dir (scratchpad), never the repo
const SEEDED_PROJECT = "P15 engineering evidence cases"; // scripts/e2e_seed_evidence.py
const SEEDED_MODEL = "Missing computational prerequisites";

type Probe = { distance(): number; lastFocused(): string | null }; // test hook from the viewer, see viewer.spec.ts
const distance = (page: Page) => page.evaluate(() => (window as unknown as { __axiomViewer?: Probe }).__axiomViewer?.distance() ?? 0);
const output = (page: Page) => page.getByTestId("command-output");

async function command(page: Page, text: string) {
  await page.keyboard.press("ControlOrMeta+k");
  const input = page.getByRole("textbox", { name: "Command:" });
  await expect(input).toBeFocused();
  await input.fill(text);
  await input.press("Enter");
}

async function openSeededRevision(page: Page) {
  await page.addInitScript(() => localStorage.setItem("axiom.lang", "en"));
  await page.goto("/");
  const toggle = page.getByRole("button", { name: "Model tree" });
  if (await toggle.getAttribute("aria-expanded") === "false") await toggle.click();
  const tree = page.getByRole("navigation", { name: "Model tree" });
  await tree.getByRole("button", { name: SEEDED_PROJECT }).click();
  await tree.getByRole("button", { name: SEEDED_MODEL }).click();
  await tree.getByRole("link", { name: /^Revision 1/ }).click();
  await page.waitForURL(/\/revisions\/\d+\/quality$/);
  return Number(/\/revisions\/(\d+)/.exec(page.url())![1]);
}

test("Ctrl+K then FIT zooms the explorer back to the whole model", async ({ page }) => {
  await viewerApi(page);
  await page.goto(explorerUrl(11));
  await page.getByRole("button", { name: /^Near box IfcBuildingElementProxy/ }).click();
  // the tree renders before the fragments finish loading; a loaded CI runner needs longer than the 5 s default
  await expect.poll(() => page.evaluate(() => (window as unknown as { __axiomViewer?: Probe }).__axiomViewer?.lastFocused()), { timeout: 60_000 }).toBe(SHARED);
  await expect.poll(() => distance(page)).toBeLessThan(5);
  const close = await distance(page);

  await page.keyboard.press("ControlOrMeta+k");
  await expect(page.getByRole("list", { name: "Commands" })).toBeVisible(); // the palette lists every command
  await page.keyboard.press("Escape");
  await command(page, "z e");
  await expect(output(page)).toHaveText("FIT");
  await expect.poll(() => distance(page)).toBeGreaterThan(close * 3);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/p24-t3-explorer.png` });
});

test("viewer commands explain themselves without a 3D view, unknown text is refused", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("axiom.lang", "en"));
  await page.goto("/");
  await command(page, "FIT");
  await expect(output(page)).toHaveText("FIT needs an open 3D view: open the 3D model first.");
  await page.getByRole("tab", { name: "Model", exact: true }).click();
  await expect(page.getByRole("tabpanel", { name: "Model", exact: true }).getByText("3D view")).toHaveAttribute("aria-disabled", "true"); // nothing open yet
  await command(page, "explode");
  await expect(output(page)).toHaveText("Unknown command: explode. Press Ctrl+K for the list.");
});

test("the model tree opens a revision", async ({ page }) => {
  const revision = await openSeededRevision(page);
  await expect(page).toHaveURL(`/revisions/${revision}/quality`);
  await expect(page.getByRole("navigation", { name: "Model tree" }).getByRole("link", { name: /^Revision 1/ })).toHaveAttribute("aria-current", "page");
});

test("the ribbon reaches every page", async ({ page }) => {
  const r = await openSeededRevision(page);
  const project = await page.evaluate(async (id) => (await (await fetch(`/api/v1/revisions/${id}`)).json()).project_id, r);
  const model = await page.evaluate(async (id) => (await (await fetch(`/api/v1/revisions/${id}`)).json()).model_id, r);
  const panel = (name: string) => page.getByRole("tabpanel", { name, exact: true });
  const stops: [string, string, string | RegExp][] = [
    ["Model", "3D view", `/revisions/${r}/explorer`],
    ["Model", "Takeoff", `/revisions/${r}/quantities`],
    ["Model", "Model query", `/revisions/${r}/query`],
    ["Model", "Timeline", `/models/${model}/revisions`],
    ["Model", "New revision", `/models/${model}/upload`],
    ["Quality", "Audit report", `/revisions/${r}/quality`],
    ["Coordinate", "Clashes", `/projects/${project}`],
    ["Calculate", "Beam check", `/revisions/${r}/explorer`],
    ["Home", "Team", `/projects/${project}/members`],
    ["Home", "Copilot", `/projects/${project}/copilot`],
    ["Home", "Overview", `/projects/${project}`],
    ["Home", "Account", "/account"],
    ["Home", "Projects", "/"],
  ];
  for (const [tab, button, url] of stops) {
    await page.getByRole("tab", { name: tab, exact: true }).click();
    await panel(tab).getByRole("link", { name: button, exact: true }).click();
    await expect(page).toHaveURL(url);
  }
  await page.getByRole("tab", { name: "Docs", exact: true }).click();
  await panel("Docs").getByRole("link", { name: "Pages", exact: true }).click();
  await expect(page).toHaveURL(`/projects/${project}/pages`);
  await page.getByRole("tab", { name: "Model", exact: true }).click();
  await expect(panel("Model").getByRole("link", { name: "3D view", exact: true })).toBeVisible(); // the open revision stays open on "/"
});

test("browser tabs persist and closing the selected tab opens its neighbour", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("axiom.lang", "en"));
  await page.goto("/");
  const tabs = page.getByRole("navigation", { name: "Open pages" });
  const projects = tabs.getByRole("tab", { name: "Projects", exact: true });
  const account = tabs.getByRole("tab", { name: "Account", exact: true });
  await expect(projects).toHaveAttribute("aria-selected", "true");
  await page.getByRole("tabpanel", { name: "Home" }).getByRole("link", { name: "Account" }).click();
  await expect(account).toHaveAttribute("aria-selected", "true");
  await page.reload();
  await expect(tabs.getByRole("tab")).toHaveCount(2);
  await expect(tabs.getByRole("button", { name: /^Close/ })).toHaveCount(2);
  await account.press("ArrowLeft");
  await expect(projects).toBeFocused();
  await projects.press("Enter");
  await expect(page).toHaveURL("/");
  await projects.click({ button: "middle" });
  await expect(projects).toHaveCount(0);
  await expect(page).toHaveURL("/account");
});
