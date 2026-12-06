import { expect, test } from "@playwright/test";

test("a manager can edit, deactivate, and reactivate a public holiday", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email address").fill("manager@example.test");
  await page.getByLabel("Password").fill("RosterDemo2026!");
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page.getByRole("heading", { name: "Good morning, team" })).toBeVisible();

  await page.getByRole("link", { name: "Holiday calendar" }).click();
  const holiday = page.getByRole("row", { name: /Demo New Cycle/ });
  await expect(holiday).toBeVisible();
  await holiday.getByRole("button", { name: "Edit" }).click();
  await page.getByLabel("Holiday name").fill("Demo New Cycle E2E");
  await page.getByLabel("Region").fill("E2E test region");
  await page.getByRole("button", { name: "Save changes" }).click();

  const updatedHoliday = page.getByRole("row", { name: /Demo New Cycle E2E/ });
  await expect(updatedHoliday).toContainText("E2E test region");
  await updatedHoliday.getByRole("button", { name: "Deactivate" }).click();
  await expect(updatedHoliday).toContainText("Inactive");
  await updatedHoliday.getByRole("button", { name: "Reactivate" }).click();
  await expect(updatedHoliday).toContainText("Active");
});
