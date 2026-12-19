import { expect, test } from "@playwright/test";

const user = `e2e_${Date.now().toString(36)}`;
const password = "e2e-password-long-enough";

test("registration through R05 revision, stale review, decision and report export", async ({ page }) => {
  // Register with the invite, then sign in.
  await page.goto("/register");
  await page.getByLabel("Username").fill(user);
  await page.getByLabel("Password").fill(password);
  await page.getByLabel("Invite code").fill("e2e-test-invite-001");
  await page.getByRole("button", { name: "Create analyst account" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Mission Control" })).toBeVisible();
  await expect(page.getByText("Database")).toBeVisible();

  // Create the seed-42 shared hub case and investigate W-H.
  await page.getByRole("button", { name: "Create synthetic case" }).click();
  await expect(page.getByRole("heading", { name: "Shared payment hub" })).toBeVisible();
  await page.getByRole("button", { name: "Investigate" }).click();
  await expect(page.getByText("verification.passed")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/report\.committed/)).toBeVisible({ timeout: 30_000 });

  // Table alternative and source records for T01.
  await page.getByRole("button", { name: "table" }).click();
  await page.getByRole("button", { name: "T01", exact: true }).click();
  const drawer = page.getByRole("complementary", { name: "Evidence drawer" });
  await expect(drawer.getByText("W-A → W-H")).toBeVisible();
  await expect(drawer.getByText("2026-03-14 13:00 UTC").first()).toBeVisible();

  // Findings: v1 alternative is untested, R05 is nowhere.
  await page.getByRole("link", { name: "Findings", exact: true }).click();
  await expect(page.getByText("3 transfers into W-H totalling 300 TXU")).toBeVisible();
  await expect(page.getByText("untested", { exact: true })).toBeVisible();
  await expect(page.getByText("R05")).toHaveCount(0);

  // Evidence board: release R05 and watch the change of mind.
  await page.getByRole("link", { name: "Evidence board", exact: true }).click();
  await page.getByRole("button", { name: /Release R05/ }).click();
  await expect(page.getByText("Version comparison")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/v1 \(run_[0-9a-f]+\) → v2/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("heading", { name: "Revised interpretation" })).toBeVisible();
  await expect(page.getByText("Purpose of the outgoing transfer(s) T04 is unknown.").first()).toBeVisible();

  // Stale review on the original report is rejected; the current one is accepted.
  await page.getByRole("link", { name: /Open original v1 report/ }).click();
  await expect(page.getByText(/Not reviewable/)).toBeVisible();
  await page.getByRole("button", { name: "Accept" }).click();
  await expect(page.getByRole("alert")).toContainText("STALE_REVIEW");
  await page.getByLabel("Report for run").selectOption({ index: 0 });
  await expect(page.getByText(/This is the latest completed run/)).toBeVisible();
  await page.getByLabel("Note (stored as text)").fill("R05 noted <b>not bold</b>");
  await page.getByRole("button", { name: "Accept" }).click();
  await expect(page.getByText("R05 noted <b>not bold</b>")).toBeVisible();

  // Export: JSON download and printable HTML in its own document.
  const dl = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download JSON" }).click();
  const file = await dl;
  expect(file.suggestedFilename()).toMatch(/^fomo-case\d+-run_[0-9a-f]+\.json$/);
  const popup = page.waitForEvent("popup");
  await page.getByRole("button", { name: "Printable HTML" }).click();
  const report = await popup;
  await expect(report.getByText("FOMO").first()).toBeVisible();

  // Passport stamps on the run page.
  await page.getByRole("link", { name: "Inspector", exact: true }).click();
  await page.getByRole("link", { name: /Full run detail/ }).click();
  await expect(page.getByText(/Passport stamps \(\d+\)/)).toBeVisible();
  await expect(page.getByText("signature valid").first()).toBeVisible();

  // Logout revokes the session; protected pages bounce to sign-in.
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/cases");
  await expect(page).toHaveURL(/\/login$/);
});

test("public reference (Olostep pack, fake transport) is cited as guidance, never as support", async ({ page }) => {
  const name = `e2e_ref_${Date.now().toString(36)}`;
  await page.goto("/register");
  await page.getByLabel("Username").fill(name);
  await page.getByLabel("Password").fill(password);
  await page.getByLabel("Invite code").fill("e2e-test-invite-001");
  await page.getByRole("button", { name: "Create analyst account" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Mission Control" })).toBeVisible();
  await page.getByRole("button", { name: "Create synthetic case" }).click();
  await page.getByRole("button", { name: "Investigate" }).click();
  await expect(page.getByText(/report\.committed/)).toBeVisible({ timeout: 30_000 });

  await page.getByRole("link", { name: "Evidence board", exact: true }).click();
  await expect(page.getByText(/Release public reference/).first()).toBeVisible();
  await page.getByRole("button", { name: "Release P01 (expected v1)" }).click();
  await expect(page.getByText(/v1 \(run_[0-9a-f]+\) → v2/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/Public guidance added: P01/)).toBeVisible();
  await expect(page.getByText("(status unchanged)")).toBeVisible();
  await expect(page.getByText("public guidance", { exact: true })).toBeVisible();

  await page.getByRole("link", { name: "Findings", exact: true }).click();
  await expect(page.getByText(/never counted as support/)).toBeVisible();
  await expect(page.getByText("untested", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Open record P01" }).first().click();
  const drawer = page.getByRole("complementary", { name: "Evidence drawer" });
  await expect(drawer.getByText("public reference · via Olostep")).toBeVisible();
  await expect(drawer.getByText(/https:\/\/www\.fatf-gafi\.org\/guidance/)).toBeVisible();
  await expect(drawer.locator("a")).toHaveCount(0);
});
