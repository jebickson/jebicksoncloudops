import { expect, test } from "@playwright/test";

for (const action of ["login", "register"] as const) {
  test(`${action} retries configuration reads and releases the form after an upstream failure`, async ({ page }) => {
    let reads = 0;
    let writes = 0;
    await page.route("**/api/auth/config", async route => {
      reads++;
      if (reads === 1) {
        await route.fulfill({ status: 503, json: { detail: "Starting" } });
        return;
      }
      await route.fulfill({ json: { demo: false, email: false, github: false } });
    });
    await page.route(`**/api/auth/${action}`, async route => {
      writes++;
      await route.fulfill({ status: 504, json: { detail: "The backend took too long to respond." } });
    });
    await page.goto(`/auth/${action}`);
    await page.getByLabel("Email address").fill("probe@example.com");
    await page.getByLabel("Password", { exact: true }).fill("example-test-password");
    const submit = page.getByRole("button", {
      name: action === "login" ? "Sign in" : "Create your account", exact: true,
    });
    await submit.click();
    await expect(page.getByText("The backend took too long to respond.")).toBeVisible();
    await expect(submit).toBeEnabled();
    expect(reads).toBe(2);
    expect(writes).toBe(1);
  });
}
