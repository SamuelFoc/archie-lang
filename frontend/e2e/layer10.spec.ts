import { expect, test } from "@playwright/test";

import { addMethod, createInTree, openGenerated, pick, startAdding } from "./helpers";

// Layer 10: Optional types, through the type picker, tests, generated code
// and the run boundary (Demo provider: the program returns its input).
test("Optional fields and parameters: None in tests and runs", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("New project name").fill("Optionals");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");
  await page.getByLabel("Component responsibility").fill(`Echo reports (${Date.now()}).`);

  await createInTree(page, "dataclass", "Report");
  await page.getByLabel("Dataclass description").fill("Facts about a text.");
  await startAdding(page, "field");
  await page.getByLabel("New field name").fill("words");
  await page.getByLabel("New field name").press("Enter");
  await pick(page, "Field type", "Integer");
  await startAdding(page, "field");
  await page.getByLabel("New field name").fill("longest");
  await page.getByLabel("New field name").press("Enter");
  await pick(page, "Field type", "Optional[String]");

  await page.getByRole("complementary").getByRole("button", { name: /^Application/ }).click();
  await addMethod(page, "run", {
    parameters: [["report", "Optional[Report]"]],
    returns: "Optional[Report]",
    behavior: "Return the supplied parameter.",
  });

  // New tests start with None for Optional values.
  const method = page.getByRole("article", { name: "Method run" });
  await method.hover();
  await page.getByRole("button", { name: "Add test to run" }).click();
  await expect(page.getByLabel("Test argument report")).toHaveValue("None");
  await expect(page.getByLabel("Expected value")).toHaveValue("None");
  await method.hover();
  await page.getByRole("button", { name: "Add test to run" }).click();
  await page.getByLabel("Test argument report").last().fill("Report(words=0, longest=None)");
  await page.getByLabel("Expected value").last().fill("Report(words=0, longest=None)");

  await page.getByRole("button", { name: "Test", exact: true }).click();
  await expect(page.getByLabel("Test report")).toContainText("2 of 2 passed", {
    timeout: 60_000,
  });

  await page.getByRole("button", { name: "Build" }).click();
  await expect(page.getByText("Build succeeded.")).toBeVisible();
  const source = await openGenerated(page, "archie_values.py");
  await expect(source).toContainText("longest: str | None");

  // JSON input with a null template field; null itself is None.
  await page.getByRole("tab", { name: "Run" }).click();
  const input = page.getByLabel("Argument report");
  await expect(input).toContainText('"longest": null');
  await page.getByRole("button", { name: "Run", exact: true }).click();
  const result = page.getByLabel("Run result");
  await expect(result).toContainText('"longest": null', { timeout: 60_000 });
  await input.fill("null");
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(result).toContainText(/Result\s*null/, { timeout: 60_000 });
});
