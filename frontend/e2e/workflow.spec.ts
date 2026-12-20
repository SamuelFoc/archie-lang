import { expect, test } from "@playwright/test";

import { addMethod, createInTree, startAdding } from "./helpers";

// Layer 11: the complete v0.1.0 workflow with the deterministic Demo provider.
// Create → components, dependencies, methods → save and reopen → validate →
// build → run → tests → change a specification → incremental build → run.
test("the complete Archie workflow", async ({ page }) => {
  const unique = `${Date.now()}`; // Fresh cache contexts for this test.
  await page.goto("/");
  // 1. Create a project.
  await page.getByLabel("New project name").fill("Workflow");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");
  const tree = page.getByRole("tree", { name: "Project structure" });

  // 2–4. Components, a dependency and methods.
  await createInTree(page, "component", "Greeter");
  await page.getByLabel("Component responsibility").fill(`Greets people (${unique}).`);
  await addMethod(page, "greet", {
    parameters: [["name", "String"]],
    returns: "String",
    behavior: "Return a friendly greeting using the supplied name.",
  });
  await tree.getByRole("button", { name: /^Application/ }).click();
  await page.getByLabel("Component responsibility").fill(`Entry point (${unique}).`);
  await startAdding(page, "requires");
  await page.getByRole("combobox", { name: "New dependency component" }).fill("Gree");
  await page.keyboard.press("Enter");
  await addMethod(page, "run", {
    parameters: [["name", "String"]],
    returns: "String",
    behavior: "Call greeter.greet with the supplied name and return its result unchanged.",
  });
  // Unsaved changes are marked in the tree.
  await expect(tree.getByRole("img", { name: "Modified" }).first()).toBeVisible();

  // 5. Save and reopen.
  await page.keyboard.press("ControlOrMeta+s");
  await expect(page.getByText("All changes saved")).toBeVisible();
  await expect(tree.getByRole("img", { name: "Modified" })).toHaveCount(0);
  await page.reload();
  await expect(tree.getByRole("button", { name: /^Greeter/ })).toBeVisible();
  await tree.getByRole("button", { name: /^Greeter/ }).click();
  await expect(page.getByRole("region", { name: "Used by" })).toContainText(
    "Application requires greeter",
  );

  // Quick open finds methods.
  await page.keyboard.press("ControlOrMeta+p");
  await page.getByLabel("Search the project").fill("run");
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Component name")).toHaveValue("Application");

  // 6. Validate.
  await page.getByRole("button", { name: "Validate" }).click();
  await expect(page.getByText("Validation passed.")).toBeVisible();

  // 7–8. Build and run.
  await page.getByRole("button", { name: "Build" }).click();
  await expect(page.getByText("Build succeeded.")).toBeVisible();
  await page.getByLabel("Argument name").fill("Archie");
  await page.getByRole("button", { name: "Run", exact: true }).click();
  const result = page.getByLabel("Run result");
  await expect(result).toContainText("Hello, Archie!", { timeout: 60_000 });

  // 9. Define and run tests.
  await tree.getByRole("button", { name: /^Greeter/ }).click();
  await page.getByRole("article", { name: "Method greet" }).hover();
  await page.getByRole("button", { name: "Add test to greet" }).click();
  await page.getByLabel("Test argument name").fill('"Ann"');
  await page.getByLabel("Expected value").fill('"Hello, Ann!"');
  await page.getByRole("button", { name: "Test", exact: true }).click();
  await expect(page.getByLabel("Test report")).toContainText("1 of 1 passed", {
    timeout: 60_000,
  });

  // 10. Change a specification: the entry method no longer greets.
  await tree.getByRole("button", { name: /^Application/ }).click();
  await page.getByLabel("Method description").fill('Return the string "Goodbye".');

  // 11. Incremental build: only the changed method is generated.
  await page.getByRole("button", { name: "Build" }).click();
  await expect(page.getByText("Build succeeded.")).toBeVisible();
  await expect(page.getByLabel("Build statistics")).toContainText("1 generated · 1 cached");

  // 12. Run the changed application.
  await page.getByRole("tab", { name: "Run" }).click();
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(result).toContainText("Goodbye", { timeout: 60_000 });
});
