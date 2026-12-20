import { useState } from "react";

import { AddLine } from "./AddLine";
import type { Interface, Named } from "./api/types";
import { AutoTextarea, Methods } from "./Methods";

interface InterfaceEditorProps {
  iface: Interface;
  dataclasses: Named[];
  errors?: Named[];
  implementers: string[];
  onChange: (iface: Interface) => void;
  onDelete: () => void;
}

/** An interface: named, public method contracts that components implement. */
export function InterfaceEditor({ iface, dataclasses, errors = [], implementers, onChange, onDelete }: InterfaceEditorProps) {
  const [adding, setAdding] = useState(false);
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
        errors={errors}
        adding={adding}
        onAddingEnd={() => setAdding(false)}
        onChange={(methods) => onChange({ ...iface, methods })}
      />
      {!adding && (
        <AddLine
          options={[{ keyword: "method", hint: "a contract implementations provide" }]}
          onPick={() => setAdding(true)}
        />
      )}
      <p className="muted implementers">
        {implementers.length > 0
          ? `Implemented by ${implementers.join(", ")}.`
          : "No component implements this interface yet."}
      </p>
    </article>
  );
}
