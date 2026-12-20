import type { Page } from "@playwright/test";

/** Pick a value in an inline suggestion input (type picker, component picker). */
export async function pick(page: Page, label: string, value: string, index = -1) {
  const inputs = page.getByRole("combobox", { name: label });
  const input = index < 0 ? inputs.last() : inputs.nth(index);
  await input.fill(value);
  await input.press("Enter");
}

/** Define a method through the trailing empty rows of the method editor. */
export async function addMethod(
  page: Page,
  name: string,
  options: { returns?: string; parameters?: [string, string][]; behavior?: string } = {},
) {
  await startAdding(page, "method");
  await page.getByLabel("New method name").fill(name);
  await page.getByLabel("New method name").press("Enter");
  for (const [param, type] of options.parameters ?? []) {
    await addParameter(page, param, type);
  }
  if (options.returns) await pick(page, "Return type", options.returns);
  if (options.behavior) await page.getByLabel("Method description").last().fill(options.behavior);
}

/** Add a parameter to the last method. */
export async function addParameter(page: Page, name: string, type = "String") {
  // The empty parameter slot appears while the method is hovered or edited.
  await page.getByRole("article", { name: /^Method / }).last().hover();
  const draft = page.getByLabel("New parameter name").last();
  await draft.fill(name);
  await draft.press("Enter");
  if (type !== "String") await pick(page, "Parameter type", type);
}

/** Create a component, dataclass or folder via the tree header (VS Code style). */
export async function createInTree(
  page: Page,
  kind: "component" | "dataclass" | "interface" | "enum" | "error" | "folder",
  name: string,
) {
  await page.getByRole("button", { name: `New ${kind}` }).click();
  const input = page.getByLabel(`Add ${kind}`);
  await input.fill(name);
  await input.press("Enter");
}

/** Open a generated file from the sidebar's BUILD section (collapsed by default). */
export async function openGenerated(page: Page, path: string) {
  const section = page.getByRole("region", { name: "Build files" });
  const show = section.getByRole("button", { name: "Show generated files" });
  if (await show.isVisible()) await show.click();
  const name = path.split("/").pop()!;
  await section.getByRole("button", { name, exact: true }).click();
  return page.getByLabel("Generated source");
}

/** Pick a keyword in the visible card's "+ add…" line. */
export async function startAdding(page: Page, keyword: string) {
  const add = page.getByRole("combobox", { name: "Add declaration" });
  await add.fill(keyword);
  await add.press("Enter");
}
