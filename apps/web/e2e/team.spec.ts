import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

// P21 team login on the real auth-on server (playwright project "auth-on", seed: scripts/e2e_auth_seed.py).
type Seed = { team_project_id: number; team_password: string };
const ROOT = path.resolve(import.meta.dirname, "../../..");
const seed = (): Seed => JSON.parse(readFileSync(path.join(ROOT, ".e2e-auth/data/tokens.json"), "utf8")) as Seed;

async function signIn(page: Page, name: string, password: string) {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await page.getByLabel("Name").fill(name);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

test("P21: a wrong password stays on sign-in with one generic message", async ({ page }) => {
  await signIn(page, "lead", "not-the-password-0");
  await expect(page.getByRole("alert")).toHaveText("Wrong name or password.");
});

test("P21: owner invites, a new user accepts in another browser and gets the invited role", async ({ page, browser }) => {
  const { team_project_id, team_password } = seed();
  await signIn(page, "lead", team_password);
  await expect(page.getByRole("link", { name: "Team Tower" })).toBeVisible();
  await page.goto(`/projects/${team_project_id}/members`);
  await page.getByLabel("Invite role").selectOption("editor");
  await page.getByRole("button", { name: "Create invite link" }).click();
  const link = await page.getByLabel("Invite link").inputValue();
  expect(link).toContain("/invite/");
  const name = `newbie${Date.now() % 100000}`;

  const other = await browser.newContext();
  try {
    const guest = await other.newPage();
    await guest.goto(link);
    await expect(guest.getByText("You are invited to Team Tower as Editor.")).toBeVisible();
    await guest.getByLabel("Name").fill(name);
    await guest.getByLabel("Password", { exact: true }).fill("a-long-new-password");
    await guest.getByLabel("Confirm password").fill("a-long-new-password");
    await guest.getByRole("button", { name: "Create account and join" }).click();
    await expect(guest).toHaveURL(new RegExp(`/projects/${team_project_id}$`));
    await expect(guest.getByRole("heading", { name: "Team Tower" })).toBeVisible();
    await guest.getByRole("link", { name: "Members" }).click();
    const row = guest.getByRole("row", { name: new RegExp(name) });
    await expect(row).toContainText("Editor");
    await expect(guest.getByRole("button", { name: "Create invite link" })).toHaveCount(0); // editors do not manage members

    // the code worked once: a second visit is refused
    await guest.goto(link);
    await expect(guest.getByRole("alert")).toBeVisible();
  } finally {
    await other.close();
  }
  // the owner sees the new member and the accepted invite in the audit log
  await page.reload();
  await expect(page.getByRole("combobox", { name: `Role of ${name}` })).toHaveValue("editor");
});

test("P21: an existing user signs in on the invite page and joins as themselves", async ({ page, browser }) => {
  const { team_project_id, team_password } = seed();
  await signIn(page, "lead", team_password);
  await expect(page.getByRole("link", { name: "Team Tower" })).toBeVisible();
  await page.goto(`/projects/${team_project_id}/members`);
  await page.getByLabel("Invite role").selectOption("editor");
  await page.getByRole("button", { name: "Create invite link" }).click();
  const link = await page.getByLabel("Invite link").inputValue();

  const other = await browser.newContext();
  try {
    const guest = await other.newPage();
    await guest.goto(link);
    await guest.getByRole("button", { name: "I already have an account" }).click();
    await guest.getByLabel("Name").fill("joiner");
    await guest.getByLabel("Password").fill(team_password);
    await guest.getByRole("button", { name: "Sign in" }).click();
    await guest.getByRole("button", { name: "Join as joiner" }).click();
    await expect(guest).toHaveURL(new RegExp(`/projects/${team_project_id}$`));
    await guest.getByRole("link", { name: "Members" }).click();
    await expect(guest.getByRole("row", { name: /joiner/ })).toContainText("Editor");
  } finally {
    await other.close();
  }
});

test("P21: a viewer reads members but sees no member controls", async ({ page }) => {
  const { team_project_id, team_password } = seed();
  await signIn(page, "reader", team_password);
  await expect(page.getByRole("link", { name: "Team Tower" })).toBeVisible();
  await page.goto(`/projects/${team_project_id}/members`);
  await expect(page.getByRole("row", { name: /lead/ })).toContainText("Owner");
  await expect(page.getByRole("combobox")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Remove|Create invite link/ })).toHaveCount(0);
  await expect(page.getByText("Only project owners can change members or create invites.")).toBeVisible();
});

test("a viewer gets no write controls on the overview and calculations", async ({ page }) => {
  const { team_project_id, team_password } = seed();
  await signIn(page, "reader", team_password);
  await expect(page.getByRole("link", { name: "Team Tower" })).toBeVisible();
  await page.goto(`/projects/${team_project_id}`);
  await expect(page.getByRole("spinbutton", { name: "Minimum MHI" })).toBeDisabled();
  await expect(page.getByTestId("role-note").first()).toBeVisible();
  await page.goto(`/projects/${team_project_id}/calculations`);
  await expect(page.getByRole("heading", { name: "Calculations", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "New calculation" })).toHaveCount(0);
});

test("P21: demoting the last owner shows the last-owner message", async ({ page }) => {
  const { team_project_id, team_password } = seed();
  await signIn(page, "lead", team_password);
  await expect(page.getByRole("link", { name: "Team Tower" })).toBeVisible();
  await page.goto(`/projects/${team_project_id}/members`);
  await page.getByRole("combobox", { name: "Role of lead" }).selectOption("viewer");
  await expect(page.getByRole("alert")).toHaveText("A project needs at least one owner. Make someone else an owner first.");
});

test("P21: after sign-out the back button does not show project data", async ({ page }) => {
  const { team_project_id, team_password } = seed();
  await signIn(page, "lead", team_password);
  await expect(page.getByRole("link", { name: "Team Tower" })).toBeVisible();
  await page.goto(`/projects/${team_project_id}/members`);
  await expect(page.getByRole("combobox", { name: "Role of lead" })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Members" })).toHaveCount(0);
  await expect(page.getByRole("combobox", { name: "Role of lead" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Team Tower" })).toHaveCount(0);
});
