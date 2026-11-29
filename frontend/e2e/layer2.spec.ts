import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

// Layer 2 demonstration: author, build and run Hello World entirely in the
// browser, executed for real in Docker by the backend.

async function createProject(page: Page, name: string) {
  await page.goto("/");
  await page.getByLabel("New project name").fill(name);
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");
}

test("build and run Hello World, then a greeting", async ({ page }) => {
  await createProject(page, "Hello Run");
  await expect(page.getByText("Provider: Demo")).toBeVisible();

  // An empty program is invalid.
  await page.getByRole("button", { name: "Validate" }).click();
  await expect(page.getByText("Validation failed.")).toBeVisible();
  await expect(page.getByText("no entry method 'run'")).toBeVisible();

  await page.getByLabel("Component responsibility").fill("Provide the entry point.");
  await page.getByRole("button", { name: "+ Add method" }).click();
  await page.getByLabel("Method name").fill("run");
  await page.getByLabel("Return type").selectOption("String");
  await page.getByLabel("Method description").fill('Return the string "Hello World".');

  // Build saves unsaved edits first.
  await page.getByRole("button", { name: "Build" }).click();
  await expect(page.getByText("Build succeeded.")).toBeVisible();
  await expect(page.getByText("All changes saved")).toBeVisible();
  await expect(page.getByLabel("Generated source")).toContainText("def run(self) -> str:");
  await expect(page.getByLabel("Generated source")).toContainText("return 'Hello World'");

  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByLabel("Run result")).toContainText("Hello World", { timeout: 60_000 });

  // Accept a name.
  await page.getByRole("button", { name: "+ Add parameter" }).click();
  await page.getByLabel("Parameter name").fill("name");
  await page
    .getByLabel("Method description")
    .fill("Return a friendly greeting using the supplied name.");
  await page.getByRole("button", { name: "Build" }).click();
  await expect(page.getByLabel("Generated source")).toContainText("def run(self, name: str) -> str:");

  await page.getByLabel("Argument name").fill("Archie");
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByLabel("Run result")).toContainText("Hello, Archie!", { timeout: 60_000 });
});

test("unsupported descriptions produce a compilation error", async ({ page }) => {
  await createProject(page, "Unsupported");
  await page.getByLabel("Component responsibility").fill("Entry point.");
  await page.getByRole("button", { name: "+ Add method" }).click();
  await page.getByLabel("Method name").fill("run");
  await page.getByLabel("Method description").fill("Solve world hunger.");

  await page.getByRole("button", { name: "Build" }).click();

  await expect(page.getByText("Build failed.")).toBeVisible();
  await expect(
    page.locator("ul.diagnostics").getByText("does not support this behavior description"),
  ).toBeVisible();
  await expect(page.getByLabel("Build console")).toContainText("failed");
  await expect(page.getByRole("button", { name: "Run", exact: true })).toHaveCount(0);
});

test("build console shows per-method progress", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("New project name").fill("Console");
  await page.getByRole("button", { name: "Create" }).click();
  await page.getByLabel("Component responsibility").fill("Entry point.");
  await page.getByRole("button", { name: "+ Add method" }).click();
  await page.getByLabel("Method name").fill("run");
  await page.getByLabel("Return type").selectOption("String");
  await page.getByLabel("Method description").fill('Return the string "Hi".');

  await page.getByRole("button", { name: "Build" }).click();

  const buildConsole = page.getByLabel("Build console");
  await expect(buildConsole).toContainText("Provider: Demo");
  await expect(buildConsole).toContainText("Application.run");
  await expect(buildConsole).toContainText("1 done");
});
