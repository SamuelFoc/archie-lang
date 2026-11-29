import type { Component, Dataclass, Instance, Interface } from "./api/types";
import { SuggestInput } from "./ComponentPicker";
import { Dependencies } from "./Dependencies";
import { AutoTextarea, Methods } from "./Methods";
import { Settings, State } from "./State";

interface ComponentEditorProps {
  component: Component;
  components: Component[];
  dataclasses: Dataclass[];
  interfaces?: Interface[];
  instances?: Instance[];
  isRoot: boolean;
  /** Name of the entry method if this component is the root. */
  entryName: string | null;
  onMakeEntry: (methodName: string) => void;
  onChange: (component: Component) => void;
  onDelete: () => void;
  onNavigate: (componentId: string) => void;
}

export function ComponentEditor({
  component,
  components,
  dataclasses,
  interfaces = [],
  instances = [],
  isRoot,
  entryName,
  onMakeEntry,
  onChange,
  onDelete,
  onNavigate,
}: ComponentEditorProps) {

  return (
    <article className="class-card" aria-label={`Component ${component.name}`}>
      <header className="class-header">
        <span className="keyword">component</span>
        <input
          aria-label="Component name"
          className="class-name"
          value={component.name}
          style={{ width: `${Math.max(component.name.length, 8) + 1}ch` }}
          placeholder="Name"
          spellCheck={false}
          title={`ID: ${component.id} (stable; used in files and generated code)`}
          onChange={(e) => onChange({ ...component, name: e.target.value })}
        />
        <Implements
          implemented={component.implements}
          interfaces={interfaces}
          onChange={(implemented) => onChange({ ...component, implements: implemented })}
          onNavigate={onNavigate}
        />
        <span className="spacer" />
        <button
          type="button"
          className="icon danger"
          onClick={onDelete}
          disabled={isRoot}
          aria-label="Delete component"
          title={isRoot ? "The root component cannot be deleted" : "Delete component"}
        >
          🗑
        </button>
      </header>

      <AutoTextarea
        aria-label="Component responsibility"
        className="spec responsibility"
        value={component.description}
        placeholder="What is this component responsible for?"
        onChange={(e) => onChange({ ...component, description: e.target.value })}
      />

      <Dependencies
        component={component}
        components={components}
        interfaces={interfaces}
        instances={instances}
        onChange={(dependencies) => onChange({ ...component, dependencies })}
        onNavigate={onNavigate}
      />

      <Settings
        settings={component.settings}
        dataclasses={dataclasses}
        onChange={(settings) => onChange({ ...component, settings })}
      />

      <State
        state={component.state}
        dataclasses={dataclasses}
        onChange={(state) => onChange({ ...component, state })}
      />

      <Methods
        methods={component.methods}
        stateNames={component.state.map((f) => f.name)}
        dataclasses={dataclasses}
        entryName={entryName}
        onMakeEntry={onMakeEntry}
        onChange={(methods) => onChange({ ...component, methods })}
      />

    </article>
  );
}

interface ImplementsProps {
  implemented: string[];
  interfaces: Interface[];
  onChange: (implemented: string[]) => void;
  onNavigate: (id: string) => void;
}

/** `component X: InterfaceA, InterfaceB` in the header. */
function Implements({ implemented, interfaces, onChange, onNavigate }: ImplementsProps) {
  const options = interfaces.map((i) => ({ value: i.id, label: i.name }));
  const unused = options.filter((o) => !implemented.includes(o.value));
  if (interfaces.length === 0 && implemented.length === 0) return null;
  return (
    <span className={`implements${implemented.length ? "" : " empty"}`} aria-label="Implements">
      <span className="punct colon class-colon">:</span>
      {implemented.map((id, i) => (
        <span key={id} className="implemented">
          {i > 0 && <span className="punct comma">,</span>}
          <SuggestInput
            label="Implemented interface"
            className="type"
            minSize={1}
            value={id}
            options={options}
            onChange={(next) => onChange(implemented.map((x, j) => (j === i ? next : x)))}
            onOpen={onNavigate}
          />
          <button
            type="button"
            className="icon danger mini"
            aria-label={`Stop implementing ${options.find((o) => o.value === id)?.label ?? id}`}
            title="Remove"
            onClick={() => onChange(implemented.filter((x) => x !== id))}
          >
            ✕
          </button>
        </span>
      ))}
      {unused.length > 0 && (
        <span className="implements-draft">
          {implemented.length > 0 && <span className="punct comma">,</span>}
          <SuggestInput
            label="Implement interface"
            className="type"
            minSize={1}
            value=""
            placeholder="Interface"
            options={unused}
            onChange={(id) => onChange([...implemented, id])}
          />
        </span>
      )}
    </span>
  );
}
