import { describe, expect, it } from "vitest";

import type { Graph } from "./api/types";
import { layoutNeighbourhood } from "./graphLayout";

function graph(deps: Record<string, string[]>, root = "app", known?: string[]): Graph {
  const ids = known ?? Object.keys(deps);
  return {
    root_component: root,
    cycles: [],
    construction_order: null,
    diagnostics: [],
    components: Object.entries(deps).map(([id, ds]) => ({
      id,
      name: id.toUpperCase(),
      reachable: true,
      dependencies: ds.map((d) => ({ alias: `${d}Alias`, component_id: d, missing: !ids.includes(d) })),
      dependents: Object.entries(deps)
        .filter(([, others]) => others.includes(id))
        .map(([consumer]) => ({ component_id: consumer, alias: `${id}Alias` })),
    })),
  };
}

const columns = (g: Graph, id: string) =>
  Object.fromEntries(layoutNeighbourhood(g, id)!.nodes.map((n) => [n.id, n.depth]));

describe("layoutNeighbourhood", () => {
  it("places dependents left, requirements right by distance", () => {
    const g = graph({ app: ["scorer"], scorer: ["analyzer"], analyzer: [], other: ["scorer"] });

    expect(columns(g, "scorer")).toEqual({ scorer: 0, analyzer: 1, app: -1, other: -1 });
    expect(columns(g, "app")).toEqual({ app: 0, scorer: 1, analyzer: 2 });

    const layout = layoutNeighbourhood(g, "scorer")!;
    expect(layout.rows).toBe(2); // app and other share the left column.
    expect(layout.edges.map((e) => `${e.from}->${e.to}:${e.alias}`)).toEqual([
      "scorer->analyzer:analyzerAlias",
      "app->scorer:scorerAlias",
      "other->scorer:scorerAlias",
    ]);
  });

  it("uses the shortest distance for shared dependencies", () => {
    const g = graph({ app: ["a", "shared"], a: ["shared"], shared: [] });
    expect(columns(g, "app")).toEqual({ app: 0, a: 1, shared: 1 });
    const edges = layoutNeighbourhood(g, "app")!.edges;
    expect(edges.find((e) => e.from === "a")?.back).toBe(true); // same column
  });

  it("marks cycle edges as back edges and missing components", () => {
    const g = graph({ app: ["greeter", "ghost"], greeter: ["app"] }, "app", ["app", "greeter"]);
    const layout = layoutNeighbourhood(g, "app")!;

    expect(layout.edges.filter((e) => e.back).map((e) => `${e.from}->${e.to}`)).toEqual([
      "greeter->app",
    ]);
    expect(layout.nodes.find((n) => n.id === "ghost")?.missing).toBe(true);
  });

  it("returns null for unknown components", () => {
    expect(layoutNeighbourhood(graph({ app: [] }), "nope")).toBeNull();
  });
});
