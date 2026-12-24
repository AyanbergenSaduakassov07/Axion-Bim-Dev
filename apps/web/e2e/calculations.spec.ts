import { expect, test } from "@playwright/test";

const SHOTS = process.env.AXIOM_SHOTS; // optional screenshot dir (scratchpad), never the repo
const GID = "2O2Fr$t4X7Zf8NOew3FLOH";

test("P24 T5: register a calculation with a CSV, try to check it, find it in the list", async ({ page, request }) => {
  await page.addInitScript(() => localStorage.setItem("axiom.lang", "en"));
  const res = await request.post("/api/v1/projects", { data: { name: `Calc register ${Date.now()}` } });
  expect(res.ok()).toBeTruthy();
  const { id } = (await res.json()) as { id: number };

  // the ribbon reaches the register from the project
  await page.goto(`/projects/${id}`);
  await page.getByRole("tab", { name: "Calculate", exact: true }).click();
  await page.getByRole("tabpanel", { name: "Calculate", exact: true }).getByRole("link", { name: "Calculations", exact: true }).click();
  await expect(page).toHaveURL(`/projects/${id}/calculations`);
  await expect(page.getByRole("note").filter({ hasText: "Calculations are a register." })).toContainText("They never change the gate, the score or the findings.");

  await page.getByRole("button", { name: "New calculation" }).click();
  const form = page.getByRole("form", { name: "New calculation" });
  await form.getByLabel("Title").fill("Frame B1 ULS bending");
  await form.getByLabel("Discipline").selectOption("structural");
  await form.getByLabel("Method / software").fill("Lira-SAPR 2024 frame model");
  await form.getByRole("button", { name: "Add result" }).click();
  await form.getByLabel("Result name").fill("M_Ed");
  await form.getByLabel("Value").fill("182.4");
  await form.getByLabel("Unit").fill("kN·m");
  await form.getByLabel(/Element GlobalIds/).fill(`${GID}\n${GID}`);
  await form.getByLabel(/Attach files/).setInputFiles({ name: "b1-forces.csv", mimeType: "text/csv", buffer: Buffer.from("member,M_Ed\nB1,182.4\n") });
  await form.getByRole("button", { name: "Create calculation" }).click();
  await expect(form).toBeHidden();

  const row = page.getByRole("row", { name: /Frame B1 ULS bending/ });
  await expect(row).toContainText("source pending"); // no clause entered
  await expect(row).toContainText("Draft");
  await expect(row.getByRole("cell").nth(5)).toHaveText("1"); // duplicate GlobalId dropped

  const saved = (await (await request.get(`/api/v1/projects/${id}/calculations`)).json()) as { files: { filename: string }[]; results_json: { value: number }[] }[];
  expect(saved[0].files.map((f) => f.filename)).toEqual(["b1-forces.csv"]);
  expect(saved[0].results_json[0].value).toBe(182.4);

  // auth is off in this project: the API refuses the review and the page shows why
  await row.getByRole("button", { name: "Mark checked" }).click();
  await expect(row.getByRole("alert")).toHaveText("review requires an authenticated user");
  await expect(row).toContainText("Draft");

  await page.getByLabel("Status").selectOption("approved");
  await expect(page.getByText("No calculations match these filters.")).toBeVisible();
  await page.getByLabel("Status").selectOption("");
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/calculations.png`, fullPage: true });

  // a link from the inspector opens a new entry already linked to the element
  await page.goto(`/projects/${id}/calculations?element=${encodeURIComponent(GID)}`);
  await expect(page.getByRole("form", { name: "New calculation" }).getByLabel(/Element GlobalIds/)).toHaveValue(GID);
});
