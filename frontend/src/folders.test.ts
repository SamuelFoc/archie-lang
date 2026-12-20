import { describe, expect, it } from "vitest";

import type { Project } from "./api/types";
import { addFolder, allFolders, moveItem, normalizeFolder, removeFolder, renameFolder } from "./folders";

const project = (folders: string[], items: Record<string, string>): Project => ({
  schema_version: 1, enums: [], errors: [],
  name: "P",
  root_component: "app",
  entry_method: "run",
  folders,
  dataclasses: [],
  interfaces: [],
  composition: { instances: [], bindings: [] },
  compositions: {},
  components: Object.entries(items).map(([id, folder]) => ({
    id, name: id, description: "", folder, implements: [], dependencies: [], settings: [], state: [], methods: [],
  })),
});
const folderOf = (p: Project) => Object.fromEntries(p.components.map((c) => [c.id, c.folder]));

describe("folders", () => {
  it("normalizes paths and derives ancestors", () => {
    expect(normalizeFolder(" a / b /")).toBe("a/b");
    expect(allFolders(project(["empty"], { x: "a/b/c" }))).toEqual(["a", "a/b", "a/b/c", "empty"]);
  });

  it("moves items and adds folders", () => {
    const p = moveItem(project([], { x: "" }), "x", "billing");
    expect(folderOf(p)).toEqual({ x: "billing" });
    expect(addFolder(p, "billing").folders).toEqual([]); // already exists (used)
    expect(addFolder(p, "new/sub").folders).toEqual(["new/sub"]);
  });

  it("renames a folder with everything inside", () => {
    const p = renameFolder(project(["a/b/empty"], { x: "a", y: "a/b", z: "ab" }), "a", "core");
    expect(folderOf(p)).toEqual({ x: "core", y: "core/b", z: "ab" });
    expect(p.folders).toEqual(["core/b/empty"]);
    // Moving a folder into itself is ignored.
    expect(renameFolder(p, "core", "core/inner")).toBe(p);
  });

  it("removing a folder moves its contents up", () => {
    const p = removeFolder(project(["a/b", "a/b/c"], { x: "a/b", y: "a/b/c", z: "a" }), "a/b");
    expect(folderOf(p)).toEqual({ x: "a", y: "a/c", z: "a" });
    expect(p.folders).toEqual(["a", "a/c"]);
  });
});
