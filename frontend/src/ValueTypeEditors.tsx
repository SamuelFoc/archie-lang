import { useRef, useState } from "react";

import { AddLine, draftBlur } from "./AddLine";
import type { EnumType, ErrorType, Named } from "./api/types";
import { Fields } from "./DataclassEditor";
import { AutoTextarea, DraftInput, focusLater } from "./Methods";

interface CardHeaderProps {
  keyword: string;
  kind: string;
  item: Named;
  onRename: (name: string) => void;
  onDelete: () => void;
}

function CardHeader({ keyword, kind, item, onRename, onDelete }: CardHeaderProps) {
  return (
    <header className="class-header">
      <span className="keyword">{keyword}</span>
      <input
        aria-label={`${kind} name`}
        className="class-name"
        value={item.name}
        style={{ width: `${Math.max(item.name.length, 8) + 1}ch` }}
        placeholder="Name"
        spellCheck={false}
        title={`ID: ${item.id} (stable; references use it)`}
        onChange={(e) => onRename(e.target.value)}
      />
      <span className="spacer" />
      <button
        type="button"
        className="icon danger"
        onClick={onDelete}
        aria-label={`Delete ${kind.toLowerCase()}`}
        title={`Delete ${kind.toLowerCase()}`}
      >
        🗑
      </button>
    </header>
  );
}

interface EnumEditorProps {
  value: EnumType;
  onChange: (value: EnumType) => void;
  onDelete: () => void;
}

/** An enum: a closed set of named values, e.g. OrderStatus.paid. */
export function EnumEditor({ value, onChange, onDelete }: EnumEditorProps) {
  const sectionRef = useRef<HTMLElement>(null);
  const [adding, setAdding] = useState(value.values.length === 0);
  const values = value.values;
  const add = (name: string) => {
    setAdding(false);
    onChange({ ...value, values: [...values, { name, description: "" }] });
    focusLater(sectionRef.current, `[data-value="${values.length}"] [aria-label="Value description"]`);
  };
  return (
    <article className="class-card" aria-label={`Enum ${value.name}`}>
      <CardHeader
        keyword="enum"
        kind="Enum"
        item={value}
        onRename={(name) => onChange({ ...value, name })}
        onDelete={onDelete}
      />
      <AutoTextarea
        aria-label="Enum description"
        className="spec responsibility"
        value={value.description}
        placeholder="What does this enum distinguish?"
        onChange={(e) => onChange({ ...value, description: e.target.value })}
      />
      <section className="class-section" aria-label="Values" ref={sectionRef}>
        {values.map((v, index) => (
          <div className="decl" key={index} data-value={index}>
            <span className="decl-keyword">value</span>
            <input
              aria-label="Value name"
              className="code-input var-name"
              value={v.name}
              style={{ width: `${Math.max(v.name.length, 1) + 0.3}ch` }}
              spellCheck={false}
              title="Clear the name to remove this value"
              onChange={(e) =>
                onChange({
                  ...value,
                  values: values.map((x, i) => (i === index ? { ...x, name: e.target.value } : x)),
                })
              }
              onBlur={() => {
                if (!v.name.trim()) onChange({ ...value, values: values.filter((_, i) => i !== index) });
              }}
            />
            <input
              aria-label="Value description"
              className="code-input decl-comment"
              value={v.description}
              placeholder="// meaning"
              spellCheck={false}
              onChange={(e) =>
                onChange({
                  ...value,
                  values: values.map((x, i) => (i === index ? { ...x, description: e.target.value } : x)),
                })
              }
            />
          </div>
        ))}
        {adding && (
          <div className="decl draft" onBlur={draftBlur(() => setAdding(false))}>
            <span className="decl-keyword">value</span>
            <DraftInput label="New value name" placeholder="name" className="var-name" autoFocus onCommit={add} />
          </div>
        )}
      </section>
      {!adding && (
        <AddLine options={[{ keyword: "value", hint: "one of the enum's values" }]} onPick={() => setAdding(true)} />
      )}
    </article>
  );
}

interface ErrorEditorProps {
  value: ErrorType;
  types: Named[];
  onChange: (value: ErrorType) => void;
  onDelete: () => void;
}

/** A declared error: methods list it in `fails`; tests can expect it. */
export function ErrorEditor({ value, types, onChange, onDelete }: ErrorEditorProps) {
  const [adding, setAdding] = useState(false);
  return (
    <article className="class-card" aria-label={`Error ${value.name}`}>
      <CardHeader
        keyword="error"
        kind="Error"
        item={value}
        onRename={(name) => onChange({ ...value, name })}
        onDelete={onDelete}
      />
      <AutoTextarea
        aria-label="Error description"
        className="spec responsibility"
        value={value.description}
        placeholder="When does this error happen?"
        onChange={(e) => onChange({ ...value, description: e.target.value })}
      />
      <Fields
        fields={value.fields}
        dataclasses={types}
        adding={adding}
        onAddingEnd={() => setAdding(false)}
        onChange={(fields) => onChange({ ...value, fields })}
      />
      {!adding && (
        <AddLine options={[{ keyword: "field", hint: "details carried by the error" }]} onPick={() => setAdding(true)} />
      )}
    </article>
  );
}
