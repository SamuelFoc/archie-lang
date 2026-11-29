import { useRef, useState } from "react";

import type { Component, Dependency } from "./api/types";
import { ComponentPicker } from "./ComponentPicker";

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
  const deps = component.dependencies;
  // The trailing empty row. It becomes a dependency once a component is
  // chosen; a name typed before that is kept here meanwhile.
  const [draftName, setDraftName] = useState("");
  const draftNameRef = useRef<HTMLInputElement>(null);

  const commitDraft = (componentId: string) => {
    const target = others.find((c) => c.id === componentId);
    if (!target) return;
    const taken = [...deps.map((d) => d.name), ...component.methods.map((m) => m.name)];
    const name = draftName.trim() || uniqueAlias(lowerFirst(target.name) || "dependency", taken);
    onChange([...deps, { name, component_id: target.id }]);
    setDraftName("");
    // Continue on the next empty row (unless the user moved elsewhere).
    const before = document.activeElement;
    requestAnimationFrame(() => {
      if (document.activeElement === before) draftNameRef.current?.focus();
    });
  };

  const update = (index: number, dep: Dependency) =>
    onChange(deps.map((d, i) => (i === index ? dep : d)));

  return (
    <section className="class-section">
      <div className="section-header">
        <h3>requires</h3>
      </div>
      {deps.map((dep, index) => (
        <div className="decl" key={index}>
          <input
            aria-label="Dependency alias"
            className="code-input var-name"
            value={dep.name}
            style={{ width: `${Math.max(dep.name.length, 4) + 0.3}ch` }}
            spellCheck={false}
            onChange={(e) => update(index, { ...dep, name: e.target.value })}
          />
          <span className="punct">:</span>
          <ComponentPicker
            value={dep.component_id}
            candidates={others}
            label={`Dependency component for ${dep.name}`}
            onChange={(componentId) => update(index, { ...dep, component_id: componentId })}
            onOpen={onNavigate}
          />
          <span className="spacer" />
          <button
            type="button"
            className="icon danger"
            aria-label={`Remove dependency ${dep.name}`}
            title="Remove dependency"
            onClick={() => onChange(deps.filter((_, i) => i !== index))}
          >
            ✕
          </button>
        </div>
      ))}
      {others.length === 0 ? (
        <p className="muted decl-hint">
          {deps.length === 0 ? "Nothing; this component is self-contained. " : ""}
          Create another component to depend on it.
        </p>
      ) : (
        <div className="decl draft">
          <input
            ref={draftNameRef}
            aria-label="New dependency name"
            className="code-input var-name"
            value={draftName}
            placeholder="name"
            style={{ width: `${Math.max(draftName.length, 4) + 0.3}ch` }}
            spellCheck={false}
            onChange={(e) => setDraftName(e.target.value)}
          />
          <span className="punct">:</span>
          <ComponentPicker
            value=""
            candidates={others}
            label="New dependency component"
            placeholder="Component"
            onChange={commitDraft}
          />
        </div>
      )}
    </section>
  );
}
