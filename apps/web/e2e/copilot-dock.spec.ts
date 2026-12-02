import { expect, test } from "@playwright/test";

const SHOTS = process.env.AXIOM_SHOTS; // optional screenshot dir (scratchpad), never the repo
const EGRESS_OFF = "Copilot is off. This server blocks sending data to external models.";
// same rule as src/shell/copilotShortcut.ts: macOS takes Cmd+J, Windows and Linux Alt+J (Ctrl+J is downloads)
const DOCK = process.platform === "darwin" ? "Meta+j" : "Alt+j";

test("P24 T7: the copilot shortcut opens the dock; egress off shows the disabled message", async ({ page, request }) => {
  await page.addInitScript(() => localStorage.setItem("axiom.lang", "en"));
  const { id } = (await (await request.post("/api/v1/projects", { data: { name: `Dock off ${Date.now()}` } })).json()) as { id: number };
  await page.goto(`/projects/${id}`);
  const dock = page.getByRole("complementary", { name: "Copilot dock" });
  await expect(dock).toHaveCount(0);
  await page.keyboard.press(DOCK);
  await expect(dock).toContainText(EGRESS_OFF);
  await expect(dock.getByRole("button", { name: "Send", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Copilot dock" }).click(); // ribbon toggle closes it
  await expect(dock).toHaveCount(0);
});

test("P24 T7: send from the dock; the server's 403 shows the disabled message, never a stack", async ({ page, request }) => {
  await page.addInitScript(() => localStorage.setItem("axiom.lang", "en"));
  const { id } = (await (await request.post("/api/v1/projects", { data: { name: `Dock send ${Date.now()}` } })).json()) as { id: number };
  // the status says yes, the real query endpoint still refuses (egress is off on the e2e server)
  await page.route("**/api/v1/copilot", (r) => r.fulfill({ json: { available: true, egress_enabled: true, model: "stub" } }));
  await page.goto(`/projects/${id}`);
  await page.getByRole("button", { name: "Copilot dock" }).click();
  const dock = page.getByRole("complementary", { name: "Copilot dock" });

  const box = dock.getByLabel("Message Copilot");
  await box.fill("Which walls lack a fire rating?");
  await box.press("Shift+Enter");
  await box.pressSequentially("Level 01 only");
  await expect(box).toHaveValue("Which walls lack a fire rating?\nLevel 01 only");
  await dock.getByRole("checkbox", { name: /send this question/ }).check();
  const sent = page.waitForRequest("**/api/v1/copilot/query");
  await box.press("Enter");
  expect((await sent).postDataJSON()).toMatchObject({ project_id: id, consent: true, question: "Which walls lack a fire rating?\nLevel 01 only" });

  await expect(dock.getByRole("alert")).toHaveText(new RegExp(`^${EGRESS_OFF.replace(/\./g, "\\.")}`));
  await expect(dock).not.toContainText("Error:");
  await expect(dock.getByRole("button", { name: "Send", exact: true })).toBeVisible(); // stop gave way to send again
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/copilot-dock.png` });

  // the thread is kept per project and listed under the dock's chats
  await page.reload();
  await page.keyboard.press(DOCK);
  await dock.getByRole("button", { name: "Show sidebar" }).click();
  await expect(dock.getByRole("complementary", { name: "Chats" })).toContainText("Which walls lack a fire rating?");
});
