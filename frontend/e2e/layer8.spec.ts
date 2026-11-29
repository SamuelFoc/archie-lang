import { expect, test } from "@playwright/test";

import { addMethod, createInTree, startAdding } from "./helpers";

// Layer 8: identical rebuilds reuse every implementation; a changed context
// regenerates only what it affects; previous builds stay runnable.
test("incremental builds, stale marker and build history", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("New project name").fill("Incremental");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");
  const tree = page.getByRole("tree", { name: "Project structure" });
  // The cache is shared by all projects (content-addressed): unique
  // descriptions make this test's contexts new.
  const unique = `${Date.now()}`;

  await createInTree(page, "component", "Greeter");
  await page.getByLabel("Component responsibility").fill(`Greets (${unique}).`);
  await addMethod(page, "greet", {
    parameters: [["name", "String"]],
    returns: "String",
    behavior: "Return a friendly greeting using the supplied name.",
  });
  await tree.getByRole("button", { name: /^Application/ }).click();
  await page.getByLabel("Component responsibility").fill(`Entry (${unique}).`);
  await startAdding(page, "requires");
  await page.getByRole("combobox", { name: "New dependency component" }).fill("Greeter");
  await page.keyboard.press("Enter");
  await addMethod(page, "run", {
    parameters: [["name", "String"]],
    returns: "String",
    behavior: "Call greeter.greet with the supplied name and return its result unchanged.",
  });

  const stats = page.getByLabel("Build statistics");
  const build = page.getByRole("button", { name: "Build", exact: true });
  await build.click();
  await expect(stats).toContainText("2 generated · 0 cached · 2 provider calls");

  await build.click();
  await expect(stats).toContainText("0 generated · 2 cached · 0 provider calls");
  const panel = page.getByRole("region", { name: "Run panel" });
  await expect(panel.locator(".badge.stale")).toHaveCount(0);

  // Change Application's specification: the build is now out of date.
  await page
    .getByLabel("Method description")
    .fill("Call greeter.greet with the supplied name and return its result.");
  await expect(panel.locator(".badge.stale")).toBeVisible();

  await build.click();
  await expect(stats).toContainText("1 generated · 1 cached · 1 provider call");
  await expect(panel.locator(".badge.stale")).toHaveCount(0);

  // The previous builds remain runnable.
  const select = panel.getByLabel("Build to run");
  await expect(select.locator("option")).toHaveCount(3);
  await select.selectOption({ index: 2 });
  await panel.getByLabel("Argument name").fill("Archie");
  await panel.getByRole("button", { name: "Run", exact: true }).click();
  await expect(panel.getByLabel("Run result")).toContainText("Hello, Archie!", { timeout: 60_000 });
});
