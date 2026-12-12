import { expect, test } from "@playwright/test";

const API = "/api/v1";

test("P19: generate a concept model from a brief, see the label and its audit", async ({ page, request }) => {
  test.setTimeout(120_000);
  const res = await request.post(`${API}/projects`, { data: { name: `Concept Pavilion ${crypto.randomUUID().slice(0, 8)}` } });
  expect(res.ok()).toBeTruthy();
  const project = (await res.json()) as { id: number };

  await page.goto(`/projects/${project.id}`);
  const form = page.getByRole("form", { name: "New concept model" });
  await expect(form.getByLabel("Length, m")).toHaveValue("8");
  await expect(form).toContainText("Concept only — not for construction.");
  await form.getByLabel("Concept name").fill("Pavilion");
  await form.getByRole("button", { name: "Generate concept model" }).click();

  const tab = page.getByRole("tablist", { name: "Models", exact: true }).getByRole("tab", { name: /Pavilion/ });
  await expect(tab).toHaveAttribute("aria-selected", "true");
  await expect(tab).toContainText("Concept only");

  // the generated file goes through the normal pipeline: elements and an audit appear
  const latest = page.locator("section").filter({ has: page.getByRole("heading", { name: "Latest revision", exact: true }) });
  await expect(latest).toContainText("r1", { timeout: 60_000 });
  await expect(latest).toContainText("Elements5"); // 4 walls + slab
  await latest.getByRole("link", { name: "Open 3D model" }).click();
  await page.getByRole("tab", { name: "Quality", exact: true }).click();
  await page.getByRole("tabpanel", { name: "Quality", exact: true }).getByRole("link", { name: "Audit report", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByText("Concept only", { exact: true }).filter({ visible: true }).first()).toBeVisible();

  // replaying the same brief returns the same model; a changed brief under the same name is refused
  const brief = { name: "Pavilion", length_m: 8, width_m: 6, wall_height_m: 3, wall_thickness_m: 0.2, slab_thickness_m: 0.15 };
  const replay = await request.post(`${API}/projects/${project.id}/concept-models`, { data: brief });
  expect(replay.status()).toBe(202);
  const changed = await request.post(`${API}/projects/${project.id}/concept-models`, { data: { ...brief, length_m: 9 } });
  expect(changed.status()).toBe(409);
});

test("R7 slice 2: draft a concept brief from text, marks and notes shown, nothing generated until submit", async ({ page, request }) => {
  const project = (await (await request.post(`${API}/projects`, { data: { name: "Draft Pavilion" } })).json()) as { id: number };
  await page.route("**/api/v1/copilot", (r) => r.fulfill({ json: { available: true, egress_enabled: true, model: "stub" } }));
  let sent: unknown;
  await page.route(`**/api/v1/projects/${project.id}/concept-brief-drafts`, (r) => {
    sent = r.request().postDataJSON();
    return r.fulfill({
      json: {
        brief: { name: "Kiosk", length_m: 12, width_m: 6, wall_height_m: 3.5, wall_thickness_m: 0.2, slab_thickness_m: 0.15 },
        source: { name: "prompt", length_m: "prompt", width_m: "default", wall_height_m: "prompt", wall_thickness_m: "default", slab_thickness_m: "default" },
        errors: { width_m: "must be between 2 and 100" },
        unsupported: ["a pitched roof"],
        model: "stub",
      },
    });
  });
  await page.goto(`/projects/${project.id}`);
  const form = page.getByRole("form", { name: "New concept model" });
  const draft = form.getByRole("button", { name: "Draft from text" });
  await form.getByLabel("Describe the concept").fill("a 12 m kiosk, 200 m wide, 3.5 m walls, pitched roof");
  await expect(draft).toBeEnabled();
  await form.getByRole("checkbox", { name: /Allow sending this text/ }).check();
  await draft.click();

  await expect(form.getByLabel(/Length, m/)).toHaveValue("12");
  await expect(form.getByLabel(/Concept name/)).toHaveValue("Kiosk");
  await expect(form.getByText("· from your text")).toHaveCount(3);
  await expect(form.getByText("· default")).toHaveCount(3);
  await expect(form.getByRole("status")).toContainText("Not supported in a concept model: a pitched roof");
  await expect(form.getByRole("status")).toContainText("Width, m: must be between 2 and 100; default kept.");
  expect(sent).toEqual({ prompt: "a 12 m kiosk, 200 m wide, 3.5 m walls, pitched roof", consent: true });

  await form.getByLabel(/Length, m/).fill("10"); // an edited field loses its mark
  await expect(form.getByText("· from your text")).toHaveCount(2);
  await expect(page.getByRole("tab", { name: /Kiosk/ })).toHaveCount(0); // drafting never creates a model
});

test("R7 slice 2: draft box is shown without a consent checkbox while copilot egress is off", async ({ page, request }) => {
  const project = (await (await request.post(`${API}/projects`, { data: { name: "Offline Pavilion" } })).json()) as { id: number };
  await page.goto(`/projects/${project.id}`);
  const form = page.getByRole("form", { name: "New concept model" });
  await expect(form.getByLabel("Describe the concept")).toBeVisible();
  await expect(form.getByText(/are read on this server/)).toBeVisible();
  await expect(form.getByRole("button", { name: "Draft from text" })).toBeDisabled();
  await expect(form.getByRole("checkbox", { name: /Allow sending this text/ })).toHaveCount(0);
});

test("R7 slice 2: the real endpoint accepts the web request body and its refusal is shown", async ({ page, request }) => {
  const project = (await (await request.post(`${API}/projects`, { data: { name: "Real Endpoint Pavilion" } })).json()) as { id: number };
  // Offer consent in the UI while the real POST still reaches a server with egress off.
  await page.route("**/api/v1/copilot", (r) => r.fulfill({ json: { available: true, egress_enabled: true, model: "stub" } }));
  await page.goto(`/projects/${project.id}`);
  const form = page.getByRole("form", { name: "New concept model" });
  await form.getByLabel("Describe the concept").fill("a pavilion for about forty people"); // the local parser is unsure
  await form.getByRole("checkbox", { name: /Allow sending this text/ }).check();
  const res = page.waitForResponse((r) => r.url().endsWith(`/projects/${project.id}/concept-brief-drafts`));
  await form.getByRole("button", { name: "Draft from text" }).click();
  expect((await res).status()).toBe(403); // 422 would mean the body breaks the strict schema, 404 a missing route
  await expect(form.getByRole("alert")).toContainText("model egress disabled on this server");
  await expect(form.getByLabel(/Length, m/)).toHaveValue("8"); // a refusal never touches the form
});

test("R7 slice 2: a fully understood prompt is drafted locally by the real server with egress off", async ({ page, request }) => {
  const project = (await (await request.post(`${API}/projects`, { data: { name: "Local Parse Pavilion" } })).json()) as { id: number };
  await page.route("**/api/v1/copilot", (r) => r.fulfill({ json: { available: true, egress_enabled: true, model: "stub" } }));
  await page.goto(`/projects/${project.id}`);
  const form = page.getByRole("form", { name: "New concept model" });
  await form.getByLabel("Describe the concept").fill("a 12 by 8 m pavilion");
  await form.getByRole("checkbox", { name: /Allow sending this text/ }).check();
  const res = page.waitForResponse((r) => r.url().endsWith(`/projects/${project.id}/concept-brief-drafts`));
  await form.getByRole("button", { name: "Draft from text" }).click();
  expect((await res).status()).toBe(200);
  await expect(form.getByLabel(/Length, m/)).toHaveValue("12");
  await expect(form.getByLabel(/Width, m/)).toHaveValue("8");
});

test("R7 slice 2: the real server drafts understood text without consent and shows the local parser note", async ({ page, request }) => {
  const project = (await (await request.post(`${API}/projects`, { data: { name: "No Consent Pavilion" } })).json()) as { id: number };
  await page.goto(`/projects/${project.id}`);
  const form = page.getByRole("form", { name: "New concept model" });
  await form.getByLabel("Describe the concept").fill("a 12 by 8 m pavilion");
  const res = page.waitForResponse((r) => r.url().endsWith(`/projects/${project.id}/concept-brief-drafts`));
  await form.getByRole("button", { name: "Draft from text" }).click();
  const response = await res;
  expect(response.status()).toBe(200);
  expect(response.request().postDataJSON()).toEqual({ prompt: "a 12 by 8 m pavilion", consent: false });
  await expect(form.getByLabel(/Length, m/)).toHaveValue("12");
  await expect(form.getByLabel(/Width, m/)).toHaveValue("8");
  await expect(form.getByRole("status")).toContainText("Read on this server (no model used).");
});

test("R7 slice 2: the local drafting alert explains how to give dimensions when the real server refuses fallback", async ({ page, request }) => {
  const project = (await (await request.post(`${API}/projects`, { data: { name: "Unparsed Pavilion" } })).json()) as { id: number };
  await page.goto(`/projects/${project.id}`);
  const form = page.getByRole("form", { name: "New concept model" });
  await form.getByLabel("Describe the concept").fill("a pavilion for about forty people");
  await form.getByRole("button", { name: "Draft from text" }).click();
  await expect(form.getByRole("alert")).toHaveText(
    "Could not read every part of this text on the server. Write sizes like “12 x 8 m, wall height 3 m, wall thickness 25 cm”.",
  );
  await expect(form.getByLabel(/Length, m/)).toHaveValue("8");
});
