import { expect, test } from "@playwright/test";

import { addMethod, addParameter, openGenerated } from "./helpers";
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
  await page.getByRole("button", { name: "Settings" }).click();
  await expect(page.getByRole("dialog", { name: "Settings" })).toContainText("Demo");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog", { name: "Settings" })).toHaveCount(0);

  // An empty program is invalid.
  await page.getByRole("button", { name: "Validate" }).click();
  await expect(page.getByText("Validation failed.")).toBeVisible();
  await expect(page.locator("ul.diagnostics").getByText(/No entry point/)).toBeVisible();

  await page.getByLabel("Component responsibility").fill("Provide the entry point.");
  await addMethod(page, "run", { returns: "String", behavior: 'Return the string "Hello World".' });

  // Build saves unsaved edits first.
  await page.getByRole("button", { name: "Build" }).click();
  await expect(page.getByText("Build succeeded.")).toBeVisible();
  await expect(page.getByText("All changes saved")).toBeVisible();
  const source = await openGenerated(page, "components/application.py");
  await expect(source).toContainText("def run(self) -> str:");
  await expect(source).toContainText("return 'Hello World'");
  // Back to the component editor.
  await page.getByRole("button", { name: "Close file" }).click();

  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByLabel("Run result")).toContainText("Hello World", { timeout: 60_000 });

  // Accept a name.
  await addParameter(page, "name");
  await page
    .getByLabel("Method description")
    .fill("Return a friendly greeting using the supplied name.");
  await page.getByRole("button", { name: "Build" }).click();
  await expect(await openGenerated(page, "components/application.py")).toContainText(
    "def run(self, name: str) -> str:",
  );

  await page.getByLabel("Argument name").fill("Archie");
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByLabel("Run result")).toContainText("Hello, Archie!", { timeout: 60_000 });
});

test("unsupported descriptions produce a compilation error", async ({ page }) => {
  await createProject(page, "Unsupported");
  await page.getByLabel("Component responsibility").fill("Entry point.");
  await addMethod(page, "run", { behavior: "Solve world hunger." });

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
  await addMethod(page, "run", { returns: "String", behavior: 'Return the string "Hi".' });

  await page.getByRole("button", { name: "Build" }).click();

  const buildConsole = page.getByLabel("Build console");
  await expect(buildConsole).toContainText("Provider: Demo");
  await expect(buildConsole).toContainText("Application.run");
  await expect(buildConsole).toContainText(/1 (generated|cached)/);
});
