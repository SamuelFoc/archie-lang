import { expect, test } from "@playwright/test";

import { addMethod, openGenerated, pick, startAdding } from "./helpers";

// Layer 6: component state. The Demo provider cannot implement stateful
// behavior; this verifies editing, persistence, validation and generated
// state code (initial values, lock, transactional wrapper).
test("declare state and state access", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("New project name").fill("Counter");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");
  await page.getByLabel("Component responsibility").fill("Count calls.");

  await startAdding(page, "state");
  await page.getByLabel("New state name").fill("history");
  await page.getByLabel("New state name").press("Enter");
  await pick(page, "State type", "List[String]");
  await page.getByLabel("Initial value").fill("[]");

  await addMethod(page, "run", {
    parameters: [["name", "String"]],
    returns: "String",
    behavior: "Return the supplied parameter.",
  });
  await page.getByRole("article", { name: "Method run" }).hover();
  await pick(page, "Use state", "history");
  await page.getByRole("button", { name: "Reads history" }).click();
  await expect(page.getByRole("button", { name: "Replaces history" })).toHaveText("*history");

  // An invalid initial value is reported by the backend.
  await page.getByLabel("Initial value").fill("{}");
  await page.getByRole("button", { name: "Validate" }).click();
  await expect(page.locator("ul.diagnostics")).toContainText("expected a list");

  await page.getByLabel("Initial value").fill('["start"]');
  await page.getByRole("button", { name: "Build" }).click();
  await expect(page.getByText("Build succeeded.")).toBeVisible();
  const source = await openGenerated(page, "components/application.py");
  await expect(source).toContainText("self.history = ['start']");
  await expect(source).toContainText("self._archie_lock = threading.RLock()");
  await expect(source).toContainText("_archie_saved = (self.history, )");

  await page.getByLabel("Argument name").fill("Archie");
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByLabel("Run result")).toContainText("Archie", { timeout: 60_000 });

  await page.reload();
  await page.getByRole("tree", { name: "Project structure" }).getByRole("button", { name: /^Application/ }).click();
  await expect(page.getByLabel("Initial value")).toHaveValue('["start"]');
  await expect(page.getByRole("button", { name: "Replaces history" })).toBeAttached();
});
