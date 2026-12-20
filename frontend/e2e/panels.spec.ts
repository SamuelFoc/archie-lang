import { expect, test } from "@playwright/test";

import { addMethod } from "./helpers";

test("output opens on validate/build; Problems, then Run panel after a build", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("New project name").fill("Panels");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");

  // Both closed initially.
  await expect(page.getByRole("button", { name: "Show output" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Run panel" })).toHaveCount(0);

  await page.getByRole("button", { name: "Validate" }).click();
  await expect(page.getByText("Validation failed.")).toBeVisible();
  // Problems open the bottom panel's Problems tab; they open their item.
  await expect(page.getByRole("tab", { name: /Problems/ })).toHaveAttribute("aria-selected", "true");
  await page.getByLabel("Problems").getByRole("button", { name: /no responsibility|no description/i }).first().click();
  await expect(page.getByLabel("Component name")).toHaveValue("Application");

  await page.getByLabel("Component responsibility").fill("Entry point.");
  await addMethod(page, "run", { returns: "String", behavior: 'Return the string "Hi".' });
  await page.getByRole("button", { name: "Build", exact: true }).click();
  const panel = page.getByRole("region", { name: "Run panel" });
  await expect(panel).toBeVisible();
  await expect(panel).toContainText("run() → String");

  await panel.getByRole("button", { name: "Run", exact: true }).click();
  await expect(panel.getByLabel("Run result")).toContainText("Hi", { timeout: 60_000 });

  // Close with ✕, reopen from the toolbar; the result is kept.
  await page.getByRole("button", { name: "Close run panel" }).click();
  await expect(panel).toHaveCount(0);
  await page.getByRole("button", { name: "Toggle run panel" }).click();
  await expect(page.getByRole("region", { name: "Run panel" }).getByLabel("Run result")).toContainText("Hi");

  // Output stays open until closed manually.
  await page.getByRole("button", { name: "Hide output" }).click();
  await expect(page.getByText("Build succeeded.")).toHaveCount(0);
});
