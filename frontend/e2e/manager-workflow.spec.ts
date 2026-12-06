import { expect, test } from "@playwright/test";

test("a manager signs in and opens employee, comp-off, roster, and coverage-report workflows", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email address").fill("manager@example.test");
  await page.getByLabel("Password").fill("RosterDemo2026!");
  await page.getByRole("button", { name: /sign in/i }).click();

  await expect(page.getByRole("heading", { name: "Good morning, team" })).toBeVisible();
  await expect(page.getByText("Database connected")).toBeVisible();
  await page.screenshot({ path: "../docs/screenshots/manager-dashboard.png", fullPage: true });
  await page.getByRole("link", { name: "Employees" }).click();
  await expect(page.getByRole("heading", { name: "Employees" })).toBeVisible();
  await expect(page.getByText("36 employees", { exact: true })).toBeVisible();
  await page.screenshot({ path: "../docs/screenshots/employee-directory.png", fullPage: true });
  await page.getByRole("link", { name: "Comp-off requests" }).click();
  await expect(page.getByRole("heading", { name: "Comp-off requests" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Request comp-off" })).toBeVisible();
  await page.getByRole("link", { name: "Roster planner" }).click();
  await expect(page.getByRole("heading", { name: "Roster planner" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Monthly roster calendar" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Day status" })).toBeVisible();
  await page.getByRole("link", { name: "Reports" }).click();
  await expect(page.getByRole("heading", { name: "Workload & coverage" })).toBeVisible();
  await expect(page.getByText("Daily coverage by brand and process")).toBeVisible();
});
