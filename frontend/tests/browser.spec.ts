import { test, expect } from "@playwright/test";

const password = "e2e-password-long-enough";

test("register, create case, investigate, release R05, review, export, and verify passport", async ({
  page: p,
}) => {
  const user = `e2e_${Date.now().toString(36)}`;

  // Register and sign in (direct registration without invite code, using page flip)
  await p.goto("/login");
  await p.getByRole("link", { name: /Create an account/ }).click();
  await expect(p).toHaveURL(/\/register$/);
  await expect(p.getByRole("heading", { name: "Create account" })).toBeVisible();
  await p.getByLabel("Username").fill(user);
  await p.locator("[name=password]").fill(password);
  await p.getByRole("button", { name: "Create account" }).click();
  await expect(p.getByText("Invitation accepted")).toBeVisible();
  await p.getByRole("button", { name: "Skip" }).click();
  await expect(p).toHaveURL(/\/login$/);

  await p.locator("[name=password]").fill(password);
  await p.getByRole("button", { name: "Sign in" }).click();
  await expect(p.getByText("New case")).toBeVisible();

  // Create case and run investigation
  await p.getByRole("button", { name: "New case" }).click();
  await p.getByRole("button", { name: "Create case" }).click();
  await expect(p.getByRole("heading", { name: "Shared payment hub" })).toBeVisible();

  await p.getByRole("button", { name: "Run investigation" }).click();
  await expect(p.getByText("Passports verified")).toBeVisible({ timeout: 30_000 });
  await expect(p.getByText(/3 transfers into W-H totalling 300 TXU/)).toBeVisible({ timeout: 15_000 });

  // Evidence board: release R05 and verify version update
  await p.getByRole("link", { name: "Evidence", exact: true }).click();
  await p.getByRole("button", { name: /R05 · Service record/ }).click();
  await expect(p.getByText("V2 vs V1")).toBeVisible({ timeout: 30_000 });
  await expect(p.getByText("+ R05 added")).toBeVisible();

  // Report: review, accept, and export
  await p.getByRole("link", { name: "Reports", exact: true }).click();
  await p.getByLabel("Review note").fill("Verified with R05");
  await p.getByRole("button", { name: "Accept" }).click();
  await expect(p.getByText("Accepted")).toBeVisible();

  for (const type of ["HTML", "JSON"]) {
    const dl = p.waitForEvent("download");
    await p.getByRole("button", { name: `Export ${type}` }).click();
    expect((await dl).suggestedFilename()).toContain(type.toLowerCase());
  }

  // Agents: inspect passport
  await p.getByRole("link", { name: "Agents", exact: true }).click();
  await p.getByText("KT-L-001").click();
  await expect(p.getByText("SIGNATURE VALID")).toBeVisible();
  await expect(p.getByText("ELIGIBLE")).toBeVisible();
});

test("open demo workspace (demo wallet W-H)", async ({ page: p }) => {
  await p.goto("/login");
  await p.getByRole("button", { name: /Open demo workspace/ }).click();
  await expect(p.getByRole("heading", { name: "Shared payment hub" })).toBeVisible({ timeout: 30_000 });
  await expect(p.getByText("Passports verified")).toBeVisible({ timeout: 30_000 });
  await expect(p.getByText(/3 transfers into W-H totalling 300 TXU/)).toBeVisible();
});
