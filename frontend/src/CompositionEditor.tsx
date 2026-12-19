import { useState } from "react";

import { AddLine, draftBlur } from "./AddLine";
import type { Binding, Composition, Instance, Project } from "./api/types";
import { SuggestInput } from "./ComponentPicker";
import type { SuggestOption } from "./ComponentPicker";
import { DraftInput } from "./Methods";
import { suggestId } from "./ids";

interface CompositionEditorProps {
  project: Project;
  /** "default" (composition.json) or a named composition such as "testing". */
  name?: string;
  onDelete?: () => void;
  takenIds: string[];
  onChange: (composition: Composition) => void;
  onNavigate: (id: string) => void;
}

const MAP = /^Map\[String, ?(.+)\]$/;

/**
 * How the program is assembled: `instance` lines (separately configured
 * components) and `bind` lines (which implementation fills an interface).
 */
export function CompositionEditor({
  project,
  name = "default",
  onDelete,
  takenIds,
  onChange,
  onNavigate,
}: CompositionEditorProps) {
  const composition =
    name === "default" ? project.composition : (project.compositions[name] ?? project.composition);
  const [adding, setAdding] = useState<string | null>(null);
  const end = () => setAdding(null);
  const components = new Map(project.components.map((c) => [c.id, c]));
  const interfaces = new Map(project.interfaces.map((i) => [i.id, i]));
  const setInstances = (instances: Instance[]) => onChange({ ...composition, instances });
  const setBindings = (bindings: Binding[]) => onChange({ ...composition, bindings });

  const componentOptions: SuggestOption[] = project.components.map((c) => ({ value: c.id, label: c.name }));
  const typeOptions: SuggestOption[] = [
    ...project.interfaces.map((i) => ({ value: i.id, label: i.name, detail: "interface" })),
    ...project.interfaces.map((i) => ({
      value: `Map[String, ${i.id}]`,
      label: `Map[String, ${i.name}]`,
      detail: "several implementations by key",
    })),
  ];
  /** Components and instances that implement an interface. */
  const implementers = (interfaceId: string): SuggestOption[] => [
    ...project.components
      .filter((c) => c.implements.includes(interfaceId))
      .map((c) => ({ value: c.id, label: c.name, detail: "component" })),
    ...composition.instances
      .filter((i) => components.get(i.component)?.implements.includes(interfaceId))
      .map((i) => ({ value: i.id, label: i.name, detail: `instance of ${components.get(i.component)?.name}` })),
  ];
  const interfaceOf = (type: string) => MAP.exec(type)?.[1] ?? type;
  const bound = new Set(composition.bindings.map((b) => b.type));

  const addInstance = (name: string) => {
    end();
    const first = project.components[0];
    if (!first) return;
    setInstances([
      ...composition.instances,
      { id: suggestId(name, takenIds), name, component: first.id, settings: {} },
    ]);
  };

  const addBinding = (type: string) => {
    end();
    const isMap = MAP.test(type);
    const target = implementers(interfaceOf(type))[0]?.value ?? "";
    setBindings([
      ...composition.bindings,
      isMap ? { type, target: null, targets: {} } : { type, target, targets: null },
    ]);
  };

  return (
    <article className="class-card" aria-label="Composition">
      <header className="class-header">
        <span className="keyword">composition</span>
        <span className="class-name composition-name">{name}</span>
        <span className="muted composition-hint">how the program is assembled</span>
        <span className="spacer" />
        {onDelete && (
          <button
            type="button"
            className="icon danger"
            onClick={onDelete}
            aria-label="Delete composition"
            title="Delete composition"
          >
            🗑
          </button>
        )}
      </header>

      <section className="class-section" aria-label="Instances">
        {composition.instances.map((instance, index) => {
          const component = components.get(instance.component);
          const update = (next: Instance) =>
            setInstances(composition.instances.map((x, i) => (i === index ? next : x)));
          return (
            <div className="decl" key={instance.id} data-instance={index}>
              <span className="decl-keyword" title="A separately configured copy of a component, with its own state">
                instance
              </span>
              <input
                aria-label="Instance name"
                className="code-input var-name"
                value={instance.name}
                style={{ width: `${Math.max(instance.name.length, 1) + 0.3}ch` }}
                spellCheck={false}
                onChange={(e) => update({ ...instance, name: e.target.value })}
              />
              <span className="punct assign">=</span>
              <SuggestInput
                label="Instance component"
                className="type"
                minSize={1}
                value={instance.component}
                options={componentOptions}
                onChange={(id) => update({ ...instance, component: id, settings: {} })}
                onOpen={onNavigate}
              />
              <span className="punct">(</span>
              {(component?.settings ?? []).map((setting, i) => {
                const value = instance.settings[setting.name] ?? "";
                return (
                  <span key={setting.name} className="parameter">
                    {i > 0 && <span className="punct comma">,</span>}
                    <span className="var-name setting-name">{setting.name}</span>
                    <span className="punct">=</span>
                    <input
                      aria-label={`Setting ${setting.name}`}
                      className="code-input literal"
                      value={value}
                      placeholder={setting.default}
                      title={`Empty keeps the default (${setting.default})`}
                      style={{ width: `${Math.max(value.length || setting.default.length, 2) + 0.3}ch` }}
                      spellCheck={false}
                      onChange={(e) => {
                        const settings = { ...instance.settings };
                        if (e.target.value.trim()) settings[setting.name] = e.target.value;
                        else delete settings[setting.name];
                        update({ ...instance, settings });
                      }}
                    />
                  </span>
                );
              })}
              <span className="punct">)</span>
              <span className="spacer" />
              <button
                type="button"
                className="icon danger"
                aria-label={`Remove instance ${instance.name}`}
                title="Remove instance"
                onClick={() => setInstances(composition.instances.filter((_, i) => i !== index))}
              >
                ✕
              </button>
            </div>
          );
        })}
        {adding === "instance" && project.components.length > 0 && (
          <div className="decl draft" onBlur={draftBlur(end)}>
            <span className="decl-keyword">instance</span>
            <DraftInput
              label="New instance name"
              placeholder="name"
              className="var-name"
              autoFocus
              onCommit={addInstance}
            />
          </div>
        )}
      </section>

      <section className="class-section" aria-label="Bindings">
        {composition.bindings.map((binding, index) => {
          const interfaceId = interfaceOf(binding.type);
          const targets = implementers(interfaceId);
          const update = (next: Binding) =>
            setBindings(composition.bindings.map((x, i) => (i === index ? next : x)));
          const typeLabel = typeOptions.find((o) => o.value === binding.type)?.label ?? binding.type;
          return (
            <div className="binding" key={`${binding.type}-${index}`}>
              <div className="decl">
                <span className="decl-keyword" title="Which implementation fills this interface">bind</span>
                <span
                  className={`type bound-type${interfaces.has(interfaceId) ? "" : " missing"}`}
                  title="Cmd/Ctrl-click to open"
                  onClick={(e) => (e.metaKey || e.ctrlKey) && onNavigate(interfaceId)}
                >
                  {typeLabel}
                </span>
                <span className="punct arrow">→</span>
                {binding.targets ? (
                  <span className="punct">{"{"}</span>
                ) : (
                  <SuggestInput
                    label={`Binding target for ${typeLabel}`}
                    className="type"
                    minSize={1}
                    value={binding.target ?? ""}
                    placeholder="implementation"
                    options={targets}
                    onChange={(target) => update({ ...binding, target })}
                    onOpen={onNavigate}
                  />
                )}
                <span className="spacer" />
                <button
                  type="button"
                  className="icon danger"
                  aria-label={`Remove binding ${typeLabel}`}
                  title="Remove binding"
                  onClick={() => setBindings(composition.bindings.filter((_, i) => i !== index))}
                >
                  ✕
                </button>
              </div>
              {binding.targets && (
                <MapTargets
                  targets={binding.targets}
                  options={targets}
                  typeLabel={typeLabel}
                  onChange={(next) => update({ ...binding, targets: next })}
                  onNavigate={onNavigate}
                />
              )}
            </div>
          );
        })}
        {project.interfaces
          .filter((i) => !bound.has(i.id))
          .map((i) => {
            const only = project.components.filter((c) => c.implements.includes(i.id));
            if (only.length !== 1) return null;
            return (
              <div className="decl automatic-binding" key={`auto-${i.id}`}>
                <span className="decl-keyword">bind</span>
                <span className="type bound-type">{i.name}</span>
                <span className="punct arrow">→</span>
                <span className="type bound-type">{only[0]?.name}</span>
                <span className="muted automatic-note" title="The only implementation is used automatically. Add a bind to choose another one.">
                  automatic
                </span>
              </div>
            );
          })}
        {adding === "bind" && typeOptions.some((o) => !bound.has(o.value)) && (
          <div className="decl draft" onBlur={draftBlur(end)}>
            <span className="decl-keyword">bind</span>
            <SuggestInput
              label="New binding"
              className="type"
              minSize={1}
              value=""
              placeholder="Interface"
              options={typeOptions.filter((o) => !bound.has(o.value))}
              onChange={addBinding}
            />
          </div>
        )}
        {adding === "bind" && project.interfaces.length === 0 && (
          <p className="muted decl-hint">Create an interface to bind implementations to it.</p>
        )}
      </section>

      {adding === null && (
        <AddLine
          options={[
            { keyword: "instance", hint: "a separately configured component" },
            { keyword: "bind", hint: "which implementation fills an interface" },
          ]}
          onPick={setAdding}
        />
      )}
    </article>
  );
}

interface MapTargetsProps {
  targets: Record<string, string>;
  options: SuggestOption[];
  typeLabel: string;
  onChange: (targets: Record<string, string>) => void;
  onNavigate: (id: string) => void;
}

/** `"key": implementation` rows of a map binding. */
function MapTargets({ targets, options, typeLabel, onChange, onNavigate }: MapTargetsProps) {
  const entries = Object.entries(targets);
  const rename = (from: string, to: string) =>
    onChange(Object.fromEntries(entries.map(([k, v]) => [k === from ? to : k, v])));
  return (
    <div className="map-targets" aria-label={`Entries of ${typeLabel}`}>
      {entries.map(([key, target]) => (
        <div className="decl map-entry" key={key}>
          <span className="punct">"</span>
          <input
            aria-label="Map key"
            className="code-input literal"
            defaultValue={key}
            style={{ width: `${Math.max(key.length, 1) + 0.3}ch` }}
            spellCheck={false}
            onBlur={(e) => {
              const next = e.target.value.trim();
              if (!next) onChange(Object.fromEntries(entries.filter(([k]) => k !== key)));
              else if (next !== key && !(next in targets)) rename(key, next);
              else e.target.value = key;
            }}
          />
          <span className="punct">":</span>
          <SuggestInput
            label={`Target for ${key}`}
            className="type"
            minSize={1}
            value={target}
            placeholder="implementation"
            options={options}
            onChange={(value) => onChange({ ...targets, [key]: value })}
            onOpen={onNavigate}
          />
        </div>
      ))}
      <div className="decl draft map-entry">
        <span className="punct">"</span>
        <DraftInput
          label="New map key"
          placeholder="key"
          className="literal"
          onCommit={(key) => {
            if (!(key in targets)) onChange({ ...targets, [key]: options[0]?.value ?? "" });
          }}
        />
        <span className="punct">"</span>
      </div>
      <div className="decl">
        <span className="punct">{"}"}</span>
      </div>
    </div>
  );
}
