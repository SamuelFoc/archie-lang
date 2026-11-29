import { expect, test } from "@playwright/test";

// Layer 1 demonstration: create Hello World, define Application.run() → String,
// save, refresh the browser and verify the definitions are intact.
test("create, edit, save and reopen a project", async ({ page }) => {
  await page.goto("/");

  await page.getByLabel("New project name").fill("Hello World");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");

  await page
    .getByLabel("Component responsibility")
    .fill("Provide the application entry point.");
  await page.getByRole("button", { name: "+ Add method" }).click();
  await page.getByLabel("Method name").fill("run");
  await page.getByLabel("Return type").selectOption("String");
  await page.getByLabel("Method description").fill('Return the string "Hello World".');
  await expect(page.getByText("run() → String")).toBeVisible();

  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("All changes saved")).toBeVisible();

  await page.reload();

  await expect(page.getByLabel("Project", { exact: true })).toHaveValue(/hello-world/);
  await expect(page.getByLabel("Component name")).toHaveValue("Application");
  await expect(page.getByLabel("Component responsibility")).toHaveValue(
    "Provide the application entry point.",
  );
  await expect(page.getByLabel("Method name")).toHaveValue("run");
  await expect(page.getByLabel("Return type")).toHaveValue("String");
  await expect(page.getByLabel("Method description")).toHaveValue(
    'Return the string "Hello World".',
  );
});

test("invalid names are rejected by the backend and not saved", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("New project name").fill("Invalid");
  await page.getByRole("button", { name: "Create" }).click();
  await page.getByRole("button", { name: "+ Add method" }).click();
  await page.getByLabel("Method name").fill("not valid");

  await page.getByRole("button", { name: "Save" }).click();

  await expect(page.getByRole("alert")).toContainText("methods.0.name");
  await page.reload();
  await expect(page.getByText("No methods yet.")).toBeVisible();
});
