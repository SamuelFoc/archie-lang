import { expect, test } from "@playwright/test";

import { addMethod, createInTree, openGenerated } from "./helpers";

// Layer 12: enums and declared errors, through the tree, the method
// signature (`fails`), generated code and the Run panel (Demo provider: the
// program returns its input).
test("enums and declared errors", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("New project name").fill("Statuses");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");
  await page.getByLabel("Component responsibility").fill(`Echo statuses (${Date.now()}).`);

  await createInTree(page, "enum", "Status");
  await page.getByLabel("Enum description").fill("Where an order is.");
  await page.getByLabel("New value name").fill("open");
  await page.getByLabel("New value name").press("Enter");
  await page.getByRole("combobox", { name: "Add declaration" }).fill("value");
  await page.getByRole("combobox", { name: "Add declaration" }).press("Enter");
  await page.getByLabel("New value name").fill("paid");
  await page.getByLabel("New value name").press("Enter");

  await createInTree(page, "error", "Broken");
  await page.getByLabel("Error description").fill("The status cannot be echoed.");

  await page.getByRole("complementary").getByRole("button", { name: /^Application/ }).click();
  await addMethod(page, "run", {
    parameters: [["status", "Status"]],
    returns: "Status",
    behavior: "Return the supplied parameter.",
  });
  const method = page.getByRole("article", { name: "Method run" });
  await method.hover();
  await page.getByRole("combobox", { name: "Add error" }).fill("Bro");
  await page.getByRole("combobox", { name: "Add error" }).press("Enter");
  await expect(page.getByLabel("Declared errors")).toContainText("Broken");

  await page.getByRole("button", { name: "Build" }).click();
  await expect(page.getByText("Build succeeded.")).toBeVisible({ timeout: 60_000 });
  const source = await openGenerated(page, "archie_values.py");
  await expect(source).toContainText("class Status(enum.Enum):");
  await expect(source).toContainText("class Broken(ArchieError):");

  await page.getByRole("tab", { name: "Run" }).click();
  await page.getByLabel("Argument status").selectOption("paid");
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByLabel("Run result")).toContainText("paid", { timeout: 60_000 });
});
