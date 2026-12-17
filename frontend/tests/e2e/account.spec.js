import { expect, test } from "@playwright/test";

const initialPassword = "password";
const updatedPassword = "password8";

async function showRegistration(page) {
  const heading = page.locator(".auth-form-heading h2");
  await expect(heading).toBeVisible();
  if ((await heading.textContent()).trim() !== "Create your account") {
    await page.getByRole("button", { name: "Create an account" }).click();
    await expect(heading).toHaveText("Create your account");
  }
}

async function createAccount(page, { name, email, password = initialPassword, bookedDate = "2030-10-20", locations, licenseTypes = ["G"] }) {
  await showRegistration(page);
  await page.getByLabel("YOUR NAME").fill(name);
  await page.getByLabel("EMAIL ADDRESS").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByLabel("Confirm password").fill(password);
  await page.getByLabel("BOOKED TEST DATE").fill(bookedDate);
  for (const option of await page.locator(".choice-group .check-option").all()) {
    const type = (await option.innerText()).trim();
    await option.locator("input").setChecked(licenseTypes.includes(type));
  }
  for (const option of await page.locator(".location-options .check-option").all()) {
    const location = (await option.innerText()).trim();
    await option.locator("input").setChecked(locations.includes(location));
  }
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "How the alerts work" })).toBeVisible();
  await expect(page.getByText("Email setup needed", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Overview" }).click();
}

async function scan(page) {
  await page.getByRole("button", { name: "Check for earlier dates" }).click();
  await expect(page.getByRole("status")).toBeVisible();
}

async function openHistory(page) {
  const historyNav = page.getByRole("button", { name: "Alert history" });
  await expect(historyNav.locator("svg")).toHaveCount(0);
  await expect(historyNav.locator("b")).toHaveCount(0);
  await historyNav.click();
  await expect(page.getByRole("heading", { name: "Notification history" })).toBeVisible();
}

test("updates password and centre, scans matches, and exports account history", async ({ page }) => {
  const email = `driver-${Date.now()}@example.test`;
  await page.goto("/");
  await createAccount(page, { name: "E2E Driver", email, bookedDate: "2030-10-10", locations: ["Barrie"] });
  await page.reload();
  await expect(page.getByRole("heading", { name: /Welcome back, E2E Driver/ })).toBeVisible();

  await page.getByRole("button", { name: "Account", exact: true }).click();
  await page.getByText("Change password", { exact: true }).click();
  await page.getByLabel("Current password").fill("wrong-password");
  await page.getByLabel("New password", { exact: true }).fill(updatedPassword);
  await page.getByLabel("Confirm new password").fill(updatedPassword);
  await page.getByRole("checkbox", { name: "Barrie", exact: true }).uncheck();
  await page.getByRole("checkbox", { name: "Orillia", exact: true }).check();
  await page.getByRole("button", { name: "Save account settings" }).click();
  await expect(page.getByRole("alert")).toHaveText("Your current password is incorrect.");

  await page.getByLabel("Current password").fill(initialPassword);
  await page.getByRole("button", { name: "Save account settings" }).click();
  await expect(page.getByRole("status")).toHaveText("Your account settings have been saved.");
  await page.getByRole("button", { name: "Overview" }).click();
  await expect(page.getByText("Oct 10, 2030", { exact: true })).toBeVisible();
  await scan(page);
  await expect(page.getByRole("status")).toContainText("Earlier dates found");
  await expect(page.getByText("September 20, 2030").first()).toBeVisible();
  await expect(page.getByText("September 22, 2030")).toHaveCount(0);
  await expect(page.getByText("October 15, 2030")).toHaveCount(0);

  await openHistory(page);
  await expect(page.locator(".alert-table tbody tr")).toHaveCount(1);
  await expect(page.locator(".alert-table tbody")).toContainText("Orillia");
  await page.getByRole("textbox", { name: "Search alert history" }).fill("Orillia");
  await expect(page.getByText("1 record", { exact: true })).toBeVisible();
  await page.getByLabel("TEST CENTRE").selectOption("Orillia");
  await expect(page.locator(".alert-table tbody tr")).toHaveCount(1);
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download CSV" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("road-test-alert-history.csv");

  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByLabel("EMAIL ADDRESS").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(initialPassword);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveText("Email or password is incorrect.");
  await page.getByLabel("Password", { exact: true }).fill(updatedPassword);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Welcome back, E2E Driver/ })).toBeVisible();
  await expect(page.getByText("Oct 10, 2030", { exact: true })).toBeVisible();
});

test("filters availability and keeps different users' alerts separate", async ({ page }) => {
  const firstEmail = `driver-one-${Date.now()}@example.test`;
  const secondEmail = `driver-two-${Date.now()}@example.test`;
  await page.goto("/");
  await createAccount(page, { name: "Driver One", email: firstEmail, bookedDate: "2030-10-10", locations: ["Barrie", "Orillia"] });
  await scan(page);
  await expect(page.getByText("September 22, 2030").first()).toBeVisible();
  await expect(page.getByText("September 20, 2030").first()).toBeVisible();
  await expect(page.getByText("October 15, 2030")).toHaveCount(0);
  await expect(page.getByText("September 18, 2030")).toHaveCount(0);

  await openHistory(page);
  await expect(page.locator(".alert-table tbody tr")).toHaveCount(2);
  await page.getByLabel("TEST CENTRE").selectOption("Barrie");
  await expect(page.locator(".alert-table tbody tr")).toHaveCount(1);
  await page.getByLabel("TEST CENTRE").selectOption("all");
  await page.getByRole("textbox", { name: "Search alert history" }).fill("Orillia");
  await expect(page.locator(".alert-table tbody tr")).toHaveCount(1);
  await page.getByRole("textbox", { name: "Search alert history" }).fill("");

  await page.getByRole("button", { name: "Sign out" }).click();
  await createAccount(page, { name: "Driver Two", email: secondEmail, bookedDate: "2030-10-10", locations: ["Orillia"], licenseTypes: ["G2"] });
  await scan(page);
  await expect(page.getByText("September 18, 2030").first()).toBeVisible();
  await expect(page.getByText("September 20, 2030")).toHaveCount(0);
  await expect(page.getByText("September 22, 2030")).toHaveCount(0);
  await openHistory(page);
  await expect(page.locator(".alert-table tbody tr")).toHaveCount(1);
  await expect(page.locator(".alert-table tbody")).toContainText("Orillia");
  await page.getByRole("button", { name: "Account", exact: true }).click();
  await expect(page.getByRole("checkbox", { name: "G2", exact: true })).toBeChecked();
  await expect(page.getByRole("checkbox", { name: "G", exact: true })).not.toBeChecked();

  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByLabel("EMAIL ADDRESS").fill(firstEmail);
  await page.getByLabel("Password", { exact: true }).fill(initialPassword);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await openHistory(page);
  await expect(page.locator(".alert-table tbody tr")).toHaveCount(2);
  await expect(page.locator(".alert-table tbody")).toContainText("Barrie");
  await expect(page.locator(".alert-table tbody")).not.toContainText("G2");
});

test("saves paused email alerts and automatic check frequency", async ({ page }) => {
  const email = `preferences-${Date.now()}@example.test`;
  await page.goto("/");
  await createAccount(page, { name: "Preference Driver", email, locations: ["Barrie"] });
  await page.getByRole("button", { name: "Account", exact: true }).click();
  await page.locator(".settings-alert-preference input").uncheck();
  await page.getByLabel("Automatic check frequency").selectOption("360");
  await page.getByRole("button", { name: "Save account settings" }).click();
  await expect(page.getByRole("status")).toHaveText("Your account settings have been saved.");

  await page.reload();
  await page.getByRole("button", { name: "Account", exact: true }).click();
  await expect(page.locator(".settings-alert-preference input")).not.toBeChecked();
  await expect(page.getByLabel("Automatic check frequency")).toHaveValue("360");
});

test("requests password recovery without revealing whether an account exists", async ({ page }) => {
  const email = `recovery-${Date.now()}@example.test`;
  const genericMessage = "If an account exists for that email, a password reset link will be sent.";
  await page.goto("/");
  await createAccount(page, { name: "Recovery Driver", email, locations: ["Barrie"] });
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByRole("button", { name: "Log in" }).click();
  await page.getByRole("button", { name: "Reset it" }).click();
  await page.getByLabel("EMAIL ADDRESS").fill(email);
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByRole("status")).toHaveText(genericMessage);

  await page.getByLabel("EMAIL ADDRESS").fill("missing@example.test");
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByRole("status")).toHaveText(genericMessage);
});

test("verifies an email from its confirmation link", async ({ page }) => {
  await page.route("**/api/auth/email-verification/complete", (route) => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({ user: { id: 21, email: "verified@example.test", emailVerified: true } }),
  }));
  await page.goto("/#verify-email?token=browser-test-token");
  await expect(page.getByRole("status")).toHaveText("Your email is verified. Automatic alerts are now enabled.");
  await expect(page).not.toHaveURL(/verify-email/);
});

test("shows the verification action in the main banner and sends another link", async ({ page }) => {
  const email = `verify-${Date.now()}@example.test`;
  await page.goto("/");
  await createAccount(page, { name: "Verify Driver", email, locations: ["Barrie"] });
  await page.getByRole("button", { name: "How it works", exact: true }).click();
  await expect(page.getByText("Verify your email to receive automatic alerts")).toBeVisible();
  await expect(page.getByRole("button", { name: "Email verification needed. Open account settings" })).toHaveCount(0);
  await page.getByRole("button", { name: "Resend verification email" }).click();
  await expect(page.getByRole("alert")).toHaveText("Email delivery is not configured or is unavailable. Try again later.");
});

test("removes the verification banner after the email is verified", async ({ page }) => {
  const email = `verified-${Date.now()}@example.test`;
  await page.goto("/");
  await createAccount(page, { name: "Verified Driver", email, locations: ["Barrie"] });
  const { user } = await page.evaluate(async () => (await fetch("/api/me")).json());
  await page.route("**/api/auth/email-verification/complete", (route) => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({ user: { ...user, emailVerified: true } }),
  }));
  await page.getByRole("button", { name: "How it works", exact: true }).click();
  await expect(page.getByText("Verify your email to receive automatic alerts")).toBeVisible();

  await page.goto("/#verify-email?token=browser-test-token");
  await expect(page.getByRole("status")).toContainText("Email verified");
  await expect(page.getByText("Verify your email to receive automatic alerts")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Email verification needed. Open account settings" })).toHaveCount(0);
});

test("refreshes verification status when returning to the app", async ({ page }) => {
  const email = `returning-${Date.now()}@example.test`;
  await page.goto("/");
  await createAccount(page, { name: "Returning Driver", email, locations: ["Barrie"] });
  const { user } = await page.evaluate(async () => (await fetch("/api/me")).json());
  await page.route("**/api/me", (route) => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({ user: { ...user, emailVerified: true } }),
  }));
  await page.getByRole("button", { name: "Account", exact: true }).click();
  await expect(page.getByText("Verify your email to receive automatic alerts")).toBeVisible();
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(page.getByText("Verify your email to receive automatic alerts")).toHaveCount(0);
  await page.getByRole("button", { name: "Overview", exact: true }).click();
  await expect(page.getByRole("button", { name: "Email verification needed. Open account settings" })).toHaveCount(0);
});

test("accepts a password reset link and returns to sign in", async ({ page }) => {
  await page.route("**/api/auth/password-reset/complete", (route) => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({ ok: true }),
  }));
  await page.goto("/#reset-password?token=browser-test-token");
  await expect(page.getByRole("heading", { name: "Choose a new password" })).toBeVisible();
  await page.getByLabel("New password", { exact: true }).fill("NewPassword8");
  await page.getByLabel("Confirm new password", { exact: true }).fill("NewPassword8");
  await page.getByRole("button", { name: "Reset password" }).click();
  await expect(page.getByRole("status")).toHaveText("Your password has been reset. Sign in with your new password.");
  await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
  await expect(page).not.toHaveURL(/reset-password/);
});

test("shows an empty history and rejects an incorrect sign-in", async ({ page }) => {
  const email = `empty-${Date.now()}@example.test`;
  await page.goto("/");
  await createAccount(page, { name: "Empty History", email, locations: ["Barrie"] });
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByLabel("EMAIL ADDRESS").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("wrong-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveText("Email or password is incorrect.");
  await page.getByLabel("Password", { exact: true }).fill(initialPassword);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await openHistory(page);
  await expect(page.getByText("No matching appointments in your alert history yet.")).toBeVisible();
  await expect(page.locator(".alert-table tbody tr")).toHaveCount(1);
});
