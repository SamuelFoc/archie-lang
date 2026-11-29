import type { Component, Dataclass } from "./api/types";
import { Dependencies } from "./Dependencies";
import { AutoTextarea, Methods } from "./Methods";
import { State } from "./State";

interface ComponentEditorProps {
  component: Component;
  components: Component[];
  dataclasses: Dataclass[];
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
        onChange={(dependencies) => onChange({ ...component, dependencies })}
        onNavigate={onNavigate}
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
