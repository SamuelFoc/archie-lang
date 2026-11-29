import type { Graph } from "./api/types";
import type { LayoutNode } from "./graphLayout";
import { layoutNeighbourhood } from "./graphLayout";

const NODE_W = 140;
const NODE_H = 30;
const GAP_X = 80;
const GAP_Y = 16;
const PAD = 12;

interface DependencyGraphProps {
  graph: Graph | null;
  componentId: string;
  stale: boolean;
  onNavigate: (componentId: string) => void;
}

function truncate(text: string, max = 18): string {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

/** Read-only diagram derived from the declared dependencies. */
export function DependencyGraph({ graph, componentId, stale, onNavigate }: DependencyGraphProps) {
  const layout = graph ? layoutNeighbourhood(graph, componentId) : null;
  if (!layout) return null;
  const focus = layout.nodes.find((n) => n.focus);
  const notCompiled = focus !== undefined && !focus.reachable && (
    <p className="muted graph-note">Not used by the root component, so it is not compiled.</p>
  );
  if (layout.nodes.length === 1) {
    return (
      <section className="graph-view" aria-label="Dependency graph">
        <p className="muted">Not connected to any other component yet.</p>
        {notCompiled}
      </section>
    );
  }

  const columns = layout.maxDepth - layout.minDepth + 1;
  const width = PAD * 2 + columns * NODE_W + (columns - 1) * GAP_X;
  const hasBackEdges = layout.edges.some((e) => e.back);
  // Room above the boxes for the "root" badge and cycle arcs.
  const top = hasBackEdges ? 36 : 14;
  const height = top + PAD + layout.rows * NODE_H + (layout.rows - 1) * GAP_Y;
  const pos = new Map<string, { x: number; y: number }>();
  const columnRows = new Map<number, number>();
  for (const n of layout.nodes) columnRows.set(n.depth, Math.max(columnRows.get(n.depth) ?? 0, n.row + 1));
  for (const n of layout.nodes) {
    const rows = columnRows.get(n.depth)!;
    // Centre each column vertically.
    const offset = ((layout.rows - rows) * (NODE_H + GAP_Y)) / 2;
    pos.set(n.id, {
      x: PAD + (n.depth - layout.minDepth) * (NODE_W + GAP_X),
      y: top + offset + n.row * (NODE_H + GAP_Y),
    });
  }

  const nodeClass = (n: LayoutNode) =>
    [
      "graph-node",
      n.focus && "focus",
      n.missing && "missing",
      !n.missing && !n.reachable && "unreachable",
    ]
      .filter(Boolean)
      .join(" ");

  return (
    <section className="graph-view" aria-label="Dependency graph">
      {stale && <span className="muted graph-stale">as of last save</span>}
      <svg
        // Scales down to fit the panel; never larger than its natural size.
        style={{ width: "100%", maxWidth: width, height: "auto" }}
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={`Dependencies of ${layout.nodes[0]?.name}`}
      >
        <defs>
          <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M 0 0 L 10 5 L 0 10 z" className="graph-arrow" />
          </marker>
          <marker id="arrow-back" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M 0 0 L 10 5 L 0 10 z" className="graph-arrow back" />
          </marker>
        </defs>
        {layout.edges.map((e, i) => {
          const a = pos.get(e.from)!;
          const b = pos.get(e.to)!;
          let d: string;
          let label: { x: number; y: number };
          if (!e.back) {
            const x1 = a.x + NODE_W, y1 = a.y + NODE_H / 2;
            const x2 = b.x, y2 = b.y + NODE_H / 2;
            const mid = (x1 + x2) / 2;
            d = `M ${x1} ${y1} C ${mid} ${y1}, ${mid} ${y2}, ${x2 - 2} ${y2}`;
            label = { x: mid, y: (y1 + y2) / 2 - 4 };
          } else {
            // Back edge (cycle): arc above the boxes, from top to top.
            const x1 = a.x + NODE_W / 2, x2 = b.x + NODE_W / 2;
            const top = Math.min(a.y, b.y);
            const lift = e.from === e.to ? 22 : 16 + Math.abs(x1 - x2) / 8;
            const sx = e.from === e.to ? x1 + 25 : x1;
            const ex = e.from === e.to ? x1 - 25 : x2;
            d = `M ${sx} ${a.y} C ${sx} ${top - lift}, ${ex} ${top - lift}, ${ex} ${b.y - 2}`;
            label = { x: (sx + ex) / 2, y: top - lift + 4 };
          }
          return (
            <g key={i}>
              <path
                d={d}
                className={e.back ? "graph-edge back" : "graph-edge"}
                markerEnd={e.back ? "url(#arrow-back)" : "url(#arrow)"}
              />
              <text x={label.x} y={label.y} className="graph-alias" textAnchor="middle">
                {e.alias}
              </text>
            </g>
          );
        })}
        {layout.nodes.map((n) => {
          const p = pos.get(n.id)!;
          const clickable = !n.missing && !n.focus;
          return (
            <g
              key={n.id}
              className={nodeClass(n)}
              transform={`translate(${p.x}, ${p.y})`}
              role={clickable ? "button" : undefined}
              tabIndex={clickable ? 0 : undefined}
              aria-label={clickable ? `Open ${n.name}` : n.name}
              onClick={clickable ? () => onNavigate(n.id) : undefined}
              onKeyDown={
                clickable
                  ? (e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        onNavigate(n.id);
                      }
                    }
                  : undefined
              }
            >
              <title>{n.missing ? `Missing component: ${n.id}` : n.name}</title>
              <rect width={NODE_W} height={NODE_H} rx={6} />
              <text x={NODE_W / 2} y={NODE_H / 2 + 4} textAnchor="middle">
                {truncate(n.missing ? `? ${n.id}` : n.name)}
              </text>
              {n.root && (
                <text x={NODE_W - 6} y={-4} textAnchor="end" className="graph-badge">
                  root
                </text>
              )}
            </g>
          );
        })}
      </svg>
      {notCompiled}
    </section>
  );
}
