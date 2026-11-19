import { expect, test } from "@playwright/test";

test("copilot reports disabled egress on the project and chat pages", async ({ page, request }) => {
  const p = await (await request.post("/api/v1/projects", { data: { name: "No Key Tower" } })).json();
  await request.post(`/api/v1/projects/${p.id}/models`, { data: { name: "Structure" } });
  await page.goto(`/projects/${p.id}`);
  await expect(page.getByRole("heading", { name: "Models" })).toBeVisible();
  await expect(page.getByText("Copilot is off. This server blocks sending data to external models.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Ask", exact: true })).toHaveCount(0);
  await page.goto(`/projects/${p.id}/copilot?q=unsent`);
  await expect(page.getByText("Copilot is off. This server blocks sending data to external models.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Send", exact: true })).toHaveCount(0);
});

test("copilot answer renders citation chips that deep-link to viewer and finding", async ({ page, request }) => {
  const p = await (await request.post("/api/v1/projects", { data: { name: "Stub Tower" } })).json();
  await request.post(`/api/v1/projects/${p.id}/models`, { data: { name: "Structure" } }); // copilot shows once a model exists
  await page.route("**/api/v1/copilot", (r) => r.fulfill({ json: { available: true, egress_enabled: true, model: "stub" } }));
  let queries = 0;
  await page.route("**/api/v1/copilot/query", (r) => {
    queries += 1;
    return r.fulfill({
      json: {
        answer: "C2 [[el:2O2Fr$t4X7Zf8NOew3FLOH]] has no material ([[finding:ab12]]).",
        citations: [
          { type: "element", id: "2O2Fr$t4X7Zf8NOew3FLOH", label: "C2", revision_id: 7 },
          { type: "finding", id: "ab12", label: "MAT-001 C2", revision_id: 7 },
        ],
        tool_calls: [{ name: "findings", input: { revision_id: 7 } }],
        unverified: ["0000000000000000000000"],
        stop_reason: "end_turn",
      },
    });
  });
  await page.goto(`/projects/${p.id}`);
  await page.getByLabel("Ask about this project").fill("Which elements lack material?");
  await page.getByRole("button", { name: "Ask" }).click();
  const send = page.getByRole("button", { name: "Send", exact: true });
  const consent = page.getByRole("checkbox", { name: /send this question/ });
  await expect(page.getByLabel("Message Copilot")).toHaveValue("Which elements lack material?");
  await expect(send).toBeDisabled();
  expect(queries).toBe(0);
  await consent.check();
  const sent = page.waitForRequest("**/api/v1/copilot/query");
  await send.click();
  expect((await sent).postDataJSON()).toMatchObject({ consent: true, question: "Which elements lack material?" });
  await expect(page.getByRole("link", { name: "C2", exact: true })).toHaveAttribute(
    "href",
    "/revisions/7/explorer?focus=2O2Fr%24t4X7Zf8NOew3FLOH",
  );
  await expect(page.getByRole("link", { name: "MAT-001 C2" })).toHaveAttribute("href", "/revisions/7/quality?finding=ab12");
  await expect(page.getByRole("alert")).toContainText("Citations removed because tool results did not confirm them: 1");
  await expect(page.getByText("Tool calls: 1")).toBeVisible();
  await page.getByRole("button", { name: "Regenerate" }).click();
  await expect(page.getByLabel("Message Copilot")).toHaveValue("Which elements lack material?");
  await expect(consent).not.toBeChecked();
  await expect(send).toBeDisabled();
  expect(queries).toBe(1);
  if (process.env.AXIOM_SHOTS) await page.screenshot({ path: `${process.env.AXIOM_SHOTS}/copilot.png`, fullPage: true });
});
