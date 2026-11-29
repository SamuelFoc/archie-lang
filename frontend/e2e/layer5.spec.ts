import { expect, test } from "@playwright/test";

import { addMethod, createInTree, openGenerated, pick, startAdding } from "./helpers";

// Layer 5: dataclasses. The Demo provider cannot implement dataclass
// behavior, so this builds a program that returns its (structured) input,
// exercising definitions, type pickers, generated code and the JSON boundary.
test("define a dataclass and pass lists of it through a program", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("New project name").fill("Values");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");
  await page.getByLabel("Component responsibility").fill("Echo prices.");

  // Dataclass Money with two fields.
  await createInTree(page, "dataclass", "Money");
  await expect(page.getByLabel("Dataclass name")).toHaveValue("Money");
  await page.getByLabel("Dataclass description").fill("An amount of money.");
  await startAdding(page, "field");
  await page.getByLabel("New field name").fill("cents");
  await page.getByLabel("New field name").press("Enter");
  await pick(page, "Field type", "Integer");
  await startAdding(page, "field");
  await page.getByLabel("New field name").fill("currency");
  await page.getByLabel("New field name").press("Enter");

  // A factory always returns its dataclass.
  await startAdding(page, "factory");
  await page.getByLabel("New factory name").fill("parse");
  await page.getByLabel("New factory name").press("Enter");
  await expect(page.getByRole("article", { name: "Factory parse" })).toContainText("→Money");

  // Remove it again (the Demo provider could not build it).
  await page.getByRole("article", { name: "Factory parse" }).hover();
  await page.getByRole("button", { name: "Delete factory" }).click();

  // Application.run(prices: List[Money]) → List[Money]
  await page.getByRole("complementary").getByRole("button", { name: /^Application/ }).click();
  await addMethod(page, "run", {
    parameters: [["prices", "List[Money]"]],
    returns: "List[Money]",
    behavior: "Return the supplied parameter.",
  });

  await page.getByRole("button", { name: "Build" }).click();
  await expect(page.getByText("Build succeeded.")).toBeVisible();
  const source = await openGenerated(page, "archie_values.py");
  await expect(source).toContainText("class Money:");
  await expect(source).toContainText("cents: int");

  await expect(page.getByText("prices: List[Money]", { exact: true })).toBeVisible();
  await page.getByLabel("Argument prices").fill('[{"cents": 1999, "currency": "EUR"}]');
  await page.getByRole("button", { name: "Run", exact: true }).click();
  const result = page.getByLabel("Run result");
  await expect(result).toContainText('"cents": 1999', { timeout: 60_000 });
  await expect(result).toContainText('"currency": "EUR"');

  // Reload: the dataclass is persisted.
  await page.reload();
  await page.getByRole("complementary").getByRole("button", { name: "Money" }).click();
  await expect(page.getByLabel("Field name", { exact: true })).toHaveCount(2);
});
