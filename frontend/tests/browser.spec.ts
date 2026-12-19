import { test, expect } from "@playwright/test";
for (const reducedMotion of ["reduce", "no-preference"] as const) {
  test.describe(reducedMotion, () => {
    test.use({ reducedMotion });
    test("register, seal and sign in", async ({ page: p }) => {
      await p.goto("/register");
      await p.getByLabel("Username").fill("tester" + Date.now());
      await p.locator("[name=password]").fill("testonly1234");
      await p.locator("[name=invite_code]").fill("FOMO");
      await p.getByRole("button", { name: "Create account" }).click();
      await expect(p.getByText("Invitation accepted")).toBeVisible();
      await expect(p).toHaveURL(/login$/);
      await p.locator("[name=password]").fill("testonly1234");
      await p.getByRole("button", { name: "Sign in" }).click();
      await expect(p.getByText("New case")).toBeVisible();
      await expect(p.getByText("Invitation accepted")).toHaveCount(0);
      await p.getByText("New case").click();
      await p.getByText("Create case").click();
      await p.getByText("Run investigation").click();
      await expect(p.getByText("Passports verified")).toBeVisible();
    });
    test("timeline, board, focus and keyboard", async ({ page: p }) => {
      await p.goto("/");
      await p.getByText("Open demo workspace").click();
      await expect(p.locator("input[type=range]")).toHaveAttribute("max", "3");
      await p.getByRole("slider").press("ArrowLeft");
      await expect(p.getByText("↓ 300 TXU")).toBeVisible();
      await expect(p.getByText("↑ 0 TXU")).toBeVisible();
      await p.locator("nav").getByText("Evidence").click();
      let card = p.locator(".pin").filter({ hasText: "T04" });
      await expect(card).toBeVisible();
      await card.focus();
      await expect(card).toBeFocused();
      await card.press("Enter");
      await expect(p.getByRole("dialog")).toBeVisible();
      await p.keyboard.press("Escape");
      await expect(card).toBeFocused();
    });
    test("deep link, passport, revoked check", async ({ page: p }) => {
      await p.goto("/cases/014/evidence?record=T04");
      await p.getByText("Open demo workspace").click();
      await expect(p.getByRole("dialog", { name: "T04" })).toBeVisible();
      await p.keyboard.press("Escape");
      await p.locator("nav").getByText("Agents").click();
      await p.getByText("KT-L-001").click();
      await expect(p.getByText("ELIGIBLE")).toBeVisible();
      await p.route("**/api/agents/passports/verify", (route) =>
        route.fulfill({
          json: { signature_valid: true, authorized: false, status: "revoked" },
        }),
      );
      await p.getByLabel("Signed JWS").fill("revoked.test.fixture");
      await p.getByText("Verify", { exact: true }).click();
      await expect(p.getByText("REVOKED")).toBeVisible();
      await expect(p.getByText("SIGNATURE VALID")).toHaveCount(2);
    });
  });
}
test("release, review and export", async ({ page: p }) => {
  await p.goto("/");
  await p.getByText("Open demo workspace").click();
  await p.locator("nav").getByText("Evidence").click();
  await p.getByText("P01 · Reference").click();
  await expect(p.getByText(/P01 · Reference added/)).toBeVisible();
  await p.locator("nav").getByText("Reports").click();
  await p.getByLabel("Review note").fill("Checked scope");
  await p.getByRole("button", { name: "Accept" }).click();
  await expect(p.getByText("Accepted")).toBeVisible();
  for (let type of ["HTML", "JSON"]) {
    let d = p.waitForEvent("download");
    await p.getByText("Export " + type).click();
    expect((await d).suggestedFilename()).toContain(type.toLowerCase());
  }
});
