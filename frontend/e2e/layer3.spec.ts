import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

// Layer 3 demonstration: Application → Greeter composition, navigation, and a
// circular dependency that blocks compilation.

async function fillMethod(page: Page, name: string, returns: string, behavior: string) {
  await page.getByRole("button", { name: "+ Add method" }).click();
  await page.getByLabel("Method name").fill(name);
  await page.getByLabel("Return type").selectOption(returns);
  await page.getByRole("button", { name: "+ Add parameter" }).click();
  await page.getByLabel("Parameter name").fill("name");
  await page.getByLabel("Method description").fill(behavior);
}

test("compose Application and Greeter, navigate, and reject cycles", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("New project name").fill("Composition");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");

  // Greeter
  await page.getByLabel("Add component").fill("Greeter");
  await page.getByRole("button", { name: "+ Add", exact: true }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Greeter");
  await page.getByLabel("Component responsibility").fill("Produce friendly greetings.");
  await fillMethod(page, "greet", "String", "Return a friendly greeting using the supplied name.");

  // Application depends on Greeter
  await page.getByRole("complementary").getByRole("button", { name: /^Application/ }).click();
  await page.getByLabel("Component responsibility").fill("Provide the entry point.");
  await page.getByRole("button", { name: "+ Add dependency" }).click();
  await expect(page.getByLabel("Dependency alias")).toHaveValue("greeter");
  await fillMethod(
    page,
    "run",
    "String",
    "Call greeter.greet with the supplied name and return its result unchanged.",
  );

  await page.getByRole("button", { name: "Build" }).click();
  await expect(page.getByText("Build succeeded.")).toBeVisible();
  await expect(page.getByRole("tab", { name: "components/greeter.py" })).toBeVisible();
  await page.getByLabel("Argument name").fill("Archie");
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByLabel("Run result")).toContainText("Hello, Archie!", { timeout: 60_000 });

  // Navigate Application → Greeter through the dependency list.
  await page.getByRole("button", { name: "Open Greeter" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Greeter");
  const crumbs = page.getByRole("navigation", { name: "Breadcrumbs" });
  await expect(crumbs).toHaveText("Application → Greeter");
  const usedBy = page.getByRole("region", { name: "Used by" });
  await expect(usedBy).toContainText("Application");
  await expect(usedBy).toContainText("as greeter");

  // Create a cycle: Greeter depends on Application.
  await page.getByRole("button", { name: "+ Add dependency" }).click();
  await page.getByRole("button", { name: "Build" }).click();
  await expect(page.getByText("Build failed.")).toBeVisible();
  await expect(
    page.getByText("Circular dependency: Application → Greeter → Application."),
  ).toBeVisible();

  // Back via breadcrumb.
  await crumbs.getByRole("button", { name: "Application" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");
});
