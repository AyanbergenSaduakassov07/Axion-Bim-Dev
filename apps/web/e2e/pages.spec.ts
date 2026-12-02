import { expect, test } from "@playwright/test";

const SHOTS = process.env.AXIOM_SHOTS; // optional screenshot dir (scratchpad), never the repo

test("P24 T9: write a page with a checklist and an @calc mention, reload, see it rendered", async ({ page, request }) => {
  await page.addInitScript(() => localStorage.setItem("axiom.lang", "en"));
  const res = await request.post("/api/v1/projects", { data: { name: `Pages ${Date.now()}` } });
  expect(res.ok()).toBeTruthy();
  const { id } = (await res.json()) as { id: number };
  const calc = await request.post(`/api/v1/projects/${id}/calculations`, {
    data: { title: "Frame B1", discipline: "structural", method: "Lira-SAPR 2024 frame model" },
  });
  expect(calc.ok()).toBeTruthy();
  const calcId = ((await calc.json()) as { id: number }).id;

  // the Docs ribbon tab reaches the pages
  await page.goto(`/projects/${id}`);
  await page.getByRole("tab", { name: "Docs", exact: true }).click();
  await page.getByRole("tabpanel", { name: "Docs", exact: true }).getByRole("link", { name: "Pages", exact: true }).click();
  await expect(page).toHaveURL(`/projects/${id}/pages`);

  await page.getByRole("button", { name: "New page" }).click();
  await expect(page).toHaveURL(/\?page=\d+/);
  await page.getByLabel("Page title").fill("Pour 3 handover");
  const preview = page.getByRole("article", { name: "Preview" });
  await preview.click();
  const body = page.getByLabel("Page body (Markdown)");
  await expect(body).toBeFocused();
  await body.pressSequentially("/che");
  await expect(page.getByRole("option", { name: "Checklist" })).toBeVisible();
  await body.press("Enter"); // the slash command inserts "- [ ] "
  await body.pressSequentially(`Check the frame against @calc:${calcId}`);
  await body.press("Enter");
  await body.pressSequentially("- [x] Formwork struck");
  await body.press("Enter");
  await body.press("Enter");
  await body.pressSequentially("/call");
  await body.press("Enter");
  await body.pressSequentially("Pages never change the gate, the score or the findings.");
  await expect(page.getByText("Saved", { exact: true })).toBeVisible(); // idle autosave
  await body.press("Escape");
  await expect(preview.getByRole("checkbox")).toHaveCount(2);

  await page.reload();
  await expect(page.getByLabel("Page title")).toHaveValue("Pour 3 handover");
  await expect(preview.getByRole("checkbox")).toHaveCount(2);
  await expect(preview.getByRole("checkbox").nth(1)).toBeChecked();
  const mention = preview.getByRole("link", { name: `@calc:${calcId}` });
  await expect(mention).toHaveAttribute("href", `/projects/${id}/calculations?calc=${calcId}`);
  await expect(page.getByRole("complementary", { name: "Pages" }).getByRole("button", { name: "Pour 3 handover", exact: true })).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/pages.png` });

  await mention.click();
  await expect(page).toHaveURL(`/projects/${id}/calculations?calc=${calcId}`);
});
