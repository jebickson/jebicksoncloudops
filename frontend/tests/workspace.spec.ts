import { expect, test } from "@playwright/test";

test("landing, demo, project CRUD, simulated deployment and secret masking", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /From commit/ })).toBeVisible();
  await page.getByRole("link", { name: "Launch demo" }).click();
  await expect(page.getByRole("heading", { name: "Overview", exact: true })).toBeVisible();
  await expect(page.getByText("Demo environment", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "New project" }).click();
  await page.getByLabel("Project name").fill("Browser integration project");
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page.getByRole("heading", { name: "Browser integration project" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Browser integration project" })).toBeVisible();
  await page.getByRole("button", { name: "Edit project", exact: true }).click();
  await page.getByLabel("Project name").fill("Browser project updated");
  await page.getByRole("button", { name: "Save project" }).click();
  await expect(page.getByRole("heading", { name: "Browser project updated" })).toBeVisible();
  await page.getByRole("link", { name: "Deploy", exact: true }).click();
  await page.getByRole("button", { name: "Create deployment" }).click();
  await expect(page.getByText("Simulated deployment completed.")).toBeVisible();
  await page.getByRole("navigation", { name: "Workspace navigation" }).getByRole("link", { name: "Environment Variables" }).click();
  await page.getByRole("button", { name: "Add variable" }).click();
  await page.getByRole("dialog").getByRole("combobox", { name: "Project", exact: true }).selectOption({ label: "Browser project updated" });
  await page.getByLabel("Name", { exact: true }).fill("EXAMPLE_SECRET");
  await page.getByLabel("Secret value").fill("example-not-a-real-secret");
  await page.getByRole("button", { name: "Save variable" }).click();
  await expect(page.getByText("EXAMPLE_SECRET", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Secret value masked")).toBeVisible();
  await expect(page.getByText("example-not-a-real-secret")).toHaveCount(0);
  await page.getByRole("navigation", { name: "Workspace navigation" }).getByRole("link", { name: "Projects", exact: true }).click();
  await page.getByRole("button", { name: "Delete Browser project updated" }).click();
  await page.getByRole("button", { name: "Delete project", exact: true }).click();
  await expect(page.getByText("Project deleted.")).toBeVisible();
  await expect(page.getByText("Browser project updated", { exact: true })).toHaveCount(0);
});

test("all navigation routes and command palette", async ({ page }) => {
  await page.goto("/workspace/overview");
  const nav = page.getByRole("navigation", { name: "Workspace navigation" });
  for (const name of ["Projects", "Deployments", "Containers", "Kubernetes", "Pipelines", "Monitoring", "Logs",
    "Environment Variables", "Databases", "AI Assistant", "Cost Analytics", "Security", "Teams", "Notifications",
    "Documentation", "Settings", "Overview"]) {
    await nav.getByRole("link", { name, exact: true }).click();
    await expect(page.getByRole("heading", { name, exact: true, level: 1 })).toBeVisible();
  }
  await page.getByRole("button", { name: "Search workspace" }).click();
  await page.getByPlaceholder("Search pages or projects…").fill("Kubernetes");
  await page.getByRole("dialog").getByRole("link", { name: "Kubernetes", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Kubernetes", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "View YAML" }).first().click();
  await expect(page.getByRole("dialog")).toContainText("apiVersion");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("mobile navigation and dashboard fit a narrow viewport", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("button", { name: "Open navigation" }).click();
  await expect(page.getByRole("navigation", { name: "Main navigation" })).toBeVisible();
  await page.getByRole("link", { name: "Launch demo" }).click();
  await page.getByRole("button", { name: "Open sidebar" }).click();
  await page.getByRole("navigation", { name: "Workspace navigation" }).getByRole("link", { name: "Projects", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Projects", exact: true, level: 1 })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test("demo operations and persistent appearance settings", async ({ page }) => {
  await page.goto("/workspace/containers");
  const container = page.getByRole("row").filter({ hasText: "web-platform" });
  await container.getByRole("button", { name: "Stop", exact: true }).click();
  await expect(container.getByText("Stopped", { exact: true })).toBeVisible();
  await container.getByRole("button", { name: "Start", exact: true }).click();
  await expect(container.getByText("Running", { exact: true })).toBeVisible();
  await page.goto("/workspace/costs");
  await page.getByRole("button", { name: "Set budget" }).click();
  await page.getByRole("spinbutton", { name: "Monthly budget (USD)" }).fill("60");
  await page.getByRole("button", { name: "Save budget" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Estimated spending exceeds" })).toBeVisible();
  await page.goto("/workspace/assistant");
  await page.getByRole("textbox", { name: "Symptoms or log excerpt" }).fill("The build found an old lockfile.");
  await page.getByRole("button", { name: "Analyze issue" }).click();
  await expect(page.getByText(/Regenerate and commit the lockfile/)).toBeVisible();
  await page.goto("/workspace/settings");
  await page.getByRole("combobox", { name: "Appearance" }).selectOption("light");
  await page.getByRole("button", { name: "Save preferences" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
});
