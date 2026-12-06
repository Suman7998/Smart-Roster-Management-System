import { expect, test } from "@playwright/test";

test("a manager can see the every-open-day staffing default", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email address").fill("manager@example.test");
  await page.getByLabel("Password").fill("RosterDemo2026!");
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page.getByRole("heading", { name: "Good morning, team" })).toBeVisible();

  await page.goto("/configuration");
  await expect(page.getByRole("heading", { name: "Coverage & calendars" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Every open day" }).first()).toBeVisible();
});
