import { expect, test } from "@playwright/test";

import { addMethod, createInTree, openGenerated, startAdding } from "./helpers";
import type { Page } from "@playwright/test";

// Layer 3 demonstration: Application → Greeter composition, navigation, and a
// circular dependency that blocks compilation.

async function fillMethod(page: Page, name: string, returns: string, behavior: string) {
  await addMethod(page, name, { returns, parameters: [["name", "String"]], behavior });
}

test("compose Application and Greeter, navigate, and reject cycles", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("New project name").fill("Composition");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");

  // Greeter
  await createInTree(page, "component", "Greeter");
  await expect(page.getByLabel("Component name")).toHaveValue("Greeter");
  await page.getByLabel("Component responsibility").fill("Produce friendly greetings.");
  await fillMethod(page, "greet", "String", "Return a friendly greeting using the supplied name.");

  // Application depends on Greeter
  await page.getByRole("complementary").getByRole("button", { name: /^Application/ }).click();
  await page.getByLabel("Component responsibility").fill("Provide the entry point.");
  await startAdding(page, "requires");
  await page.getByRole("combobox", { name: "New dependency component" }).fill("Gree");
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Dependency alias")).toHaveValue("greeter");
  await fillMethod(
    page,
    "run",
    "String",
    "Call greeter.greet with the supplied name and return its result unchanged.",
  );

  await page.getByRole("button", { name: "Build" }).click();
  await expect(page.getByText("Build succeeded.")).toBeVisible();
  await expect(await openGenerated(page, "components/greeter.py")).toContainText("class Greeter:");
  await page.getByRole("button", { name: "Close file" }).click();
  await page.getByLabel("Argument name").fill("Archie");
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByLabel("Run result")).toContainText("Hello, Archie!", { timeout: 60_000 });

  // Navigate Application → Greeter through the dependency list.
  await page
    .getByRole("combobox", { name: "Dependency component for greeter" })
    .click({ modifiers: ["ControlOrMeta"] });
  await expect(page.getByLabel("Component name")).toHaveValue("Greeter");
  const crumbs = page.getByRole("navigation", { name: "Breadcrumbs" });
  await expect(crumbs).toHaveText("Application → Greeter");
  // Reverse dependency, shown in the graph.
  const greeterGraph = page.getByRole("region", { name: "Dependency graph" });
  await expect(greeterGraph.getByRole("button", { name: "Open Application" })).toBeVisible();
  await expect(greeterGraph).toContainText("greeter");

  // Create a cycle: Greeter depends on Application.
  await startAdding(page, "requires");
  await page.getByRole("combobox", { name: "New dependency component" }).fill("Application");
  await page.keyboard.press("Enter");
  await page.getByRole("button", { name: "Build" }).click();
  await expect(page.getByText("Build failed.")).toBeVisible();
  await expect(
    page.getByText("Circular dependency: Application → Greeter → Application."),
  ).toBeVisible();

  // The derived graph shows both components and lets you navigate.
  const diagram = page.getByRole("region", { name: "Dependency graph" });
  await expect(diagram.getByRole("button", { name: "Open Application" })).toBeVisible();
  await expect(diagram.locator(".graph-edge.back")).toHaveCount(1);

  // Back via breadcrumb.
  await crumbs.getByRole("button", { name: "Application" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");
});
