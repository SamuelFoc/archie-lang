import { expect, test } from "@playwright/test";

import { addMethod, createInTree, pick, startAdding } from "./helpers";

// Layer 7: an interface with two implementations; the composition decides
// which one Application gets. Switching the binding changes the result
// without touching Application. (Demo provider behaviors.)
test("interfaces, implementations and bindings", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("New project name").fill("Greeters");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");
  const tree = page.getByRole("tree", { name: "Project structure" });

  // interface Greeter: greet(name: String) → String
  await createInTree(page, "interface", "Greeter");
  await page.getByLabel("Interface description").fill("Greet people.");
  await addMethod(page, "greet", { parameters: [["name", "String"]], returns: "String", behavior: "Greet." });

  // Two implementations.
  for (const [name, behavior] of [
    ["Friendly", "Return a friendly greeting using the supplied name."],
    ["Formal", 'Return the string "Good day".'],
  ] as const) {
    await tree.click({ position: { x: 5, y: 5 } }); // top level
    await createInTree(page, "component", name);
    await page.getByLabel("Component responsibility").fill(`${name} greeter.`);
    await startAdding(page, "implements");
    await pick(page, "Implement interface", "Greeter");
    await addMethod(page, "greet", { parameters: [["name", "String"]], returns: "String", behavior });
  }

  // Application requires the interface, not a component.
  await tree.getByRole("button", { name: /^Application/ }).click();
  await page.getByLabel("Component responsibility").fill("Entry.");
  await startAdding(page, "requires");
  await pick(page, "New dependency component", "Greeter");
  await addMethod(page, "run", {
    parameters: [["name", "String"]],
    returns: "String",
    behavior: "Call greeter.greet with the supplied name and return its result unchanged.",
  });

  // Unbound interface: reported.
  await page.getByRole("button", { name: "Validate" }).click();
  await expect(page.locator("ul.diagnostics")).toContainText("not bound in the default composition");

  // Composition: bind Greeter → Friendly.
  await tree.getByRole("button", { name: /Composition/ }).click();
  await startAdding(page, "bind");
  await pick(page, "New binding", "Greeter");
  await pick(page, "Binding target for Greeter", "Friendly");
  await page.getByRole("button", { name: "Build", exact: true }).click();
  await expect(page.getByText("Build succeeded.")).toBeVisible();
  const panel = page.getByRole("region", { name: "Run panel" });
  await panel.getByLabel("Argument name").fill("Archie");
  await panel.getByRole("button", { name: "Run", exact: true }).click();
  await expect(panel.getByLabel("Run result")).toContainText("Hello, Archie!", { timeout: 60_000 });

  // Switch the binding: Application is unchanged, the result changes.
  await pick(page, "Binding target for Greeter", "Formal");
  await page.getByRole("button", { name: "Build", exact: true }).click();
  await expect(page.getByText("Build succeeded.")).toBeVisible();
  await panel.getByLabel("Argument name").fill("Archie");
  await panel.getByRole("button", { name: "Run", exact: true }).click();
  await expect(panel.getByLabel("Run result")).toContainText("Good day", { timeout: 60_000 });
});
