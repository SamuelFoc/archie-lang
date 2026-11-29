import { useRef, useState } from "react";

import type { Component, Dependency, Instance, Interface } from "./api/types";
import { draftBlur } from "./AddLine";
import { SuggestInput } from "./ComponentPicker";
import type { SuggestOption } from "./ComponentPicker";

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
  interfaces?: Interface[];
  instances?: Instance[];
  onChange: (dependencies: Dependency[]) => void;
  onNavigate: (componentId: string) => void;
  /** Show the row for a new dependency (opened from the card's add line). */
  adding?: boolean;
  onAddingEnd?: () => void;
}

export function Dependencies({
  component,
  components,
  interfaces = [],
  instances = [],
  onChange,
  onNavigate,
  adding = true,
  onAddingEnd = () => {},
}: DependenciesProps) {
  const others = components.filter((c) => c.id !== component.id);
  const names = new Map(components.map((c) => [c.id, c.name]));
  // Anything a component can require: components, interfaces (bound in the
  // composition), named instances and maps of interface implementations.
  const options: SuggestOption[] = [
    ...others.map((c) => ({ value: c.id, label: c.name, ...(c.description ? { detail: c.description } : {}) })),
    ...interfaces.map((i) => ({ value: i.id, label: i.name, detail: "interface" })),
    ...instances.map((i) => ({
      value: i.id,
      label: i.name,
      detail: `instance of ${names.get(i.component) ?? i.component}`,
    })),
    ...interfaces.map((i) => ({
      value: `Map[String, ${i.id}]`,
      label: `Map[String, ${i.name}]`,
      detail: "map of implementations",
    })),
  ];
  const deps = component.dependencies;
  // The trailing empty row. It becomes a dependency once a component is
  // chosen; a name typed before that is kept here meanwhile.
  const [draftName, setDraftName] = useState("");
  const draftNameRef = useRef<HTMLInputElement>(null);

  const commitDraft = (componentId: string) => {
    const target = options.find((o) => o.value === componentId);
    if (!target) return;
    const taken = [...deps.map((d) => d.name), ...component.methods.map((m) => m.name)];
    const base = lowerFirst(target.label.replace(/^Map\[String, (.*)\]$/, "$1s")) || "dependency";
    const name = draftName.trim() || uniqueAlias(base, taken);
    onChange([...deps, { name, target: target.value }]);
    setDraftName("");
    onAddingEnd();
  };

  const update = (index: number, dep: Dependency) =>
    onChange(deps.map((d, i) => (i === index ? dep : d)));

  if (deps.length === 0 && !adding) return null;
  return (
    <section className="class-section" aria-label="Dependencies">
      {deps.map((dep, index) => (
        <div className="decl" key={index}>
          <span className="decl-keyword">requires</span>
          <input
            aria-label="Dependency alias"
            className="code-input var-name"
            value={dep.name}
            style={{ width: `${Math.max(dep.name.length, 4) + 0.3}ch` }}
            spellCheck={false}
            onChange={(e) => update(index, { ...dep, name: e.target.value })}
          />
          <span className="punct">:</span>
          <SuggestInput
            value={dep.target}
            options={options}
            className="type"
            label={`Dependency component for ${dep.name}`}
            onChange={(componentId) => update(index, { ...dep, target: componentId })}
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
      {adding && options.length === 0 && (
        <p className="muted decl-hint">Create another component or interface to require it.</p>
      )}
      {adding && options.length > 0 && (
        <div className="decl draft" onBlur={draftBlur(() => !draftName.trim() && onAddingEnd())}>
          <span className="decl-keyword">requires</span>
          <input
            ref={draftNameRef}
            autoFocus
            aria-label="New dependency name"
            className="code-input var-name"
            value={draftName}
            placeholder="name"
            style={{ width: `${Math.max(draftName.length, 4) + 0.3}ch` }}
            spellCheck={false}
            onChange={(e) => setDraftName(e.target.value)}
          />
          <span className="punct">:</span>
          <SuggestInput
            value=""
            options={options}
            className="type"
            placeholder="Component"
            label="New dependency component"
            onChange={commitDraft}
          />
        </div>
      )}
    </section>
  );
}
