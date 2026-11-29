import type { Component, Dependency, GraphComponent } from "./api/types";

function lowerFirst(name: string): string {
  return name.charAt(0).toLowerCase() + name.slice(1);
}

function uniqueAlias(base: string, taken: string[]): string {
  if (!taken.includes(base)) return base;
  let n = 2;
  while (taken.includes(`${base}${n}`)) n++;
  return `${base}${n}`;
}

interface DependenciesProps {
  component: Component;
  components: Component[];
  onChange: (dependencies: Dependency[]) => void;
  onNavigate: (componentId: string) => void;
}

export function Dependencies({
  component,
  components,
  onChange,
  onNavigate,
}: DependenciesProps) {
  const others = components.filter((c) => c.id !== component.id);
  const byId = new Map(components.map((c) => [c.id, c]));
  const deps = component.dependencies;

  const add = () => {
    const target = others[0];
    if (!target) return;
    const taken = [...deps.map((d) => d.name), ...component.methods.map((m) => m.name)];
    onChange([
      ...deps,
      { name: uniqueAlias(lowerFirst(target.name) || "dependency", taken), component_id: target.id },
    ]);
  };

  const update = (index: number, dep: Dependency) =>
    onChange(deps.map((d, i) => (i === index ? dep : d)));

  return (
    <section className="card">
      <div className="section-header">
        <h2>Dependencies</h2>
        <button
          type="button"
          onClick={add}
          disabled={others.length === 0}
          title={others.length === 0 ? "Create another component first" : undefined}
        >
          + Add dependency
        </button>
      </div>
      {deps.length === 0 && <p className="muted">No dependencies.</p>}
      {deps.map((dep, index) => {
        const target = byId.get(dep.component_id);
        return (
          <div className="row" key={index}>
            <input
              aria-label="Dependency alias"
              className="grow"
              value={dep.name}
              onChange={(e) => update(index, { ...dep, name: e.target.value })}
            />
            <select
              aria-label={`Dependency component for ${dep.name}`}
              value={dep.component_id}
              onChange={(e) => update(index, { ...dep, component_id: e.target.value })}
            >
              {!target && <option value={dep.component_id}>(missing: {dep.component_id})</option>}
              {target && target.id === component.id && (
                <option value={target.id}>{target.name} (itself)</option>
              )}
              {others.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => onNavigate(dep.component_id)}
              disabled={!target}
              aria-label={`Open ${target?.name ?? dep.component_id}`}
            >
              Open →
            </button>
            <button
              type="button"
              className="danger"
              aria-label={`Remove dependency ${dep.name}`}
              onClick={() => onChange(deps.filter((_, i) => i !== index))}
            >
              ✕
            </button>
          </div>
        );
      })}
    </section>
  );
}

interface UsedByProps {
  graphComponent: GraphComponent | null;
  components: Component[];
  stale: boolean;
  onNavigate: (componentId: string) => void;
}

/** Reverse dependencies, as computed by the backend for the saved project. */
export function UsedBy({ graphComponent, components, stale, onNavigate }: UsedByProps) {
  const byId = new Map(components.map((c) => [c.id, c]));
  const dependents = graphComponent?.dependents ?? [];
  return (
    <section className="card" aria-label="Used by">
      <div className="section-header">
        <h2>Used by</h2>
        {stale && <span className="muted">as of last save</span>}
      </div>
      {graphComponent && !graphComponent.reachable && (
        <p className="muted">Not reachable from the root component; it is not compiled.</p>
      )}
      {dependents.length === 0 ? (
        <p className="muted">No components depend on this one.</p>
      ) : (
        <ul className="plain">
          {dependents.map((d, i) => (
            <li key={i}>
              <button type="button" className="link" onClick={() => onNavigate(d.component_id)}>
                {byId.get(d.component_id)?.name ?? d.component_id}
              </button>{" "}
              <span className="muted">as {d.alias}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
