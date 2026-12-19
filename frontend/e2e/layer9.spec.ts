import { expect, test } from "@playwright/test";

import { addMethod, createInTree, pick, startAdding } from "./helpers";

// Layer 9: declarative tests (Demo provider), and a testing composition.
test("define tests, run them, see failures; test with another composition", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("New project name").fill("Tested");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");
  const unique = `${Date.now()}`; // Fresh cache contexts for this test.
  const tree = page.getByRole("tree", { name: "Project structure" });

  await page.getByLabel("Component responsibility").fill(`Greets (${unique}).`);
  await addMethod(page, "run", {
    parameters: [["name", "String"]],
    returns: "String",
    behavior: "Return a friendly greeting using the supplied name.",
  });

  // ✓+ adds a test with the arguments prefilled.
  const method = page.getByRole("article", { name: "Method run" });
  await method.hover();
  await page.getByRole("button", { name: "Add test to run" }).click();
  await page.getByLabel("Test name").fill("ann");
  await page.getByLabel("Test argument name").fill('"Ann"');
  await page.getByLabel("Expected value").fill('"Hello, Ann!"');

  await page.getByRole("button", { name: "Test", exact: true }).click();
  await expect(page.getByLabel("Test passed")).toBeVisible({ timeout: 60_000 });
  const report = page.getByLabel("Test report");
  await expect(report).toContainText("1 of 1 passed");

  // A wrong expected value fails with the actual value.
  await page.getByLabel("Expected value").fill('"Hi, Ann!"');
  await page.getByRole("button", { name: "Test", exact: true }).click();
  await expect(page.getByLabel("Test failed")).toContainText('got "Hello, Ann!"', {
    timeout: 60_000,
  });
  await expect(report).toContainText('expected "Hi, Ann!", got "Hello, Ann!"');

  // A testing composition: an interface whose implementation is swapped.
  await page.getByLabel("Expected value").fill('"Good day"');
  await createInTree(page, "interface", "Greeter");
  await page.getByLabel("Interface description").fill("Greets.");
  await addMethod(page, "greet", { parameters: [["name", "String"]], returns: "String", behavior: "Greet." });
  for (const [name, behavior] of [
    ["Friendly", "Return a friendly greeting using the supplied name."],
    ["Formal", 'Return the string "Good day".'],
  ] as const) {
    await tree.click({ position: { x: 5, y: 5 } });
    await createInTree(page, "component", name);
    await page.getByLabel("Component responsibility").fill(`${name} (${unique}).`);
    await startAdding(page, "implements");
    await pick(page, "Implement interface", "Greeter");
    await addMethod(page, "greet", { parameters: [["name", "String"]], returns: "String", behavior });
  }
  await tree.getByRole("button", { name: /^Application/ }).click();
  await startAdding(page, "requires");
  await pick(page, "New dependency component", "Greeter");
  await page
    .getByLabel("Method description")
    .fill("Call greeter.greet with the supplied name and return its result unchanged.");

  // default: Friendly; testing: Formal.
  await tree.getByRole("button", { name: /^Composition/ }).first().click();
  await startAdding(page, "bind");
  await pick(page, "New binding", "Greeter");
  await pick(page, "Binding target for Greeter", "Friendly");
  await page.getByRole("button", { name: "New composition" }).click();
  await page.getByLabel("Add composition").fill("testing");
  await page.getByLabel("Add composition").press("Enter");
  await expect(page.getByRole("article", { name: "Composition" })).toContainText("testing");
  await startAdding(page, "bind");
  await pick(page, "New binding", "Greeter");
  await pick(page, "Binding target for Greeter", "Formal");

  await page.getByRole("button", { name: "Test", exact: true }).click();
  await expect(report).toContainText("1 of 1 passed", { timeout: 60_000 });
  await expect(report).toContainText("testing composition");
});
