import { expect, test } from "@playwright/test";

import { addMethod } from "./helpers";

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
  await addMethod(page, "run", { returns: "String", behavior: 'Return the string "Hello World".' });
  await expect(page.getByLabel("Method name", { exact: true })).toHaveValue("run");

  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("All changes saved")).toBeVisible();

  await page.reload();

  await expect(page.getByLabel("Project", { exact: true })).toHaveValue(/hello-world/);
  await expect(page.getByLabel("Component name")).toHaveValue("Application");
  await expect(page.getByLabel("Component responsibility")).toHaveValue(
    "Provide the application entry point.",
  );
  await expect(page.getByLabel("Method name", { exact: true })).toHaveValue("run");
  await expect(page.getByLabel("Return type")).toHaveValue("String");
  await expect(page.getByLabel("Method description")).toHaveValue(
    'Return the string "Hello World".',
  );
});

test("invalid names are rejected by the backend and not saved", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("New project name").fill("Invalid");
  await page.getByRole("button", { name: "Create" }).click();
  await addMethod(page, "x");
  await page.getByLabel("Method name", { exact: true }).fill("not valid");

  await page.getByRole("button", { name: "Save" }).click();

  await expect(page.getByRole("alert")).toContainText("methods.0.name");
  await page.reload();
  await expect(page.getByRole("combobox", { name: "Add declaration" })).toBeVisible();
  await expect(page.getByLabel("Method name", { exact: true })).toHaveCount(0);
});

test("Cmd/Ctrl+S saves", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("New project name").fill("Shortcut");
  await page.getByRole("button", { name: "Create" }).click();
  await page.getByLabel("Component responsibility").fill("Saved with the keyboard.");
  await expect(page.getByText("Unsaved changes")).toBeVisible();

  await page.keyboard.press("ControlOrMeta+s");

  await expect(page.getByText("All changes saved")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Component responsibility")).toHaveValue("Saved with the keyboard.");
});
