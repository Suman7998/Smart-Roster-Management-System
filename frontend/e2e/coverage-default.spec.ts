import { expect, test } from "@playwright/test";

test("a manager can configure an every-open-day staffing rule", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email address").fill("manager@example.test");
  await page.getByLabel("Password").fill("RosterDemo2026!");
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page.getByRole("heading", { name: "Good morning, team" })).toBeVisible();

  await page.getByRole("link", { name: "Coverage & calendars" }).click();
  await expect(page.getByRole("heading", { name: "Coverage & calendars" })).toBeVisible();
  const form = page.locator("form").filter({ has: page.getByRole("button", { name: "Add coverage" }) });
  await form.getByLabel("Brand · process").selectOption({ index: 1 });
  await form.getByLabel("Weekday or default").selectOption("");
  await form.getByRole("button", { name: "Add coverage" }).click();

  await expect(page.getByRole("status")).toHaveText("Saved successfully.");
  await expect(page.getByRole("cell", { name: "Every open day" }).first()).toBeVisible();
});
