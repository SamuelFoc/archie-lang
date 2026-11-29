import { expect, test } from "@playwright/test";

import { createInTree } from "./helpers";

test("organize components and dataclasses in folders", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("New project name").fill("Folders");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");

  await createInTree(page, "dataclass", "Money");
  await createInTree(page, "folder", "billing");

  const tree = page.getByRole("tree", { name: "Project structure" });
  await tree.getByRole("button", { name: "Money" }).dragTo(tree.getByText("📁 billing"));
  const billing = tree.getByRole("listitem", { name: "Folder billing" });
  await expect(billing.getByRole("button", { name: "Money" })).toBeVisible();

  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("All changes saved")).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("listitem", { name: "Folder billing" }).getByRole("button", { name: "Money" }),
  ).toBeVisible();
});

test("new entries go into the active folder", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("New project name").fill("Nested");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");

  await createInTree(page, "folder", "shop");
  await page.getByText("📁 shop").click();
  await createInTree(page, "component", "CartService");
  await createInTree(page, "folder", "values");

  const shop = page.getByRole("listitem", { name: "Folder shop" });
  await expect(shop.getByRole("button", { name: "CartService" })).toBeVisible();
  await expect(page.getByRole("listitem", { name: "Folder shop/values" })).toBeVisible();
  await expect(page.getByLabel("Component name")).toHaveValue("CartService");
});
