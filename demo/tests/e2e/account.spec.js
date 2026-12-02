import { expect, test } from "@playwright/test";

test("sign up, update a manually changed test date, scan, review, export, and sign in", async ({ page }) => {
  const email = `driver-${Date.now()}@example.test`;
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Create your account" })).toBeVisible();

  await page.getByLabel("YOUR NAME").fill("E2E Driver");
  await page.getByLabel("EMAIL ADDRESS").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("password");
  await page.getByLabel("Confirm password").fill("password");
  await page.getByLabel("BOOKED TEST DATE").fill("2030-10-20");
  await page.getByRole("checkbox", { name: "Barrie" }).check();
  await page.getByRole("button", { name: "Create account" }).click();

  await expect(page.getByRole("heading", { name: "How the alerts work" })).toBeVisible();
  await expect(page.getByText("Email setup needed", { exact: true })).toBeVisible();
  await expect(page.locator(".topbar-account")).toHaveClass(/has-email-warning/);
  await page.getByRole("button", { name: "Overview" }).click();
  await page.reload();
  await expect(page.getByRole("heading", { name: /Welcome back, E2E Driver/ })).toBeVisible();

  await page.getByRole("button", { name: "Account", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Account", exact: true })).toBeVisible();
  await page.getByLabel("Current password").fill("password");
  await page.getByLabel("New password", { exact: true }).fill("password8");
  await page.getByLabel("Confirm new password").fill("password8");
  await page.getByLabel("BOOKED TEST DATE").fill("2030-10-10");
  await page.getByRole("button", { name: "Save account settings" }).click();
  await expect(page.getByRole("status")).toHaveText("Your account settings have been saved.");

  await page.getByRole("button", { name: "Overview" }).click();
  await expect(page.getByText("Oct 10, 2030", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Book or manage on DriveTest" })).toHaveAttribute("href", "https://booking.drivetest.ca/");
  await page.getByRole("button", { name: "Check for earlier dates" }).click();
  await expect(page.getByText("September 22, 2030").first()).toBeVisible();
  await expect(page.getByText("October 15, 2030")).toHaveCount(0);

  await page.getByRole("button", { name: "Alert history" }).click();
  await expect(page.getByRole("heading", { name: "Notification history" })).toBeVisible();
  await expect(page.getByText("September 22, 2030").first()).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "EMAIL" })).toBeVisible();
  await expect(page.getByText("Email failed").first()).toBeVisible();
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download CSV" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("road-test-alert-history.csv");

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Create your account" })).toBeVisible();
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByLabel("EMAIL ADDRESS").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("password8");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Welcome back, E2E Driver/ })).toBeVisible();
  await expect(page.getByText("Oct 10, 2030", { exact: true })).toBeVisible();
});
