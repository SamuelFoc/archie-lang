import { describe, expect, it } from "vitest";

import type { Method, Project } from "./api/types";
import { changedItems, matchScore, problemsByItem, search, usedBy } from "./references";

const method = (name: string, extra: Partial<Method> = {}): Method => ({
  name, description: "", parameters: [], returns: "String", visibility: "public", uses: [], tests: [], fails: [], ...extra,
});

const project: Project = {
  schema_version: 1, enums: [], errors: [], name: "Shop", root_component: "app", entry_method: "run",
  folders: [],
  interfaces: [{ id: "pricing", name: "Pricing", description: "", folder: "", methods: [method("price")] }],
  composition: { instances: [], bindings: [{ type: "pricing", target: "flat-pricing", targets: null }] },
  compositions: { testing: { instances: [{ id: "cheap", name: "cheap", component: "flat-pricing", settings: {} }], bindings: [] } },
  components: [
    {
      id: "app", name: "Application", description: "Runs the shop.", folder: "", implements: [],
      dependencies: [{ name: "pricing", target: "pricing" }, { name: "cart", target: "cart-service" }],
      settings: [], state: [],
      methods: [method("run", { parameters: [{ name: "items", type: "List[Optional[money]]" }] })],
    },
    {
      id: "cart-service", name: "CartService", description: "", folder: "", implements: [],
      dependencies: [], settings: [], state: [{ name: "total", type: "money", initial: "", description: "" }],
      methods: [method("addItem")],
    },
    {
      id: "flat-pricing", name: "FlatPricing", description: "", folder: "", implements: ["pricing"],
      dependencies: [], settings: [], state: [], methods: [method("price", { returns: "money" })],
    },
  ],
  dataclasses: [
    { id: "money", name: "Money", description: "", folder: "", fields: [{ name: "cents", type: "Integer", description: "" , min: "", max: "" }], factories: [], methods: [] },
  ],
};

describe("usedBy", () => {
  it("finds dependents of components", () => {
    expect(usedBy(project, "cart-service")).toEqual([{ id: "app", label: "Application requires cart" }]);
  });

  it("finds implementers, consumers and bindings of interfaces", () => {
    expect(usedBy(project, "pricing").map((r) => r.label)).toEqual([
      "Application requires pricing",
      "FlatPricing implements it",
      "default composition binds it",
    ]);
  });

  it("finds bindings and instances of implementations", () => {
    expect(usedBy(project, "flat-pricing").map((r) => r.label)).toEqual([
      "default composition binds it to pricing",
      "testing composition: instance cheap",
    ]);
  });

  it("finds every type use of dataclasses, also nested", () => {
    expect(usedBy(project, "money")).toEqual([
      { id: "app", label: "Application.run(items)" },
      { id: "cart-service", label: "CartService state total" },
      { id: "flat-pricing", label: "FlatPricing.price returns" },
    ]);
  });
});

describe("search", () => {
  it("matches names fuzzily, best first, including methods", () => {
    expect(search(project, "cs").map((i) => i.name)[0]).toBe("CartService");
    const add = search(project, "addit")[0];
    expect(add).toMatchObject({ kind: "method", id: "cart-service", name: "addItem", detail: "CartService" });
    expect(search(project, "testing")[0]).toMatchObject({ kind: "composition", id: "@composition:testing" });
    expect(search(project, "zzz")).toEqual([]);
  });

  it("scores prefixes and word starts above scattered letters", () => {
    expect(matchScore("app", "Application")!).toBeGreaterThan(matchScore("app", "FlatPricingApp")!);
    expect(matchScore("x", "abc")).toBeNull();
  });
});

describe("changedItems", () => {
  it("reports changed, added and removed items", () => {
    const after: Project = {
      ...project,
      components: [
        { ...project.components[0]!, description: "Changed." },
        ...project.components.slice(1, 2),
      ],
      compositions: { testing: { instances: [], bindings: [] } },
    };
    expect([...changedItems(project, after)].sort()).toEqual([
      "@composition:testing", "app", "flat-pricing",
    ]);
    expect(changedItems(project, project).size).toBe(0);
  });
});

describe("problemsByItem", () => {
  it("keeps the worst severity per item", () => {
    const d = (component_id: string | null, severity: "error" | "warning") =>
      ({ code: "x", message: "m", method: null, component_id, severity });
    expect(problemsByItem([d("a", "warning"), d("a", "error"), d("b", "warning"), d(null, "error")]))
      .toEqual(new Map([["a", "error"], ["b", "warning"]]));
  });
});
