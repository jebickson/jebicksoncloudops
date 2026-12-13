import { expect, test } from "@playwright/test";

test.skip(process.env.E2E_AUTH_MODE !== "production", "Requires a production-mode FastAPI instance with test PostgreSQL");

test("cookie authentication through the Next.js proxy", async ({ page, context }) => {
  const email = "e2e-" + Date.now() + "@example.com";
  const password = "Temporary-integration-test-57!";
  await page.goto("/workspace/overview");
  await expect(page).toHaveURL(/\/auth\/login$/);
  await page.getByRole("link", { name: "Create an account" }).click();
  await expect(page).toHaveURL(/\/auth\/register$/);
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await expect(page.getByLabel("Email address")).toHaveValue(email);
  await page.getByRole("button", { name: "Create your account" }).click();
  await expect(page.getByRole("heading", { name: "Overview", exact: true })).toBeVisible();
  await expect(page.getByText("Demo environment", { exact: true })).toHaveCount(0);
  const before = await context.cookies();
  expect(before.filter(cookie => /jebi[_-](access|refresh)$/.test(cookie.name))).toHaveLength(2);
  expect(before.filter(cookie => /jebi[_-](access|refresh)$/.test(cookie.name)).every(cookie => cookie.httpOnly)).toBe(true);
  expect(await page.evaluate(() => Object.keys(localStorage).filter(key => /auth|token|jebi-demo/i.test(key)))).toEqual([]);
  await context.clearCookies({ name: /jebi[_-]access$/ });
  await page.reload();
  await expect(page.getByRole("heading", { name: "Overview", exact: true })).toBeVisible();
  const previousRefresh = before.find(cookie => /jebi[_-]refresh$/.test(cookie.name))?.value;
  expect((await context.cookies()).find(cookie => /jebi[_-]refresh$/.test(cookie.name))?.value).not.toBe(previousRefresh);
  await page.getByRole("button", { name: "Account menu" }).click();
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(page).toHaveURL(/\/$/);
  await page.goto("/workspace/projects");
  await expect(page).toHaveURL(/\/auth\/login$/);
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Overview", exact: true })).toBeVisible();
});
