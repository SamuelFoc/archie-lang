import { useRef } from "react";

import type { Dataclass, StateField } from "./api/types";
import { SuggestInput } from "./ComponentPicker";
import { DraftInput, focusLater } from "./Methods";
import { highlightType, typeOptions } from "./typeOptions";

interface StateProps {
  state: StateField[];
  dataclasses: Dataclass[];
  onChange: (state: StateField[]) => void;
}

/**
 * `state name: Type = initial` lines. Initial values are Python-style
 * literals, checked by the backend.
 */
export function State({ state, dataclasses, onChange }: StateProps) {
  const sectionRef = useRef<HTMLElement>(null);
  const options = typeOptions(dataclasses, { allowVoid: false });
  const update = (index: number, field: StateField) =>
    onChange(state.map((f, i) => (i === index ? field : f)));

  const add = (name: string) => {
    onChange([...state, { name, type: "Integer", initial: "0", description: "" }]);
    focusLater(sectionRef.current, `[data-state="${state.length}"] [aria-label="State type"]`);
  };

  return (
    <section className="class-section" aria-label="State" ref={sectionRef}>
      {state.map((field, index) => (
        <div className="decl" key={index} data-state={index}>
          <span
            className="decl-keyword"
            title="Remembered between calls. One shared instance per program; values are replaced, never changed in place."
          >
            state
          </span>
          <input
            aria-label="State name"
            className="code-input var-name"
            value={field.name}
            style={{ width: `${Math.max(field.name.length, 1) + 0.3}ch` }}
            spellCheck={false}
            title="Clear the name to remove this state"
            onChange={(e) => update(index, { ...field, name: e.target.value })}
            onBlur={() => {
              if (!field.name.trim()) onChange(state.filter((_, i) => i !== index));
            }}
          />
          <span className="punct colon">:</span>
          <SuggestInput
            label="State type"
            className="type"
            minSize={1}
            value={field.type}
            options={options}
            highlight={highlightType}
            onChange={(type) => update(index, { ...field, type })}
          />
          <span className="punct assign">=</span>
          <input
            aria-label="Initial value"
            className="code-input literal"
            value={field.initial}
            placeholder="value"
            style={{ width: `${Math.max(field.initial.length, 5) + 0.3}ch` }}
            spellCheck={false}
            title='A literal: 0, "text", True, [], {}, Cart(items=[], total=0.0)'
            onChange={(e) => update(index, { ...field, initial: e.target.value })}
          />
        </div>
      ))}
      <div className="decl draft">
        <span className="decl-keyword">state</span>
        <DraftInput label="New state name" placeholder="name" className="var-name" onCommit={add} />
      </div>
    </section>
  );
}
