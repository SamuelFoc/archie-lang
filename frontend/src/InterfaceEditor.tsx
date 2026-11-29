import type { Dataclass, Interface } from "./api/types";
import { AutoTextarea, Methods } from "./Methods";

interface InterfaceEditorProps {
  iface: Interface;
  dataclasses: Dataclass[];
  implementers: string[];
  onChange: (iface: Interface) => void;
  onDelete: () => void;
}

/** An interface: named, public method contracts that components implement. */
export function InterfaceEditor({ iface, dataclasses, implementers, onChange, onDelete }: InterfaceEditorProps) {
  return (
    <article className="class-card" aria-label={`Interface ${iface.name}`}>
      <header className="class-header">
        <span className="keyword">interface</span>
        <input
          aria-label="Interface name"
          className="class-name"
          value={iface.name}
          style={{ width: `${Math.max(iface.name.length, 8) + 1}ch` }}
          placeholder="Name"
          spellCheck={false}
          title={`ID: ${iface.id} (stable; implementations and bindings use it)`}
          onChange={(e) => onChange({ ...iface, name: e.target.value })}
        />
        <span className="spacer" />
        <button type="button" className="icon danger" onClick={onDelete} aria-label="Delete interface" title="Delete interface">
          🗑
        </button>
      </header>
      <AutoTextarea
        aria-label="Interface description"
        className="spec responsibility"
        value={iface.description}
        placeholder="What role does this interface describe?"
        onChange={(e) => onChange({ ...iface, description: e.target.value })}
      />
      <Methods
        owner="interface"
        methods={iface.methods}
        dataclasses={dataclasses}
        onChange={(methods) => onChange({ ...iface, methods })}
      />
      <p className="muted implementers">
        {implementers.length > 0
          ? `Implemented by ${implementers.join(", ")}.`
          : "No component implements this interface yet."}
      </p>
    </article>
  );
}
