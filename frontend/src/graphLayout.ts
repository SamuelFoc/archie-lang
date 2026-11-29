import type { Graph } from "./api/types";

export interface LayoutNode {
  id: string;
  name: string;
  depth: number; // -1 = uses this component, 0 = this component, 1.. = requirements
  row: number;
  focus: boolean;
  missing: boolean;
  reachable: boolean;
  root: boolean;
}

export interface LayoutEdge {
  from: string;
  to: string;
  alias: string;
  /** Points backwards or to itself: part of a cycle. */
  back: boolean;
}

export interface Layout {
  nodes: LayoutNode[];
  edges: LayoutEdge[];
  minDepth: number;
  maxDepth: number;
  rows: number;
}

/**
 * The neighbourhood of one component: its direct dependents on the left, the
 * component, then everything it requires (transitively), one column per
 * distance. Edges between all shown components are included.
 */
export function layoutNeighbourhood(graph: Graph, focusId: string): Layout | null {
  const byId = new Map(graph.components.map((c) => [c.id, c]));
  const focus = byId.get(focusId);
  if (!focus) return null;

  const depth = new Map<string, number>([[focusId, 0]]);
  const order: string[] = [focusId];
  const queue = [focusId];
  while (queue.length > 0) {
    const id = queue.shift()!;
    for (const dep of byId.get(id)?.dependencies ?? []) {
      if (!depth.has(dep.component_id)) {
        depth.set(dep.component_id, depth.get(id)! + 1);
        order.push(dep.component_id);
        // Missing components have no dependencies of their own.
        if (!dep.missing) queue.push(dep.component_id);
      }
    }
  }
  for (const dependent of focus.dependents) {
    if (!depth.has(dependent.component_id)) {
      depth.set(dependent.component_id, -1);
      order.push(dependent.component_id);
    }
  }

  const rowsPerDepth = new Map<number, number>();
  const nodes: LayoutNode[] = order.map((id) => {
    const d = depth.get(id)!;
    const row = rowsPerDepth.get(d) ?? 0;
    rowsPerDepth.set(d, row + 1);
    const component = byId.get(id);
    return {
      id,
      name: component?.name ?? id,
      depth: d,
      row,
      focus: id === focusId,
      missing: !component,
      reachable: component?.reachable ?? false,
      root: id === graph.root_component,
    };
  });

  const edges: LayoutEdge[] = [];
  for (const id of order) {
    for (const dep of byId.get(id)?.dependencies ?? []) {
      if (!depth.has(dep.component_id)) continue;
      edges.push({
        from: id,
        to: dep.component_id,
        alias: dep.alias,
        back: depth.get(dep.component_id)! <= depth.get(id)!,
      });
    }
  }

  const depths = [...depth.values()];
  return {
    nodes,
    edges,
    minDepth: Math.min(...depths),
    maxDepth: Math.max(...depths),
    rows: Math.max(...rowsPerDepth.values()),
  };
}
